"""The network on the signal bus (docs/signals.md, Dashboard #3758): net-watch reads NetworkManager and calls step();
this decides what to send. No D-Bus here, so it can be tested (net_signals_test.py).

  network.up {name, type} / network.down {name}   the internet works / stopped working (NM's State is
                                                  connected-global); type wifi, ethernet, … ; key: name
  wifi.ssid (state) {ssid}                        the Wi-Fi network joined, "" when none
  network.portal {url}                            the network wants a sign-in first (NM's captive portal check)
  vpn.up / vpn.down {name}                        a VPN or WireGuard connection came up or went; key: name
  tailscale.up / tailscale.down {name}            Tailscale's interface, as NM sees it; key: name

Something going away waits HOLD s and is said only if it stays gone, never while asleep and not in the GRACE after
waking: the network goes down at every sleep and comes up a while after, which isn't news. What was there before
the sleep and is there again after sends nothing. Something coming up is said at once. At the start nothing but the
state is said.
"""
import json, os, socket, time

HOLD = 10       # s a drop must hold (net_watch_rules.DEBOUNCE)
GRACE = 30      # s after waking before a drop counts (net_watch_rules.GRACE)
TYPES = {"802-11-wireless": "wifi", "802-3-ethernet": "ethernet", "gsm": "mobile", "bluetooth": "bluetooth"}
TUNNELS = {"vpn": "vpn", "wireguard": "vpn"}
TAILSCALE = "tailscale"   # its interface's name begins with this


def kind_of(conn_type, iface):
    """vpn, tailscale or None for an active connection, by its type and interface."""
    if (iface or "").startswith(TAILSCALE):
        return "tailscale"
    return TUNNELS.get(conn_type)


def send(topic, data, kind="event", src="net-watch", ts=None):
    """One datagram to the bus (wire.py's format); with no bus it is lost, nothing else. ts: when it happened, if not
    now. → whether the bus had it."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base:   # a test's bare environment: never the user's bus through /run/user/UID (#3816)
        return False
    msg = {"t": topic, "kind": kind, "src": src, "ts": round(time.time() if ts is None else ts, 3), "data": data}
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), os.path.join(base, "nightdrive", "emit.sock"))
        return True
    except OSError:
        return False
    finally:
        s.close()


class NetSignals:
    def __init__(self, send=send, now=0.0):
        self.send = send
        self.started = False
        self.asleep = False
        self.grace_until = now
        self.told = {}            # link: its up-data, for what is up as far as the bus was told
        self.gone_since = {}      # link: when it went, while its going isn't told yet
        self.ssid = None
        self.portal = False

    def step(self, now, online=None, name="", conn_type="", ssid="", portal_url="", tunnels=None, asleep=None):
        """What NM has now (online: State is connected-global; tunnels: {name: vpn | tailscale}). → when to call
        again with the same, or None."""
        if asleep is not None and asleep != self.asleep:
            self.asleep = asleep
            if not asleep:
                self.grace_until = now + GRACE
        if self.asleep:
            return None
        if online is None:            # a timer's call: only what is pending
            return self._settle(now)
        links = {f"{k}:{n}": (f"{k}", {"name": n}) for n, k in (tunnels or {}).items()}
        if online:
            links["network"] = ("network", {"name": name, "type": TYPES.get(conn_type, conn_type or "other")})
        first = not self.started
        self.started = True
        if ssid != self.ssid:
            self.ssid = ssid
            self.send("wifi.ssid", {"ssid": ssid}, "state")
        if portal_url and not self.portal and not first:
            self.send("network.portal", {"url": portal_url})
        self.portal = bool(portal_url)
        for link, (topic, data) in links.items():
            self.gone_since.pop(link, None)
            if link not in self.told and not first:
                self.send(topic + ".up", data)
            self.told[link] = (topic, data)
        for link in self.told:
            if link not in links:
                self.gone_since.setdefault(link, now)
        return self._settle(now)

    def _settle(self, now):
        due = None
        for link, since in list(self.gone_since.items()):
            at = max(since + HOLD, self.grace_until)
            if now >= at:
                del self.gone_since[link]
                topic, data = self.told.pop(link)
                self.send(topic + ".down", {"name": data["name"]})
            else:
                due = at if due is None else min(due, at)
        return due
