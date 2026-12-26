"""Whether this computer has a network, as NetworkManager tells it on the system bus: what a sleep need not wait for
(sleepwatch.py, #6081).

NetworkManager acts on logind's PrepareForSleep too: its state is ASLEEP a millisecond later and the Wi-Fi gone ~50 ms
after that, before a write to the Hub could end. The state is the only quick word of it: over Tailscale, whose interface
stays up, a request without a network doesn't fail but hangs until its timeout. For the same reason a lost Wi-Fi is not
DISCONNECTED but LOCAL while such an interface is up, and so is a network that something else than NetworkManager made:
the kernel's default route tells the two apart.

Without NetworkManager nothing is known, and `gone` stays False: whoever asks has a time limit of its own.
"""
NAME = "org.freedesktop.NetworkManager"
PATH = "/org/freedesktop/NetworkManager"
# NM_STATE: 0 unknown, 10 asleep, 20 disconnected, 30 disconnecting, 40 connecting, 50 local, 60 site, 70 global
DISCONNECTING = 30
SITE = 60           # NetworkManager has a default route


def default_route(proc="/proc/net"):
    """Whether the kernel has a way out, in its main table (Tailscale's own routes are in another)"""
    try:
        with open(f"{proc}/route") as f:
            if any(r[1] == "00000000" and r[7] == "00000000" for r in map(str.split, list(f)[1:])):
                return True
        with open(f"{proc}/ipv6_route") as f:       # without IPv6 there is no such file
            return any(r[0] == "0" * 32 and r[1] == "00" and r[9] != "lo" for r in map(str.split, f))
    except (OSError, IndexError):
        return False


class Network:
    def __init__(self):
        self.state = None           # NetworkManager's number; None: not known
        self.on_gone = None         # called in follow()'s loop as the network goes
        self.on_back = None         # and as it is there again
        self.was_gone = False       # what was told last

    @property
    def gone(self):
        if not self.state or self.state >= SITE:
            return False
        return self.state <= DISCONNECTING or not default_route()

    def heard(self, state):
        self.state = state
        was, self.was_gone = self.was_gone, self.gone
        if self.was_gone and self.on_gone:
            self.on_gone()
        elif was and not self.was_gone and self.on_back:
            self.on_back()

    def follow(self, bus):
        """Keeps the state from now on, in the calling thread's GLib context."""
        from gi.repository import Gio, GLib

        def got(conn, result):
            try:
                self.heard(conn.call_finish(result).unpack()[0])
            except GLib.Error:      # gone again before it answered, or it doesn't let us ask
                pass

        def appeared(conn, _name, _owner):
            conn.call(NAME, PATH, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (NAME, "State")),
                      GLib.VariantType("(v)"), Gio.DBusCallFlags.NO_AUTO_START, -1, None, got)

        def vanished(*_):
            self.heard(None)

        bus.signal_subscribe(NAME, NAME, "StateChanged", PATH, None, Gio.DBusSignalFlags.NONE,
                             lambda *a: self.heard(a[5].unpack()[0]))
        Gio.bus_watch_name_on_connection(bus, NAME, Gio.BusNameWatcherFlags.NONE, appeared, vanished)
