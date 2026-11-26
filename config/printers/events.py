"""What nightdrive-printers.service (service.py) listens to besides the network (network.py), Dashboard #3684:

- Printers: Avahi's browsers for IPP printers (_ipp._tcp, _ipps._tcp), the same mDNS that CUPS finds its driverless
  printers by. A printer turned on or off, or one coming into reach, calls printers_changed(). Avahi's own
  signals: nothing is asked while nothing changes, and CUPS isn't woken (it starts on demand, cups.socket).
- Jobs: a CUPS subscription (subscribe.test) whose events CUPS's dbus notifier sends on the system bus
  (org.cups.cupsd.Notifier: JobCreated, JobState, JobCompleted, PrinterStateChanged…; their arguments: alerts.py). Each calls
  cups_event(member, args); the notifications of #3685 listen to the same.

The subscription lasts LEASE seconds and is made anew every RENEW, so one left behind by a service that died ends by
itself. Its id is kept in the runtime folder, and the next start ends it at once."""
import getpass
import os

import cups
from cups import CupsError

AVAHI = "org.freedesktop.Avahi"
BROWSER = "org.freedesktop.Avahi.ServiceBrowser"
SERVICE_TYPES = ("_ipp._tcp", "_ipps._tcp")  # what IPP Everywhere and AirPrint printers announce
NOTIFIER = "org.cups.cupsd.Notifier"
LEASE = 86400        # seconds a subscription lasts unless renewed
RENEW = 12 * 3600    # seconds between renewals: well inside the lease, and CUPS is woken twice a day at most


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
    (CUPS wasn't installed or didn't answer before); close() ends it."""

    def __init__(self, bus, cups_event):
        Gio, GLib = _gio()
        self.id = None
        self.idfile = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}",
                                   "nightdrive", "printers-subscription")
        bus.signal_subscribe(None, NOTIFIER, None, None, None, Gio.DBusSignalFlags.NONE,
                             lambda _c, _s, _p, _i, member, params: cups_event(member, params.unpack()))
        self._end(self._saved())  # a previous service's, if it died without ending it
        GLib.timeout_add_seconds(RENEW, self._renew)

    def _saved(self):
        try:
            with open(self.idfile) as f:
                return int(f.read().strip())
        except (OSError, ValueError):
            return None

    def _save(self):
        os.makedirs(os.path.dirname(self.idfile), exist_ok=True)
        if self.id is None:
            try:
                os.unlink(self.idfile)
            except FileNotFoundError:
                pass
        else:
            with open(self.idfile, "w") as f:
                f.write(str(self.id))

    def _end(self, sid):
        if sid is not None:
            cups.ipp(cups.CUPS_URI, "unsubscribe.test", user=getpass.getuser(), id=sid)

    def ensure(self):
        """Subscribes if not subscribed; True when it is. A failure is only logged: the next change tries again."""
        if self.id is not None:
            return True
        got = cups.ipp(cups.CUPS_URI, "subscribe.test", timeout=10, user=getpass.getuser(), lease=LEASE)
        sid = next((g.get("notify-subscription-id") for g in got or [] if "notify-subscription-id" in g), None)
        if sid is None:
            try:
                why = cups.run(["lpstat", "-r"], check=False).strip()
            except CupsError as e:
                why = str(e)
            print(f"printers: no CUPS subscription ({why or 'CUPS did not answer'})", flush=True)
            return False
        self.id = sid
        self._save()
        return True

    def _renew(self):
        old, self.id = self.id, None
        if self.ensure():
            self._end(old)
        else:
            self.id = old  # keep the one there is until it ends
        return True  # GLib: keep the timer

    def close(self):
        self._end(self.id)
        self.id = None
        self._save()
