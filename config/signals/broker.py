#!/usr/bin/python3 -I
"""The signal bus: one process that passes Nightdrive's signals to whoever watches (Dashboard #3747, #3751).

  broker.py [--dir DIR]     DIR for the sockets: $XDG_RUNTIME_DIR/nightdrive unless given (the tests' own)

nightdrive-signals.service runs it in the session. One thread, a selectors loop: nothing a client does can make it
wait. The sockets (wire.py) and what goes over the stream, one JSON command per line:
  {"op": "emit", "msg": {…}}                  a signal, as a datagram on emit.sock carries one; no reply
  {"op": "watch", "patterns": ["mail.*"]}     from now on, every signal that matches, one line each
  {"op": "recent", "n": 50, "patterns": […]}  one line back: {"ok": true, "signals": [oldest … newest]}
  {"op": "state", "patterns": […]}            one line back: {"ok": true, "signals": [each state topic's latest]}
  {"op": "request", "msg": {…}}               request.py: the answer, and the request passes as a signal too
A bad line gets {"ok": false, "error": …} and the connection stays.

Limits, so a broken source can't slow the desktop: each topic passes at most FLOOD_RATE a second (a burst of as
many), the rest is dropped and told in the journal once in FLOOD_LOG s; a watcher that doesn't read gets MAX_OUT
bytes queued and is then let go; a line over wire.MAX_DATAGRAM ends its connection. Requests aren't limited: each
waits for its answer.
"""
import argparse, errno, json, os, selectors, signal, socket, sys, time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import wire  # noqa: E402
from history import History  # noqa: E402
from request import Requests  # noqa: E402

FLOOD_RATE = 20          # signals a second per topic
FLOOD_LOG = 10           # s between the journal's lines about one topic's drops
MAX_OUT = 1024 * 1024    # bytes queued for one slow watcher before it is dropped


def log(text):
    print(text, file=sys.stderr, flush=True)


def dumps(obj):
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


class Client:
    def __init__(self, sock):
        self.sock = sock
        self.inbuf = b""
        self.out = bytearray()
        self.watch = None       # a matcher once it watches


class Flood:
    """A token bucket per topic: FLOOD_RATE a second, as many at once."""

    def __init__(self, rate=FLOOD_RATE):
        self.rate = rate
        self.buckets = {}      # topic → [tokens, last refill]
        self.dropped = {}      # topic → [count since the last log line, when that line was]

    def allow(self, topic, now):
        b = self.buckets.get(topic)
        if b is None:
            if len(self.buckets) > 10000:     # topics come and go (user.*): forget them rather than grow
                self.buckets.clear()
            b = self.buckets[topic] = [self.rate, now]
        b[0] = min(self.rate, b[0] + (now - b[1]) * self.rate)
        b[1] = now
        if b[0] >= 1:
            b[0] -= 1
            return True
        d = self.dropped.setdefault(topic, [0, 0.0])
        d[0] += 1
        if now - d[1] >= FLOOD_LOG:
            log(f"flood: {topic}: {d[0]} dropped (over {self.rate}/s)")
            d[0], d[1] = 0, now
        return False


class Broker:
    def __init__(self, directory):
        self.dir = directory
        self.sel = selectors.DefaultSelector()
        self.history = History()
        self.flood = Flood()
        self.requests = Requests()
        self.clients = {}
        self.running = True

    # --- sockets -------------------------------------------------------------------------------------------------

    def bind(self):
        os.makedirs(self.dir, mode=0o700, exist_ok=True)
        stream = os.path.join(self.dir, "signals.sock")
        emit = os.path.join(self.dir, "emit.sock")
        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            probe.connect(stream)
            sys.exit(f"signals: a broker already runs on {stream}")
        except OSError:
            pass       # nothing listens: what is there is left from a crash
        finally:
            probe.close()
        old = os.umask(0o177)            # 0600 from the start, not chmod after: no moment when others may connect
        try:
            for p in (stream, emit):
                try:
                    os.unlink(p)
                except FileNotFoundError:
                    pass
            self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.server.bind(stream)
            self.server.listen(64)
            self.dgram = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self.dgram.bind(emit)
        finally:
            os.umask(old)
        for s in (self.server, self.dgram):
            s.setblocking(False)
        # A bigger receive buffer takes a burst (a source starting up) without the senders' datagrams failing
        self.dgram.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
        self.sel.register(self.server, selectors.EVENT_READ, self.accept)
        self.sel.register(self.dgram, selectors.EVENT_READ, self.read_dgram)
        self.paths = (stream, emit)

    def close(self):
        for p in getattr(self, "paths", ()):
            try:
                os.unlink(p)
            except OSError:
                pass

    def run(self):
        self.bind()
        log(f"signals: listening in {self.dir}")
        while self.running:
            for key, mask in self.sel.select(timeout=1):
                key.data(key.fileobj, mask)
        self.close()

    def accept(self, server, mask):
        try:
            sock, _ = server.accept()
        except BlockingIOError:
            return
        sock.setblocking(False)
        c = self.clients[sock] = Client(sock)
        self.sel.register(sock, selectors.EVENT_READ, self.on_client)
        return c

    def drop(self, c):
        self.clients.pop(c.sock, None)
        try:
            self.sel.unregister(c.sock)
        except (KeyError, ValueError):
            pass
        c.sock.close()

    def read_dgram(self, sock, mask):
        for _ in range(256):          # a burst at a time, then back to the loop so the stream clients get a turn
            try:
                data = sock.recv(wire.MAX_DATAGRAM + 1)
            except BlockingIOError:
                return
            try:
                self.publish(json.loads(data))
            except ValueError as e:
                log(f"signals: a bad datagram: {e}")

    def on_client(self, sock, mask):
        c = self.clients.get(sock)
        if c is None:
            return
        if mask & selectors.EVENT_WRITE:
            self.flush(c)
        if not mask & selectors.EVENT_READ or c.sock not in self.clients:
            return
        try:
            chunk = sock.recv(65536)
        except BlockingIOError:
            return
        except OSError:
            chunk = b""
        if not chunk:
            self.drop(c)
            return
        c.inbuf += chunk
        while b"\n" in c.inbuf and c.sock in self.clients:
            line, c.inbuf = c.inbuf.split(b"\n", 1)
            if line.strip():
                self.command(c, line)
        if len(c.inbuf) > wire.MAX_DATAGRAM:
            log("signals: a client's line is too long: dropped")
            self.drop(c)

    def send(self, c, data):
        c.out += data
        if len(c.out) > MAX_OUT:
            log("signals: a watcher stopped reading: dropped")
            self.drop(c)
            return
        self.flush(c)

    def flush(self, c):
        try:
            n = c.sock.send(c.out)
            del c.out[:n]
        except BlockingIOError:
            pass
        except OSError as e:
            if e.errno not in (errno.EAGAIN,):
                self.drop(c)
                return
        events = selectors.EVENT_READ | (selectors.EVENT_WRITE if c.out else 0)
        try:
            self.sel.modify(c.sock, events, self.on_client)
        except (KeyError, ValueError):
            pass

    # --- signals -------------------------------------------------------------------------------------------------

    def command(self, c, line):
        try:
            cmd = json.loads(line)
            op = cmd.get("op")
        except (ValueError, AttributeError):
            self.send(c, dumps({"ok": False, "error": "not a JSON object"}))
            return
        pats = cmd.get("patterns") or ["*"]
        if op in ("watch", "recent", "state") and not (
                isinstance(pats, list) and all(wire.valid_pattern(p) for p in pats)):
            self.send(c, dumps({"ok": False, "error": f"bad patterns {pats!r}"}))
            return
        if op == "emit":
            self.publish(cmd.get("msg"), reply=c)
        elif op == "watch":
            c.watch = wire.matcher(pats)
        elif op == "recent":
            n = cmd.get("n", 50)
            n = n if isinstance(n, int) and n > 0 else 50
            self.send(c, dumps({"ok": True, "signals": self.history.recent(n, wire.matcher(pats))}))
        elif op == "state":
            self.send(c, dumps({"ok": True, "signals": self.history.state(wire.matcher(pats))}))
        elif op == "request":
            self.request(c, cmd.get("msg"))
        else:
            self.send(c, dumps({"ok": False, "error": f"unknown op {op!r}"}))

    def publish(self, raw, reply=None, now=None):
        """A signal from a source to the history and the watchers; False when it was refused or dropped."""
        now = time.time() if now is None else now
        msg, why = wire.normalise(raw, now)
        if msg is None:
            if reply is not None:
                self.send(reply, dumps({"ok": False, "error": why}))
            else:
                log(f"signals: refused: {why}")
            return False
        if msg["kind"] == "request":
            why = "a request needs the stream (request.py) to get its answer"
            if reply is not None:
                self.send(reply, dumps({"ok": False, "error": why}))
            return False
        if not self.flood.allow(msg["t"], time.monotonic()):
            return False
        self.deliver(msg)
        return True

    def deliver(self, msg):
        self.history.add(msg)
        line = None
        for c in list(self.clients.values()):
            if c.watch is not None and c.watch(msg["t"]):
                line = line or dumps(msg)
                self.send(c, line)

    def request(self, c, raw):
        msg, why = wire.normalise(raw, time.time())
        if msg is not None and msg["kind"] != "request":
            msg, why = None, "not a request"
        if msg is None:
            # The caller goes ahead anyway (request.py): say why, so its log shows a broken source
            self.send(c, dumps({"answer": "go", "error": why}))
            return
        self.deliver(msg)
        answer, extra = self.requests.decide(msg)
        self.send(c, dumps({"answer": answer, "id": msg["id"], **extra}))


def main():
    ap = argparse.ArgumentParser(description="Nightdrive's signal bus")
    ap.add_argument("--dir", default=None)
    args = ap.parse_args()
    b = Broker(args.dir or wire.runtime_dir())

    def stop(*_):
        raise SystemExit(0)    # at once: setting b.running would wait out select's second (PEP 475 retries it)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        b.run()
    finally:
        b.close()


if __name__ == "__main__":
    main()
