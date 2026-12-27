#!/usr/bin/python3 -I
"""The signal bus: one process that passes Nightdrive's signals to whoever watches (Dashboard #3747, #3751).

  broker.py [--dir DIR]     DIR for the sockets: $XDG_RUNTIME_DIR/nightdrive unless given (the tests' own)

nightdrive-signals.service runs it in the session. One thread, a selectors loop: nothing a client does can make it
wait. The sockets (wire.py) and what goes over the stream, one JSON command per line:
  {"op": "emit", "msg": {…}}                  a signal, as a datagram on emit.sock carries one; no reply
  {"op": "watch", "patterns": ["mail.*"]}     from now on, every signal that matches, one line each; "shows":
                                              ["hold"] marks a client that shows the hold card (holds.py)
  {"op": "recent", "n": 50, "patterns": […]}  one line back: {"ok": true, "signals": [oldest … newest]}
  {"op": "state", "patterns": […]}            one line back: {"ok": true, "signals": [each state topic's latest]}
  {"op": "request", "msg": {…}}               request.py: the answer, and the request passes as a signal too
  {"op": "decide", "id": …, "answer": "go"}   a held request's choice (the card's, or `signals decide`); {"ok": …}
  {"op": "held"}                              {"ok": true, "held": [the requests held now]}: a card catching up
  {"op": "alarm", "title": …, "text": …}      raises an alarm (alarms.py); {"ok": true, "alarm": {…}}
  {"op": "alarms"}                            {"ok": true, "alarms": [the alarms up, oldest first]}
  {"op": "ack", "id": ID | "all"}             acknowledges; {"ok": true, "acked": […]}
  {"op": "unack", "ids": [ID, …]}             the undo of an ack: up again as they were
  {"op": "clients"}                           {"ok": true, "clients": [{"pid", "patterns"}]}: who else is connected;
                                              patterns null for one that doesn't watch (sandbox crash names a lost one)
  {"op": "reload"}                            the catalogue and the rules read again; {"ok": true}
A bad line gets {"ok": false, "error": …} and the connection stays. So does one whose handling fails in a way nobody
foresaw: each command, datagram and tick runs in guard(), which tells the journal and goes on, as the bus ending would
lose its history and what is sent meanwhile for everyone (#4684).

Limits, so a broken source can't slow the desktop (limits.py): an event topic passes at most FLOOD_RATE a second and
the rest is dropped; a state is coalesced instead, never dropped, its latest value passing once a period; a watcher
that doesn't read gets MAX_OUT bytes queued and is then let go; a line over wire.MAX_DATAGRAM ends its connection. Requests aren't limited: each
waits for its answer.
"""
import argparse, errno, json, os, selectors, signal, socket, struct, sys, time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import wire  # noqa: E402
import catalog  # noqa: E402
from history import History  # noqa: E402
from limits import Coalesce, Flood, FLOOD_RATE, log  # noqa: E402,F401  (FLOOD_RATE: the tests read it here)
from alarms import Alarms  # noqa: E402
from holds import Holds  # noqa: E402
import states_file  # noqa: E402
from rules_engine import Engine  # noqa: E402

MAX_OUT = 1024 * 1024    # bytes queued for one slow watcher before it is dropped


def dumps(obj):
    return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode(errors="replace")


def failure(e):
    """An unforeseen error for the journal, in a line: what it was (short: a UnicodeEncodeError's repr has the whole
    text) and where."""
    tb = e.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    where = f" ({os.path.basename(tb.tb_frame.f_code.co_filename)}:{tb.tb_lineno})" if tb else ""
    return repr(e)[:200] + where


class Client:
    def __init__(self, sock):
        self.sock = sock
        self.inbuf = b""
        self.out = bytearray()
        self.watch = None       # a matcher once it watches
        self.patterns = None    # … and what it was made of
        self.shows = ()         # the cards it shows: ("hold",) for Quickshell's HoldCard

    def pid(self):
        """The process that connected"""
        return struct.unpack("3i", self.sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]


class Broker:
    def __init__(self, directory):
        self.dir = directory
        self.sel = selectors.DefaultSelector()
        self.history = History()
        # The states from before a restart, as they were: not delivered again, so no rule fires for them (#3801)
        login = states_file.current_login(directory)
        self.states = states_file.Keeper(os.path.join(directory, states_file.NAME), login=login)
        kept, kept_login = states_file.load_kept(self.states.path)
        for msg in kept:
            self.history.retained[(msg["t"], msg.get("key", ""))] = msg
        self.flood = Flood()
        self.coalesce = Coalesce(self.flood)
        self.load_catalogue()
        self.clients = {}
        self.alarms = Alarms(directory, self.deliver, lambda: self.showing("alarm"), self.notify, log)   # #3754
        self.rules = Engine(self.deliver, self.history.current, log,     # rules_engine.py: the rules (#3752)
                            alarm=self.alarms.from_action)
        self.rules.set_catalogue(self.entries)                           # and the default ones (#3776)
        # their for counts go on (#4687), unless another login kept them: then this start is a login (#4943)
        self.rules.restored(self.history.state(), same_login=kept_login == login)
        self.holds = Holds(self.rules, self.deliver, lambda c, obj: self.send(c, dumps(obj)),
                           lambda: self.showing("hold"), log)
        self.running = True

    def load_catalogue(self):
        """The catalogue's entries by topic: a signal's key field and a state's coalesce_ms come from there. Read at
        start and on reload; a broken plugin file leaves only its own entries out (catalog.load)."""
        try:
            entries, problems = catalog.load()
        except Exception as e:      # a broken catalogue must not stop the bus: it runs without one
            entries, problems = [], [f"the catalogue: {e}"]
        for p in problems:
            log(f"signals: catalogue: {p}")
        self.index = catalog.Index(entries)
        self.entries = entries

    def showing(self, card):
        """Whether a client that shows this card (hold, alarm) is connected: Quickshell's HoldCard, AlarmCard."""
        return any(card in c.shows for c in self.clients.values())

    def notify(self, title, text, cause={}):   # noqa: B006 (only read)
        """An alarm with no card to show it: a critical notification, pinned, so it isn't lost (alarms.py). cause: the
        signal its text came from, for Claude's view of the notification (actions.cause_of)."""
        import actions
        self.guard("an alarm's notification", self.rules.spawn,
                   actions.notify_argv(title, text, "lucide:siren", "critical", pinned=True, cause=cause), {})

    def guard(self, what, f, *args):
        """f(*args), an unforeseen error of it told in the journal instead of ending the bus → (its value, None) or
        (None, the error). Only Exception: stop()'s SystemExit goes through (#4046). Not for the sockets' own steps
        (accept): there an error that stays (no file descriptors left) would spin the loop, and a restart mends it."""
        try:
            return f(*args), None
        except Exception as e:
            log(f"signals: {what} failed: {failure(e)}")
            return None, e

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
        # The states coalesce still held go into the history unsent, so the saved file has the latest value and
        # not the one before it (a sender doesn't send it again: the bus had taken it). No rule fires for them now:
        # the bus is stopping (#4690)
        for msg in self.coalesce.drain():
            self.history.add(msg)
            self.states.changed()
        self.states.tick(self.history.state, time.monotonic(), force=True)
        for p in getattr(self, "paths", ()):
            try:
                os.unlink(p)
            except OSError:
                pass

    def run(self):
        self.bind()
        log(f"signals: listening in {self.dir}")
        while self.running:
            due = self.coalesce.next()
            wait = 1.0 if due is None else min(1.0, max(0.0, due - time.monotonic()))
            save = self.states.wait(time.monotonic())
            wait = wait if save is None else min(wait, save)
            for key, mask in self.sel.select(timeout=wait):
                key.data(key.fileobj, mask)
            if due is not None:
                for msg in self.coalesce.due(time.monotonic()):
                    self.guard(msg["t"], self.deliver, msg)
            self.guard("the rules' tick", self.rules.tick)
            self.guard("the holds' tick", self.holds.tick)
            self.states.tick(self.history.state, time.monotonic())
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
        if self.clients.pop(c.sock, None) is not None:
            self.guard("a caller's going", self.holds.gone, c)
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
            self.guard("a datagram", self.datagram, data)

    def datagram(self, data):
        try:
            msg = json.loads(data)
        except (ValueError, RecursionError) as e:
            log(f"signals: a bad datagram: {e}")
            return
        self.publish(msg)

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
                _, e = self.guard("a command", self.command, c, line)
                if e is not None and c.sock in self.clients:
                    # "answer" too: a request's caller reads only that, and goes ahead instead of waiting (request.py)
                    self.send(c, dumps({"ok": False, "answer": "go", "error": f"the bus failed on it: {failure(e)}"}))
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
        except (ValueError, AttributeError, RecursionError):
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
            c.watch, c.patterns = wire.matcher(pats), pats
            shows = cmd.get("shows") or ()
            c.shows = tuple(x for x in shows if isinstance(x, str)) if isinstance(shows, list) else ()
        elif op == "recent":
            n = cmd.get("n", 50)
            n = n if isinstance(n, int) and n > 0 else 50
            self.send(c, dumps({"ok": True, "signals": self.history.recent(n, wire.matcher(pats))}))
        elif op == "state":
            self.send(c, dumps({"ok": True, "signals": self.history.state(wire.matcher(pats))}))
        elif op == "request":
            self.request(c, cmd.get("msg"))
        elif op == "decide":
            why = self.holds.decide_op(cmd.get("id"), cmd.get("answer"), cmd.get("by") or "card")
            self.send(c, dumps({"ok": True} if why is None else {"ok": False, "error": why}))
        elif op == "held":
            self.send(c, dumps({"ok": True, "held": self.holds.pending()}))
        elif op == "clients":
            others = [x for x in self.clients.values() if x is not c]
            self.send(c, dumps({"ok": True, "clients": [{"pid": x.pid(), "patterns": x.patterns} for x in others]}))
        elif op == "alarms":
            self.send(c, dumps({"ok": True, "alarms": self.alarms.up}))
        elif op == "alarm":
            why = "an alarm needs a text"
            try:
                a = self.alarms.raise_(cmd.get("title"), cmd.get("text"), label=cmd.get("label"))
            except ValueError as e:
                a, why = None, str(e)
            self.send(c, dumps({"ok": True, "alarm": a} if a else {"ok": False, "error": why}))
        elif op == "unack":
            ids = cmd.get("ids") if isinstance(cmd.get("ids"), list) else []
            back = self.alarms.unack(ids)
            self.send(c, dumps({"ok": True, "alarms": back} if back else
                               {"ok": False, "error": "none of them was acknowledged just now"}))
        elif op == "ack":
            gone = self.alarms.ack(cmd.get("id"), cmd.get("by") or "card")
            self.send(c, dumps({"ok": True, "acked": gone} if gone else
                               {"ok": False, "error": f"no alarm {cmd.get('id')!r} is up"}))
        elif op == "reload":
            self.load_catalogue()
            self.rules.set_catalogue(self.entries)
            self.rules.reload()
            self.send(c, dumps({"ok": True}))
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
        entry = self.index.get(msg["t"])
        if entry is not None and "key" not in msg and entry.get("key") in msg["data"]:
            v = msg["data"][entry["key"]]       # the catalogue names the field that tells instances apart
            if isinstance(v, (str, int, float)) and not isinstance(v, bool) and str(v):
                msg["key"] = str(v)[:wire.MAX_KEY]
        mono = time.monotonic()
        if msg["kind"] == "state":
            period = (entry.get("coalesce_ms", 0) if entry else 0) / 1000
            if not self.coalesce.offer(msg, period, mono):
                return True          # held: its latest passes when the period ends
        elif not self.flood.allow(msg["t"], mono):
            return False
        self.deliver(msg)
        return True

    def deliver(self, msg):
        """A signal accepted: to the history, the watchers and the rules → the rules it fired. The rules' own
        (rule.fired) and the holds' (request.held) come back here."""
        if "v" not in msg:
            msg, why = wire.normalise(msg, time.time())
            if msg is None:
                log(f"signals: one of the bus's own refused: {why}")
                return []
        prev = self.history.current(msg["t"], msg.get("key", "")) if msg["kind"] == "state" else None
        self.history.add(msg)
        if msg["kind"] == "state":
            self.states.changed()
        line = None
        for c in list(self.clients.values()):
            if c.watch is not None and c.watch(msg["t"]):
                line = line or dumps(msg)
                self.send(c, line)
        fired = self.rules.on_signal(msg, prev) if msg["kind"] == "state" else self.rules.on_signal(msg)
        self.holds.on_signal(msg)
        return fired

    def request(self, c, raw):
        msg, why = wire.normalise(raw, time.time())
        if msg is not None and msg["kind"] != "request":
            msg, why = None, "not a request"
        if msg is None:
            # The caller goes ahead anyway (request.py): say why, so its log shows a broken source
            self.send(c, dumps({"answer": "go", "error": why}))
            return
        fired = self.deliver(msg)
        answer, extra = self.holds.decide(msg, fired, c)
        self.send(c, dumps({"answer": answer, "id": msg["id"], **extra}))


def main():
    ap = argparse.ArgumentParser(description="Nightdrive's signal bus")
    ap.add_argument("--dir", default=None)
    args = ap.parse_args()
    b = Broker(args.dir or wire.runtime_dir())

    def stop(*_):
        # Both: the raise stops it at once (b.running alone would wait out select's second, as PEP 475 retries it),
        # but a raise that lands in a finaliser (a reaped Popen's __del__) is only printed and swallowed, and then
        # b.running still ends the loop within that second instead of never (#4046)
        b.running = False
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        b.run()
    finally:
        b.close()


if __name__ == "__main__":
    main()
