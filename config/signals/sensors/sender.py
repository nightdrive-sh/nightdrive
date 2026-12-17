"""The sensors' way onto the bus: one datagram per signal (wire.py), and the states the bus missed sent again (#3801).

  send = Sender(directory, "logind")
  send("presence", {"state": "idle", "since": …}, "state")   → True when the bus took it

Sending never waits: with no broker the datagram fails at once. An event that fails is lost, as before: it happened
while no one listened. A state that fails is kept, in order, and tried again every RETRY_S until the bus is back, so
what changed while it was down (a restart, a crash) reaches it then, with the time it changed. The broker keeps the
states it had across its restart (broker.py › states.json), so between them `signals state` is whole again within a
second or two without the sensors restarting. Only states are kept: a sensor's own value is what a rule's while
reads, and the bus can't know it changed otherwise until it changes again.

A sensor that starts again asks the bus what it holds of its own states (states()), so a value that stopped while it
was down (a game closed, a recording ended) goes as off instead of staying on until the next change (#4690).
"""
import json, os, socket, threading, time

RETRY_S = 1.0        # s between tries while the bus is away; the broker's own restart takes about a second
ASK_TIMEOUT = 1.0    # s for the bus to answer states(); a stuck bus mustn't hold a sensor's start
MAX_UNSENT = 500     # states kept for the bus at most; past that the oldest go (a long-gone bus, a chatty source)


class Sender:
    def __init__(self, directory, src, retry_s=RETRY_S):
        self.path = os.path.join(directory, "emit.sock")
        self.stream = os.path.join(directory, "signals.sock")
        self.src = src
        self.retry_s = retry_s
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        # A broker that is stuck and doesn't read fills its queue: then a send fails (EAGAIN) instead of waiting (#4690)
        self.sock.setblocking(False)
        # One lock over the socket and the queue: the retry thread and the sensor's loop never send out of order
        self.lock = threading.Lock()
        self.unsent = []          # payloads of states the bus didn't take, oldest first
        self.retrying = False

    def __call__(self, topic, data, kind="event"):
        msg = {"t": topic, "kind": kind, "src": self.src, "ts": round(time.time(), 3), "data": data}
        payload = json.dumps(msg, ensure_ascii=False).encode(errors="replace")     # a name that isn't UTF-8: wire.clean
        with self.lock:
            # The ones waiting go first: a state sent now must not be overtaken by an older one of the same topic
            if self.unsent and not self._flush():
                return self._failed(topic, kind, payload, "the bus is away")
            try:
                self.sock.sendto(payload, self.path)
                return True
            except OSError as e:
                return self._failed(topic, kind, payload, e.strerror or e)

    def states(self, topic, timeout=ASK_TIMEOUT):
        """The bus's current values of a state topic (one per key), or None when the bus didn't answer."""
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            with s:
                s.connect(self.stream)
                f = s.makefile("rwb")
                f.write(json.dumps({"op": "state", "patterns": [topic]}).encode() + b"\n")
                f.flush()
                reply = json.loads(f.readline() or b"{}")
        except (OSError, ValueError):
            return None
        got = reply.get("signals") if isinstance(reply, dict) and reply.get("ok") else None
        return [m for m in got if isinstance(m, dict) and isinstance(m.get("data"), dict)] if isinstance(got, list) else None

    def _failed(self, topic, kind, payload, why):
        print(f"{self.src}: {topic} not sent ({why})", flush=True)
        if kind == "state":
            self.unsent.append(payload)
            del self.unsent[:-MAX_UNSENT]
            if not self.retrying:
                self.retrying = True
                threading.Thread(target=self._retry, name="signals-retry", daemon=True).start()
        return False

    def _flush(self):
        """Sends what waits, in order, under the lock → whether all of it went."""
        while self.unsent:
            try:
                self.sock.sendto(self.unsent[0], self.path)
            except OSError:
                return False
            del self.unsent[0]
        return True

    def _retry(self):
        while True:
            time.sleep(self.retry_s)
            with self.lock:
                if self._flush():
                    print(f"{self.src}: the bus is back: the states it missed sent", flush=True)
                    self.retrying = False
                    return
