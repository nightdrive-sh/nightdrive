"""The Wi-Fi this computer is on, from NetworkManager over D-Bus (Dashboard #3684): its SSID is the key of each
network's default printer (choose.py). A cable or no network has none.

ssid() reads it once (`nightdrive printers default NAME` remembers the choice for it); Watch calls back when the
connections change, for service.py. Without NetworkManager or PyGObject (a container, CI) there is no SSID."""
NM, NM_PATH = "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager"
ACTIVE = "org.freedesktop.NetworkManager.Connection.Active"
WIRELESS = "org.freedesktop.NetworkManager.Device.Wireless"
AP = "org.freedesktop.NetworkManager.AccessPoint"
ACTIVATED = 2         # NMActiveConnectionState
MODE_INFRA = 2        # NM80211Mode: a client of an access point, not a hotspot of our own


def _gio():
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib
    return Gio, GLib


def _prop(Gio, bus, path, iface, name):
    """One property of an NM object, or None: an object may go between reading its path and asking it."""
    try:
        p = Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.DO_NOT_CONNECT_SIGNALS, None, NM, path, iface, None)
        v = p.get_cached_property(name)
        return v.unpack() if v is not None else None
    except Exception:  # GLib.Error: NM restarted, the device went
        return None


def ssid(bus=None):
    """The SSID of the Wi-Fi in use as text, or None (a cable, no network, a hotspot of our own, no NetworkManager)."""
    try:
        Gio, _ = _gio()
        bus = bus or Gio.bus_get_sync(Gio.BusType.SYSTEM)
    except Exception:  # no PyGObject, no system bus
        return None
    for conn in _prop(Gio, bus, NM_PATH, NM, "ActiveConnections") or []:
        if _prop(Gio, bus, conn, ACTIVE, "Type") != "802-11-wireless":
            continue
        if _prop(Gio, bus, conn, ACTIVE, "State") != ACTIVATED:
            continue
        for dev in _prop(Gio, bus, conn, ACTIVE, "Devices") or []:
            if _prop(Gio, bus, dev, WIRELESS, "Mode") != MODE_INFRA:
                continue
            ap = _prop(Gio, bus, dev, WIRELESS, "ActiveAccessPoint")
            raw = _prop(Gio, bus, ap, AP, "Ssid") if ap and ap != "/" else None
            if raw:
                return bytes(raw).decode("utf-8", "replace")
    return None


class Watch:
    """Calls changed() when NetworkManager's connections change (joining a Wi-Fi, a cable, leaving) or NM restarts.
    Its signals only: nothing is asked while nothing changes."""

    def __init__(self, bus, changed):
        Gio, _ = _gio()
        self.proxy = Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.NONE, None, NM, NM_PATH, NM, None)
        self.proxy.connect("g-properties-changed", self._props)
        self.proxy.connect("notify::g-name-owner", lambda *_: changed())
        self.changed = changed

    def _props(self, _proxy, props, _invalidated):
        # NM sends many changes (statistics, connectivity checks); only those that can change the Wi-Fi count
        keys = set(props.keys())
        if keys & {"ActiveConnections", "PrimaryConnection", "State"}:
            self.changed()
