#!/usr/bin/python3 -I
"""nightdrive-printers.service (`nightdrive printers serve`, Dashboard #3684): keeps CUPS's default printer right for
the network this computer is on, and writes what the top bar and Settings › Printers show.

- When the Wi-Fi changes (network.py) or printers come or go (events.Printers), it asks CUPS for the printers here
  (cups.printers) and makes choose.py's choice the default (lpoptions -d). Only then: a default set by hand stays
  until the network or the printers change.
- When CUPS tells of a job (events.CupsEvents), it reads the jobs again, and tells what the user should know (a job
  printed, out of paper, toner low…: alerts.py, notify.py, #3685).
- The state file, ~/.cache/nightdrive/printers.json, which QML watches (FileView), is written only when it changes:
  {network: {ssid}, printers: [as `nightdrive printers list --json`], default, chosen: {name, why} or null,
   remembered: the printer remembered for this Wi-Fi ({uuid, dnssd_name, name}) or null, jobs: [as `printers jobs
   --json`], error, updated}.
  default is CUPS's (it may be a printer not here); chosen.why: network, recent or only (choose.py).

SIGUSR1 reads the printers again (`systemctl --user kill --kill-whom=main -s USR1 nightdrive-printers.service`): a
printer that is idle sends CUPS nothing, so the menu and Settings ask for it as they open.

Every change is waited out for SETTLE seconds, so joining a network (many changes of NetworkManager and Avahi at once)
is one round. Nothing is polled: while nothing changes, it only waits for D-Bus."""
import json
import os
import signal
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import choose  # noqa: E402  which printer (choose.py)
import cups  # noqa: E402  reading CUPS (cups.py)
import events  # noqa: E402  Avahi and CUPS's events (events.py)
import network  # noqa: E402  the Wi-Fi (network.py)
import notify  # noqa: E402  the notifications (alerts.py, notify.py)
import send  # noqa: E402  lpoptions -d (send.py)
from cups import CupsError  # noqa: E402

import gi  # noqa: E402
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

SETTLE = 2  # seconds a burst of changes is waited out before one round


def state_path():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(base, "nightdrive", "printers.json")


def log(text):
    print(f"printers: {text}", flush=True)


class Service:
    def __init__(self):
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        self.pending, self.timer = set(), 0
        self.printers, self.jobs, self.default, self.chosen = [], [], None, None
        self.ssid, self.errors = None, {}
        self.applied = None  # (ssid, printers here) when the default was last chosen
        self.written = None  # the state as last written, without its time
        self.net = network.Watch(self.bus, lambda: self.later("printers"))
        self.avahi = events.Printers(self.bus, lambda: self.later("printers"))
        self.teller = notify.Teller()
        self.cups = events.CupsEvents(self.bus, self.on_cups)
        # lpoptions -d writes ~/.cups/lpoptions: the default changed, by us, `printers default` or by hand
        lpoptions = Gio.File.new_for_path(os.path.expanduser("~/.cups/lpoptions"))
        self.monitor = lpoptions.monitor_file(Gio.FileMonitorFlags.NONE, None)
        self.monitor.connect("changed", lambda *_: self.later("default"))
        self.later("printers")

    def on_cups(self, member, args):
        self.teller.event(member, args)  # at once: the rounds below wait SETTLE, and a card shouldn't
        # A printer's own state (out of paper) also changes what the printers list says of it
        self.later("printers" if member.startswith("Printer") else "jobs")

    def later(self, kind):
        self.pending.add(kind)
        if self.timer:
            GLib.source_remove(self.timer)
        self.timer = GLib.timeout_add_seconds(SETTLE, self.round)

    def round(self):
        self.timer = 0
        kinds, self.pending = self.pending, set()
        if "printers" in kinds:
            self.read_printers()
            self.cups.ensure()  # CUPS may have been missing or asleep before
        if kinds & {"printers", "jobs"}:
            self.read("jobs", cups.jobs, [])
        self.read("default", cups.default_name, None)
        for p in self.printers:
            p["default"] = p["name"] == self.default
        self.write()
        return False  # GLib: once

    def read(self, what, how, empty):
        """Sets self.<what> from how(), or to empty with the reason kept for the state file."""
        try:
            setattr(self, what, how())
            self.errors.pop(what, None)
        except CupsError as e:
            setattr(self, what, empty)
            self.errors[what] = str(e)

    def read_printers(self):
        self.ssid = network.ssid(self.bus)
        self.read("printers", cups.printers, [])
        self.teller.printers(self.printers)
        here = (self.ssid, frozenset(p["name"] for p in self.printers))
        if here == self.applied:
            return  # e.g. a printer's state changed: the choice stays
        self.applied = here
        self.errors.pop("choose", None)
        printer, why = choose.choose(self.ssid, self.printers, choose.load())
        self.chosen = {"name": printer["name"], "why": why} if printer else None
        log(f"on {self.ssid or 'no Wi-Fi'}, {len(self.printers)} printer(s) here"
            + (f", default {printer['name']} ({why})" if printer else ", no choice"))
        if printer and printer["name"] != cups.default_name():
            try:
                send.make_default(printer["name"])
            except CupsError as e:
                self.errors["choose"] = str(e)
                log(f"couldn't make {printer['name']} the default: {e}")

    def state(self):
        remembered = choose.load()["networks"].get(self.ssid) if self.ssid else None
        return {"network": {"ssid": self.ssid}, "printers": self.printers, "default": self.default,
                "chosen": self.chosen, "remembered": remembered, "jobs": self.jobs,
                "error": "; ".join(dict.fromkeys(self.errors.values())) or None}

    def write(self):
        st = self.state()
        if st == self.written:
            return
        self.written = st
        path = state_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".printers-")
        with os.fdopen(fd, "w") as f:
            json.dump(dict(st, updated=int(time.time())), f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)  # whole or not at all: FileView may read it at any moment

    def reread(self):
        self.later("printers")
        return True  # GLib: keep the handler

    def stop(self, loop):
        self.cups.close()
        loop.quit()
        return False


def main():
    loop = GLib.MainLoop()
    # Until its handler below is there, a menu's USR1 (reread) must not end the service: systemd would call that a failure
    signal.signal(signal.SIGUSR1, signal.SIG_IGN)
    try:
        service = Service()
    except GLib.Error as e:
        # No system bus (a container): nothing to listen to. Exit 0, so systemd neither restarts it nor reports it.
        log(f"no system bus, nothing to do: {e.message}")
        return 0
    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, service.stop, loop)
    # SIGUSR1: read the printers again. Settings › Printers and the bar's menu send it as they open (reread()): CUPS
    # hears nothing from an idle printer, so a problem fixed there (paper put in) stayed until the next change
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, service.reread)
    loop.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
