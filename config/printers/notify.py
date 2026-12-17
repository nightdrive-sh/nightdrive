"""Shows alerts.py's notices as notifications, the way net-watch does (Dashboard #3685): Notify on the session bus
with a stack tag per notice, so a newer card about the same thing takes the old one's place, and Notifs.qml's
removeTag to take one away once it no longer holds (CloseNotification would leave its row in the list, as this service
has no window). A job's Cancel button cancels it with send.cancel, Open queue opens Settings › Printers › Jobs. Teller
is what service.py holds: the rules, this, the memory of low toner told (MEMORY) and the timer for a printer that
isn't answering. "Printed" waits for the printer's own record of the job (outcome.py), read in a thread of its own."""
import json
import os
import queue
import subprocess
import tempfile
import threading
import time

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

import alerts  # noqa: E402  what to tell (alerts.py)
import outcome  # noqa: E402  whether a completed job did print (outcome.py)
import send  # noqa: E402  cancel (send.py)
from cups import CupsError  # noqa: E402

APP = "Printers"
ICONS = {"done": "lucide:printer-check", "problem": "lucide:printer-x", "low": "lucide:printer"}
DONE_EXPIRES = 3600   # seconds a "Printed" row stays in the list: it only matters for a while
MEMORY = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                      "nightdrive", "printers-told.json")  # {printer: [low reasons told]}
NOTIFICATIONS = ("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications")


def log(text):
    print(f"printers: {text}", flush=True)


class Notifier:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.shown = {}  # {notification id: notice}, for its buttons
        self.bus.signal_subscribe(NOTIFICATIONS[0], NOTIFICATIONS[2], "ActionInvoked", NOTIFICATIONS[1], None,
                                  Gio.DBusSignalFlags.NONE, self._action)
        self.bus.signal_subscribe(NOTIFICATIONS[0], NOTIFICATIONS[2], "NotificationClosed", NOTIFICATIONS[1], None,
                                  Gio.DBusSignalFlags.NONE, self._closed)

    def show(self, n):
        hints = {"x-dunst-stack-tag": GLib.Variant("s", n.key)}
        if n.kind == "done":
            # A quiet card: it popped up, nothing went wrong, so no sound, and it leaves the list by itself
            hints["suppress-sound"] = GLib.Variant("b", True)
            hints["x-nightdrive-expires"] = GLib.Variant("i", DONE_EXPIRES)
        actions = [x for a in n.actions for x in a]
        try:
            r = self.bus.call_sync(*NOTIFICATIONS, "Notify",
                                   GLib.Variant("(susssasa{sv}i)", (APP, 0, ICONS[n.kind], n.title, n.body, actions,
                                                                    hints, -1)),
                                   GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 5000, None)
        except GLib.Error as e:
            log(f"couldn't notify ({e.message}): {n.title}")
            return
        self.shown[r.unpack()[0]] = n
        log(f"told: {n.title} – {n.body}")

    def remove(self, key):
        """Takes a card away, popup and row (`nightdrive notifications remove`), when there is one."""
        ids = [i for i, n in self.shown.items() if n.key == key]
        if not ids:
            return
        for i in ids:
            del self.shown[i]
        subprocess.Popen(["qs", "ipc", "call", "notifications", "removeTag", APP, key], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _action(self, _bus, _sender, _path, _iface, _signal, params):
        nid, action = params.unpack()
        n = self.shown.get(nid)
        if n and action == "queue":
            # Settings › Printers › Jobs (PrintersLevels.qml): the click asked for it, so the launcher may take the keys
            subprocess.Popen(["qs", "ipc", "call", "launcher", "openLevel", "printjobs"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif n and action == "cancel" and n.job:
            try:
                send.cancel(str(n.job))
            except CupsError as e:
                log(f"couldn't cancel job {n.job}: {e}")

    def _closed(self, _bus, _sender, _path, _iface, _signal, params):
        self.shown.pop(params.unpack()[0], None)


def load():
    try:
        with open(MEMORY) as f:
            got = json.load(f)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def save(memory):
    os.makedirs(os.path.dirname(MEMORY), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(MEMORY), prefix=".printers-told-")
    with os.fdopen(fd, "w") as f:
        json.dump(memory, f, ensure_ascii=False, indent=1)
    os.replace(tmp, MEMORY)


class Teller:
    """alerts.Alerts with its notifications. Without a session bus (a container) it only logs."""

    def __init__(self):
        self.rules = alerts.Alerts(load())
        try:
            self.notifier = Notifier()
        except GLib.Error as e:
            log(f"no session bus, no notifications: {e.message}")
            self.notifier = None
        self.timer = 0
        self.asking = {}  # {printer: the queue of its completed jobs to ask it about}

    def event(self, member, args):
        show, gone = self.rules.event(member, args, time.monotonic())
        done = [n for n in show if n.kind == "done"]
        if done and self.notifier:
            self._ask_printer(done, args)
            show = [n for n in show if n.kind != "done"]
        self._apply(show, gone)

    def _ask_printer(self, done, args):
        """Has the printer's thread find out about the job: one thread for each printer, its jobs in their order, as
        outcome.failure() may wait long (no paper) and tells jobs of one name apart by that order. A daemon: the
        service doesn't wait for it to stop."""
        if args[2] not in self.asking:
            self.asking[args[2]] = queue.Queue()
            threading.Thread(target=self._answers, args=(self.asking[args[2]],), daemon=True).start()
        self.asking[args[2]].put((done, args))

    def _answers(self, jobs):
        judged = set()
        while True:
            self._check_printed(*jobs.get(), judged)

    def _check_printed(self, done, args, judged):
        why = None
        try:
            why = outcome.failure(args[2], args[6], args[9], judged)
        except Exception as e:  # whatever goes wrong here, the job is still told of, as CUPS tells it
            log(f"couldn't ask {args[2]} about job {args[6]}: {e}")
        show = [self.rules.failed(args, why)] if why else done
        GLib.idle_add(lambda: self._apply(show, []) or False)

    def printers(self, printers):
        self._apply(*self.rules.printers(printers))

    def _check(self):
        self.timer = 0
        self._apply(self.rules.check(time.monotonic()), [])
        return False  # GLib: once; _apply sets the next

    def _apply(self, show, gone):
        if self.notifier:
            for key in gone:
                self.notifier.remove(key)
            for n in show:
                self.notifier.show(n)
        if self.rules.changed:
            self.rules.changed = False
            save(self.rules.memory)
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        wait = self.rules.next_check(time.monotonic())
        if wait is not None:
            self.timer = GLib.timeout_add_seconds(max(1, int(wait + 0.999)), self._check)
