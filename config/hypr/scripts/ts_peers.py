"""Tailscale's peers online or not on the signal bus (Dashboard #3774): tailscale.peer.online (state) {peer, name,
os, online}, key peer. net-watch runs it in its loop.

NetworkManager tells when Tailscale's own interface comes and goes (tailscale.up / down, net_signals.py), but not its
peers: those come from `tailscale status --json`, asked every POLL_S without waiting for it (Gio.Subprocess), only
while Tailscale runs and the computer is awake. A local call to tailscaled, a few ms. Each peer's first value is sent
too (a state is how things stand), then only a change. When Tailscale stops, the peers are forgotten: nothing is
said of them until it runs again.

peer is the first label of its MagicDNS name (ipad, laptop), as `tailscale ping` takes it; name is its host
name (an iPhone calls itself localhost, hence peer).
"""
import json
import os
import shutil
import socket
import time

POLL_S = 60          # s between asks; Tailscale itself notices a peer gone within a minute or two
TIMEOUT_MS = 5000    # tailscale status that hangs (tailscaled restarting) is left to the next round


def peers(status):
    """{peer: {peer, name, os, online}} from `tailscale status --json`, or None when Tailscale isn't running."""
    if not isinstance(status, dict) or status.get("BackendState") != "Running":
        return None
    out = {}
    for p in (status.get("Peer") or {}).values():
        dns = (p.get("DNSName") or "").split(".")[0]
        peer = dns or p.get("HostName") or ""
        if peer:
            out[peer] = {"peer": peer, "name": p.get("HostName") or peer, "os": p.get("OS") or "",
                         "online": bool(p.get("Online"))}
    return out


class Peers:
    def __init__(self, send):
        self.send = send
        self.last = {}       # peer: online, as last sent

    def update(self, status):
        now = peers(status)
        if now is None:
            self.last = {}
            return
        for peer, data in sorted(now.items()):
            if self.last.get(peer) != data["online"]:
                self.send("tailscale.peer.online", data, "state")
        self.last = {p: d["online"] for p, d in now.items()}


def send(topic, data, kind="event"):
    """One datagram to the bus (wire.py's format); with no bus it is lost, nothing else."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base:   # a test's bare environment: never the user's bus through /run/user/UID (#3816)
        return
    msg = {"t": topic, "kind": kind, "src": "net-watch", "ts": round(time.time(), 3), "data": data}
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        try:
            s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), os.path.join(base, "nightdrive", "emit.sock"))
        except OSError:
            pass


class Poller:
    """Asks tailscale every POLL_S in a GLib loop; asleep() pauses it. Without the tailscale command it never starts."""

    def __init__(self, Gio, GLib, sender=send):
        self.Gio, self.GLib = Gio, GLib
        self.peers = Peers(sender)
        self.busy = False
        self.paused = False
        if shutil.which("tailscale"):
            self.poll()
            GLib.timeout_add_seconds(POLL_S, self.poll)

    def asleep(self, value):
        self.paused = value
        if value:
            self.peers.last = {}      # waking, every peer is news again: much may have changed meanwhile

    def poll(self):
        if self.busy or self.paused:
            return True
        Gio = self.Gio
        try:
            proc = Gio.Subprocess.new(["tailscale", "status", "--json"],
                                      Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE)
        except self.GLib.Error:
            return True
        self.busy = True
        cancel = Gio.Cancellable()
        timer = self.GLib.timeout_add(TIMEOUT_MS, lambda: cancel.cancel() or False)

        def done(p, res):
            self.busy = False
            if not cancel.is_cancelled():    # a cancel came from the timer, which has ended by itself
                self.GLib.source_remove(timer)
            try:
                _ok, out, _err = p.communicate_utf8_finish(res)
                self.peers.update(json.loads(out or "null"))
            except (self.GLib.Error, ValueError):
                pass

        proc.communicate_utf8_async(None, cancel, done)
        return True
