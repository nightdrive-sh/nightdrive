"""Which devices have Companion open, on the signal bus (Dashboard #3815, docs/signals.md, config/signals/companion.json).

A device counts as connected while it has an event stream open (GET /api/events): the page in Safari or in
Nightdrive's iOS app keeps one open as long as it is shown. Any other request (curl, a script) counts as a stream
opened and closed at once (server.py), so a device that never opens one is seen too. It is told apart by its
Tailscale node: tailscale serve passes the device's tailnet address as X-Forwarded-For, and `tailscale whois` names
the node (ipad, iphone: the first label of its MagicDNS name, as tailscale.peer.online calls it). A page's own id
(mic.py) is new on every load, so it can't say which device it is.

Both events and a state, coalesced:
- companion.connected / companion.disconnected (events) for "when the iPad connects", and companion.active (a state
  per device, on) for "while the iPad is connected".
- A short drop says nothing: a network change, the app sent to the background for a moment or the page reloading
  closes the stream, and the page opens it again within seconds. So a device whose last stream closed counts as gone
  only after GRACE without a new one; one back within it was never away, and neither event is sent.
- The devices connected are kept in ACTIVE_FILE (the runtime folder), so a restart of this server (an update) isn't
  a disconnect and a connect for each: they get GRACE to come back, as after any drop.

A device never seen before comes with new: true, and the catalogue's default notification shows it (mutable,
default:companion.connected): someone else's device with this Tailscale login in hand can type into the sessions.
The devices seen are kept in KNOWN_FILE; the very first one (no file yet) is the user setting Companion up and is
recorded without new, so turning it on doesn't warn about the iPad that turned it on.
"""
import json
import os
import socket
import subprocess
import threading
import time
import uuid

from access import RUNTIME

GRACE = 120             # seconds a device may be without a stream before it counts as gone
WHOIS_KEEP = 600        # seconds a tailnet address's node is kept before asking tailscale again
SRC = "companion"
ACTIVE_FILE = os.path.join(RUNTIME, "nightdrive", "companion-devices.json")
KNOWN_FILE = os.path.expanduser("~/.local/state/nightdrive/companion-known.json")
# Only with XDG_RUNTIME_DIR, not access.RUNTIME's /run/user/UID: a test's bare environment must not reach the user's
# bus (#3816); the server's unit always has it.
EMIT = (os.path.join(os.environ["XDG_RUNTIME_DIR"], "nightdrive", "emit.sock")
        if os.environ.get("XDG_RUNTIME_DIR") else None)


def send(topic, kind, data, key):
    """One signal to the bus as a datagram; never waits, and with no bus nothing is sent and nothing fails."""
    msg = {"v": 1, "t": topic, "kind": kind, "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC,
           "data": data, "key": key}
    if EMIT is None:
        return
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), EMIT)
    except OSError:
        pass
    finally:
        s.close()


def kind_of(device, os_name):
    """ipad or iphone by the node's name (iOS doesn't tell them apart), else its OS in lower case (macos, android)."""
    low = device.lower()
    for k in ("ipad", "iphone"):
        if k in low:
            return k
    return (os_name or "").lower()


def node_of(whois):
    """{device, name, kind} from `tailscale whois --json`, or None."""
    try:
        n = whois["Node"]
        device = (n.get("Name") or "").split(".")[0] or n.get("ComputedName") or ""
        info = n.get("Hostinfo") or {}
    except (KeyError, TypeError, AttributeError):
        return None
    if not device:
        return None
    host = info.get("Hostname") or ""
    # an iPhone or iPad calls itself localhost: its node's name is the one the user gave it
    name = host if host and host != "localhost" else device
    return {"device": device, "name": name[:40], "kind": kind_of(device, info.get("OS"))}


def tailscale_whois(addr):
    try:
        out = subprocess.run(["tailscale", "whois", "--json", addr], capture_output=True, timeout=5).stdout
        return node_of(json.loads(out))
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def client_addr(headers):
    """The device's tailnet address from tailscale serve's X-Forwarded-For (the last hop is the device itself)."""
    xff = headers.get("X-Forwarded-For") or ""
    addr = xff.split(",")[-1].strip()
    return addr or None


def _read(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write(path, value):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(value, f)
        os.replace(tmp, path)
    except OSError:
        pass


class Devices:
    def __init__(self, send=send, whois=tailscale_whois, active_file=ACTIVE_FILE, known_file=KNOWN_FILE,
                 clock=time.time, grace=GRACE):
        self.send, self.whois, self.clock, self.grace = send, whois, clock, grace
        self.active_file, self.known_file = active_file, known_file
        self.lock = threading.Lock()
        self.nodes = {}         # tailnet address → (node, when asked)
        self.streams = {}       # device → streams open now
        self.timers = {}        # device → its GRACE timer, while it has none open
        # device → {device, name, kind}: connected as far as the bus was told
        self.active = {d: n for d, n in _read(active_file, {}).items() if isinstance(n, dict)}
        for d in self.active:       # from before a restart: back within GRACE, or gone
            self._later(d)

    def node(self, addr):
        if not addr:
            return None
        hit = self.nodes.get(addr)
        if hit and self.clock() - hit[1] < WHOIS_KEEP:
            return hit[0]
        node = self.whois(addr)
        if node:
            self.nodes[addr] = (node, self.clock())
        return node

    def opened(self, headers):
        """A stream opened; returns its device to give closed(), or None when it can't be told (no address)."""
        node = self.node(client_addr(headers))
        if not node:
            return None
        d = node["device"]
        with self.lock:
            self.streams[d] = self.streams.get(d, 0) + 1
            t = self.timers.pop(d, None)
            if t:
                t.cancel()
            if d in self.active:        # back within GRACE, or a second page: nothing to tell
                return d
            self.active[d] = node
            _write(self.active_file, self.active)
            new = self._known(d)
        self.send("companion.connected", "event", {**node, "new": new}, d)
        self.send("companion.active", "state", {**node, "on": True}, d)
        return d

    def touched(self, headers):
        """A request other than the stream (curl, a script): the device counts as connected for a moment, so
        one that never opens the event stream is still seen, and warned about when it is new."""
        self.closed(self.opened(headers))

    def closed(self, device):
        if not device:
            return
        with self.lock:
            self.streams[device] = max(0, self.streams.get(device, 0) - 1)
            if not self.streams[device]:
                self._later(device)

    def _later(self, device):
        t = threading.Timer(self.grace, self.gone, (device,))
        t.daemon = True
        self.timers[device] = t
        t.start()

    def gone(self, device):
        """GRACE passed: still no stream, so the device is away."""
        with self.lock:
            if self.streams.get(device) or device not in self.active:
                return
            self.timers.pop(device, None)
            node = self.active.pop(device)
            _write(self.active_file, self.active)
        self.send("companion.disconnected", "event", node, device)
        self.send("companion.active", "state", {**node, "on": False}, device)

    def _known(self, device):
        """Records device as seen; True when it is new (call with the lock held)."""
        known = _read(self.known_file, None)
        first = not isinstance(known, dict)
        known = {} if first else known
        if device in known:
            return False
        known[device] = int(self.clock())
        _write(self.known_file, known)
        return not first
