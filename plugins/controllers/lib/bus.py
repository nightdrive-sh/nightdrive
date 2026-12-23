"""The signal bus (docs/signals.md): each control's signal out, and the Claude sessions' states in.

With no bus nothing is sent and no pad shows a run, and nothing fails. Without XDG_RUNTIME_DIR there is none (a test's
bare environment mustn't find the user's, #3816)."""
import json
import os
import socket
import time

SRC = "controllers"
STATUS = "session.status"
RETRY = 5          # s between tries to reach a bus that isn't there
REST = 0.25        # s a knob stays still before its signal: one per turn, not a hundred, as each may run a rule


def path(name):
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive", name) if base else None


def send(topic, data):
    p = path("emit.sock")
    if not p:
        return False
    msg = {"v": 1, "t": topic, "kind": "event", "ts": time.time(), "src": SRC, "data": data}
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        s.setblocking(False)
        try:
            s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), p)
            return True
        except OSError:
            return False


class Turns:
    """The knobs' signals, held until each has come to rest"""

    def __init__(self, send=send):
        self.send, self.due = send, {}

    def turned(self, topic, data, now):
        self.due[topic] = (now + REST, data)

    def flush(self, now):
        for topic in [t for t, (at, _) in self.due.items() if at <= now]:
            self.send(topic, self.due.pop(topic)[1])

    def wait(self, now):
        return max(0.0, min(at for at, _ in self.due.values()) - now) if self.due else None


class Sessions:
    """A connection that follows session.status: read() gives the signals that came"""

    def __init__(self):
        self.sock, self.buf, self.tried = None, b"", -RETRY

    def open(self, now):
        """Connected, now or already; asked again at most every RETRY s"""
        if self.sock or now - self.tried < RETRY:
            return bool(self.sock)
        self.tried = now
        p = path("signals.sock")
        if not p:
            return False
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.settimeout(1)
            s.connect(p)
            # Followed first and then asked, so nothing falls between the two
            s.sendall(b"".join(json.dumps({"op": op, "patterns": [STATUS]}).encode() + b"\n" for op in ("watch", "state")))
            s.setblocking(False)
        except OSError:
            s.close()
            return False
        self.sock, self.buf = s, b""
        return True

    def wait(self, now):
        """Seconds until the next try, None while connected"""
        return None if self.sock else max(0.0, self.tried + RETRY - now)

    def read(self):
        """The signals waiting; None when the bus went away"""
        out = []
        while True:
            try:
                got = self.sock.recv(65536)
            except BlockingIOError:
                break
            except OSError:
                got = b""
            if not got:
                self.close()
                self.tried = time.monotonic()      # it went by itself: not asked again at once
                return None
            self.buf += got
        *lines, self.buf = self.buf.split(b"\n")
        for line in lines:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if isinstance(m, dict):
                out += [x for x in m.get("signals") or [m] if isinstance(x, dict) and x.get("t") == STATUS]
        return out

    def close(self):
        if self.sock:
            self.sock.close()
        self.sock, self.tried = None, -RETRY
