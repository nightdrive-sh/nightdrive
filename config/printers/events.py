"""What nightdrive-printers.service (service.py) listens to besides the network (network.py), Dashboard #3684:

- Printers: Avahi's browsers for IPP printers (_ipp._tcp, _ipps._tcp), the same mDNS that CUPS finds its driverless
  printers by. A printer turned on or off, or one coming into reach, calls printers_changed(). Avahi's own
  signals: nothing is asked while nothing changes, and CUPS isn't woken (it starts on demand, cups.socket).
- Jobs: a CUPS subscription (subscribe.test) whose events CUPS's dbus notifier sends on the system bus
  (org.cups.cupsd.Notifier: JobCreated, JobState, JobCompleted, PrinterStateChanged…; their arguments: alerts.py). Each calls
  cups_event(member, args); the notifications of #3685 listen to the same.

The subscription lasts LEASE seconds and is made anew once half of it has passed by the wall clock, so one left behind
by a service that died ends by itself. Its id is kept in the state folder, and the next start (after a reboot too)
ends it at once."""
import getpass
import json
import os
import time

import cups
from cups import CupsError

AVAHI = "org.freedesktop.Avahi"
BROWSER = "org.freedesktop.Avahi.ServiceBrowser"
SERVICE_TYPES = ("_ipp._tcp", "_ipps._tcp")  # what IPP Everywhere and AirPrint printers announce
NOTIFIER = "org.cups.cupsd.Notifier"
LEASE = 86400        # seconds a subscription lasts unless renewed, by the wall clock
CHECK = 3600         # seconds between looks at the lease: CUPS is asked only when it is due, twice a day at most


def _gio():
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
    return Gio, GLib


class Printers:
    """The IPP printers announced on the network now, by Avahi: {(interface, protocol, name, type, domain)}.
    printers_changed() when one comes or goes (IPv4 and IPv6 each announce, both count)."""

    def __init__(self, bus, printers_changed):
        Gio, GLib = _gio()
        self.bus, self.changed, self.items, self.paths = bus, printers_changed, set(), set()
        # Subscribed before the browsers exist, so their first ItemNew can't come before we listen
        bus.signal_subscribe(AVAHI, BROWSER, None, None, None, Gio.DBusSignalFlags.NONE, self._signal)
        # Avahi restarted: its browsers went with it
        Gio.bus_watch_name_on_connection(bus, AVAHI, Gio.BusNameWatcherFlags.NONE,
                                         lambda *_: self.start(), lambda *_: self._gone())

    def start(self):
        Gio, GLib = _gio()
        self.paths = set()
        for kind in SERVICE_TYPES:
            try:
                r = self.bus.call_sync(AVAHI, "/", "org.freedesktop.Avahi.Server", "ServiceBrowserNew",
                                       GLib.Variant("(iissu)", (-1, -1, kind, "", 0)), GLib.VariantType("(o)"),
                                       Gio.DBusCallFlags.NONE, -1, None)
                self.paths.add(r.unpack()[0])
            except GLib.Error as e:
                print(f"printers: no Avahi browser for {kind}: {e.message}", flush=True)

    def _gone(self):
        self.paths = set()
        if self.items:
            self.items = set()
            self.changed()

    def _signal(self, _conn, _sender, path, _iface, member, params):
        if path not in self.paths:
            return  # another program's browser
        if member in ("ItemNew", "ItemRemove"):
            item = tuple(params.unpack()[:5])
            before = len(self.items)
            (self.items.add if member == "ItemNew" else self.items.discard)(item)
            if len(self.items) != before:
                self.changed()

    def names(self):
        """The mDNS names announced now, for the log."""
        return sorted({i[2] for i in self.items})


class CupsEvents:
    """CUPS's job and printer events over D-Bus, while the subscription lasts. ensure() makes one when there is none
    (CUPS wasn't installed or didn't answer before) or renews it once less than half its lease is left; close() ends it.

    The lease runs on CUPS's wall clock, which goes on while the computer sleeps, so its end is kept by that clock
    too: a GLib timer stands still in suspend, and a renewal timed by it alone came after the lease had ended (8 h
    awake and 16 h asleep: no events at all). The timer only looks every CHECK seconds; the service's rounds (a network
    change after a wake among them) call ensure() as well."""

    def __init__(self, bus, cups_event):
        Gio, GLib = _gio()
        self.id, self.expires = None, 0.0
        state = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
        # In the state folder, not the runtime one: a subscription outlives a reboot in CUPS, so the next boot's
        # service must find it to end it (each boot left one behind for a day)
        self.idfile = os.path.join(state, "nightdrive", "printers-subscription")
        bus.signal_subscribe(None, NOTIFIER, None, None, None, Gio.DBusSignalFlags.NONE,
                             lambda _c, _s, _p, _i, member, params: cups_event(member, params.unpack()))
        self._end(*self._saved())  # a previous service's, if it died without ending it
        self._end_legacy()
        GLib.timeout_add_seconds(CHECK, self._check)

    def _end_legacy(self):
        """The id an older service kept in the runtime folder (until #4812), ended once: else CUPS sent every event
        twice for up to a day after the update."""
        run = os.environ.get("XDG_RUNTIME_DIR")
        if not run:
            return
        path = os.path.join(run, "nightdrive", "printers-subscription")
        try:
            with open(path) as f:
                sid = int(f.read().strip())
        except (OSError, ValueError):
            return
        cups.ipp(cups.CUPS_URI, "unsubscribe.test", user=getpass.getuser(), id=sid)
        try:
            os.unlink(path)
        except OSError:
            pass

    def _saved(self):
        """The id and end of the subscription saved last, (None, 0) when there is none."""
        try:
            with open(self.idfile) as f:
                d = json.load(f)
            return int(d["id"]), float(d["expires"])
        except (OSError, ValueError, KeyError, TypeError):
            return None, 0.0

    def _save(self):
        os.makedirs(os.path.dirname(self.idfile), exist_ok=True)
        if self.id is None:
            try:
                os.unlink(self.idfile)
            except FileNotFoundError:
                pass
            return
        tmp = self.idfile + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"id": self.id, "expires": self.expires}, f)
        os.replace(tmp, self.idfile)

    def _end(self, sid, expires):
        # Only one still running: CUPS has forgotten an ended one, and its id may be another's by now
        if sid is not None and expires > time.time():
            cups.ipp(cups.CUPS_URI, "unsubscribe.test", user=getpass.getuser(), id=sid)

    def ensure(self):
        """Subscribes if not subscribed, renews when less than half the lease is left; True while there is one. A
        failure is only logged: the next round tries again, and a subscription not yet ended stays until then."""
        now = time.time()
        if self.id is not None and now >= self.expires:
            self.id = None  # ended while asleep or while CUPS didn't answer
            self._save()
        if self.id is not None and self.expires - now > LEASE / 2:
            return True
        got = cups.ipp(cups.CUPS_URI, "subscribe.test", timeout=10, user=getpass.getuser(), lease=LEASE)
        sid = next((g.get("notify-subscription-id") for g in got or [] if "notify-subscription-id" in g), None)
        if sid is None:
            try:
                why = cups.run(["lpstat", "-r"], check=False).strip()
            except CupsError as e:
                why = str(e)
            print(f"printers: no CUPS subscription ({why or 'CUPS did not answer'})", flush=True)
            return self.id is not None
        old = (self.id, self.expires)
        self.id, self.expires = sid, now + LEASE
        self._save()
        self._end(*old)
        return True

    def _check(self):
        self.ensure()
        return True  # GLib: keep the timer

    def close(self):
        self._end(self.id, self.expires)
        self.id, self.expires = None, 0.0
        self._save()
