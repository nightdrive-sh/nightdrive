"""The sessions' snapshot on the Hub (#4073, protocol.md › The snapshot): what Companion's Sessions shows, written to
the Hub joined (`nightdrive hub join`) as companion/<host>/sessions.json, so Nightdrive's iOS app can show it, read
only and dimmed, while this computer is off or asleep.

It is written when the sessions change, at most once a MIN_GAP, once a HEARTBEAT when nothing changes (so its time
says how fresh it is after a crash), and at once before sleep or shutdown (flush: sleepsave.py, sleepwatch.py, the
server's SIGTERM). A lid close leaves no time for that, as the network goes with it (#6081): so what matters most, a
session's state and what it asks (pressing), doesn't wait for the MIN_GAP but only QUICK_GAP, while its last line, which
changes all the time as it works, does. Only what the page already shows goes: no permission request's id (which answers it) and no Review text
(a tool's input whole may be long and hold a file's content), and the last line cut to MAX_LAST characters.

The Hub keeps every version (pruned after 90 days by its nightly timer); a write of the same content is no new one.
"""
import collections
import json
import os
import socket
import sys
import threading
import time

# Appended, not first: the Hub's lib has a devices.py of its own, and Companion's must stay the one `import devices` finds
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))),
                                "hub", "lib"))
try:
    import client as hubclient  # noqa: E402  (config/hub/lib)
    import manifest as hubmanifest  # noqa: E402
    import settings as hubsettings  # noqa: E402
except ImportError:     # Companion copied without the rest of Nightdrive (the iOS app's simulator tests): no snapshot
    hubclient = hubmanifest = hubsettings = None

COLLECTION = "companion"
FORMAT = 1
MIN_GAP = 60          # seconds between two writes of changed sessions
QUICK_GAP = 5         # seconds between two writes when a session's state changed
QUICK_MANY = 20       # such writes in QUICK_SPAN at most, then the MIN_GAP: the Hub gets at most twice the writes
QUICK_SPAN = 1200
FAILED_FOR = 15       # seconds after a failed write that a sleep tries no other
HEARTBEAT = 600       # seconds after which the same sessions are written again, for a fresh time
MAX_LAST = 400        # characters of a session's last line
MAX_QUESTION = 2000   # characters of a question or an option's description
TIMEOUT = 8           # seconds a write may take: a flush before shutdown has ~5 (logind's InhibitDelayMaxSec)
# The fields of a session as the page shows them (sessions.js), and nothing else
# parentTask, parentTitle: the task a run is inside, while that task's own run is hidden (#4501)
FIELDS = ("id", "project", "name", "topic", "task", "run", "pm", "state", "since", "started", "done", "asks",
          "parentTask", "parentTitle")


def host():
    return socket.gethostname().split(".")[0]


def path(name=None, file="sessions.json"):
    return f"{name or host()}/{file}"


def _cut(text, n):
    text = str(text or "")
    return text if len(text) <= n else text[:n - 1] + "…"


def _session(s):
    out = {k: s[k] for k in FIELDS if k in s}
    if s.get("last"):
        out["last"] = _cut(s["last"], MAX_LAST)
    p = s.get("permission")
    if p:
        # what it asks as the tile says it; a request too long to show stays "too long" here too
        out["permission"] = {"tool": str(p.get("tool", "")), "what": _cut(p.get("what"), MAX_LAST) if p.get("allow") else ""}
    q = s.get("question")
    if q:
        out["question"] = {"questions": [
            {"question": _cut(x.get("question"), MAX_QUESTION), "header": str(x.get("header") or ""),
             "multiSelect": bool(x.get("multiSelect")),
             "options": [{"label": _cut(o.get("label"), MAX_LAST), "description": _cut(o.get("description"), MAX_QUESTION)}
                         for o in x.get("options") or []]}
            for x in q.get("questions") or []]}
    return out


def public(sessions):
    """The sessions as the snapshot has them (no time: two looks with the same sessions are the same)."""
    return [_session(s) for s in sessions or []]


def pressing(sessions):
    """What of the sessions doesn't wait for the MIN_GAP: which there are, each one's state and what it asks."""
    return {s.get("id"): [s.get(k) for k in ("state", "done", "asks", "permission", "question")] for s in sessions}


def document(sessions, name, at):
    """The file's content: {format, host, at (epoch ms: when the sessions were read), sessions}."""
    return json.dumps({"format": FORMAT, "host": name, "at": int(at * 1000), "sessions": sessions},
                      ensure_ascii=False, separators=(",", ":")).encode()


class Writer:
    """offer(sessions) after each look; a thread of its own writes, so a slow Hub never holds the looks up.

    The calendar's copy (calendarcopy.py) is written the same way: its own file, shape, document and heartbeat."""

    def __init__(self, name=None, clock=time.time, config=None, file="sessions.json", shape=None, make=None,
                 heartbeat=None, pressing=None, gone=None):
        self.name = name or host()
        self.clock = clock
        self.config = config or (hubsettings.load_config if hubsettings else lambda: None)
        self.file = file
        self.shape = shape or public        # what is offered → what is written (and compared)
        self.make = make or document        # (shaped, host, at) → the file's bytes
        self.heartbeat = heartbeat          # None: HEARTBEAT, read when due (the tests patch it)
        self.pressing = pressing            # what is written → what of it is written soon; None: nothing
        self.gone = gone or (lambda: False)     # there is no network (netstate.py): nothing is tried until back()
        self.quick = collections.deque()    # when the last such writes were
        self.cond = threading.Condition()
        self.latest = None        # (public sessions, when read)
        self.written = None       # the public sessions last written
        self.written_at = 0.0
        self.version = 0          # the Hub's version of the file as last seen: a write's base
        # After a failed write, the next not before this: a look offered meanwhile (every 1.5 s while the page is open)
        # would wake the thread at once, and an unreachable Hub got a request each time (#4779)
        self.retry_at = 0.0
        self.failed_at = float("-inf")
        self.backs = 0            # how many times the network has come back: a write from before that failed for its lack
        self.lock = threading.Lock()     # one write at a time: the thread's or a flush's
        self.thread = None

    def joined(self):
        return bool(self.config())

    def offer(self, sessions):
        with self.cond:
            self.latest = (self.shape(sessions), self.clock())
            self.cond.notify()
        if self.thread is None:
            self.thread = threading.Thread(target=self._loop, daemon=True)
            self.thread.start()

    def due(self):
        """Seconds until the latest look is to be written (0: now), or None when it needn't or can't be."""
        if self.latest is None or self.gone():
            return None
        now = self.clock()
        gap = now - self.written_at
        if self.latest[0] != self.written:
            wait = min(MIN_GAP - gap, self._quick_wait(now, gap))
        else:
            wait = (HEARTBEAT if self.heartbeat is None else self.heartbeat) - gap
        return max(0.0, wait, self.retry_at - now)

    def _quick_wait(self, now, gap):
        """Seconds until the latest look may be written before its MIN_GAP: inf when nothing pressing changed"""
        if not self.pressing or self.written is None or self.pressing(self.latest[0]) == self.pressing(self.written):
            return float("inf")
        while self.quick and now - self.quick[0] >= QUICK_SPAN:
            self.quick.popleft()
        full = self.quick[0] + QUICK_SPAN - now if len(self.quick) >= QUICK_MANY else 0
        return max(QUICK_GAP - gap, full)

    def failing(self):
        """The Hub didn't take the last write, a moment ago: a sleep needn't wait for another try. Shorter than the wait
        for the next one, as a single request that got lost says little of the Hub a minute later"""
        return self.clock() - self.failed_at < FAILED_FOR

    def back(self):
        """The network is there again: what failed without it (a sleep, a lost Wi-Fi) doesn't wait for its MIN_GAP"""
        with self.cond:
            self.backs += 1
            self.retry_at, self.failed_at = 0.0, float("-inf")
            self.cond.notify()

    def _loop(self):
        while True:
            with self.cond:
                wait = self.due()
                if wait is None or wait > 0:
                    self.cond.wait(wait)
                    continue
            self.write()     # a failure sets retry_at, which due() keeps to

    def flush(self, timeout=None):
        """Write the latest look now, whatever the gap (before sleep, at shutdown). True when it was written.
        timeout: seconds each step of it may take, TIMEOUT unless given: before a sleep, when it isn't tried without a
        network either, as it would only hang into the sleep and fail after it"""
        return not (timeout is not None and self.gone()) and self.write(timeout)

    def write(self, timeout=None):
        timeout = TIMEOUT if timeout is None else timeout
        cfg = self.config()
        with self.cond:
            latest, backs = self.latest, self.backs
        if latest is None:
            return False
        if not cfg:
            self._failed(backs)      # not joined: looked at again in a while
            return False
        sessions, at = latest
        body = self.make(sessions, self.name, at)
        if not self.lock.acquire(timeout=timeout):      # another write is still at it: the Hub doesn't answer
            return False
        try:
            hub = hubclient.Client(cfg["url"], cfg.get("server"), timeout=timeout)
            try:
                for _ in range(2):
                    try:
                        got = hub.put(COLLECTION, path(self.name, self.file), body, self.version, hubmanifest.data_hash(body))
                        self.version = got.get("version", self.version)
                        break
                    except hubclient.Conflict as c:     # a first write, or written before this server started
                        self.version = c.state.version
                else:
                    self._failed(backs)
                    return False
            except (hubclient.Offline, hubclient.ServerChanged, hubclient.HubError, ValueError) as e:
                print(f"companion: {self.file} not written to the Hub:", e, flush=True)
                self._failed(backs)
                return False
            finally:
                hub.close()
        finally:
            self.lock.release()
        with self.cond:
            now = self.clock()
            if now - self.written_at < MIN_GAP:
                self.quick.append(now)
            self.written, self.written_at, self.retry_at = sessions, now, 0.0
        return True

    def _failed(self, backs):
        with self.cond:
            if backs == self.backs:
                self.failed_at = self.clock()
                self.retry_at = self.failed_at + MIN_GAP
