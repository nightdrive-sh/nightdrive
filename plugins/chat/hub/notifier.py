"""The Hub's own small Chat client (#5164): always connected to the Hub's soju, it sends a mention or a private line to
the phone on Nightdrive's push route (Companion's relay, notify.nightdrive.sh, end-to-end encrypted), as Remind's
reminders go. No soju webpush: soju sends only to public addresses, and the phone's app takes only its relay's.

- One Session per network, as Chat's own (BIND): a line that arrives live, never history.
- What notifies is mention.py's, as on the desktop. A line waits DELAY seconds first: read on any device meanwhile
  (soju's read marker reaches past it, or one's own line came after it there), it goes nowhere.
- Muted channels and people (hubconf's settings.json) send nothing.
- Each line once: its msgid is kept (notified.json), so a restart doesn't send it again.
- The sending is phones.py's (config/companion/lib), shared with the Hub's reminders. The keys and the phones'
  subscriptions are the computers' own (push/<host>.json, hubconf.share_push), read from the Hub's data folder
  (protocol.md › On the Hub's disk: files/ is there to read). A phone subscribed through two computers gets it once,
  through the newest subscription. An address the relay says is gone (404, 410) isn't used again by this service; the
  computer drops its own when the phone tells it.
"""

import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))
sys.path.insert(0, os.path.join(REPO, "config/companion/lib"))
import hubconf  # noqa: E402
import ircclient  # noqa: E402
import mention  # noqa: E402
import phones  # noqa: E402  (config/companion/lib)
from network import plain  # noqa: E402

DELAY = float(os.environ.get("CHAT_NOTIFY_DELAY") or 60)   # seconds a line may be read elsewhere before it goes
KEEP = 2000               # msgids remembered


class Pushes(phones.Pushes):
    """The phones to notify (phones.py), from the computers' push files in the Hub's data folder."""

    def __init__(self, data, send=None):
        super().__init__(lambda: phones.in_folder(os.path.join(data, "chat", "files")), send, who="notifier")

    def push(self, content):
        """content: the plaintext dict. Returns how many relays took it."""
        return len(super().push(json.dumps(content, ensure_ascii=False).encode()))


def content(kind, net_name, target, sender, text, key):
    """The push's plaintext (protocol.md › Push): a person's line under their name, a mention under the channel's."""
    if kind == "message":
        title, body = sender, text
    else:
        title, body = f"{target} · {net_name}", f"{sender}: {text}"
    return {"title": title[:phones.TITLE], "body": mention.body(body), "app": "chat", "open": "chat:" + key}


class Watch(threading.Thread):
    """One network: its Session's lines, and the lines waiting for their DELAY."""

    def __init__(self, n, addr, user, password, owner):
        super().__init__(daemon=True, name="notify-" + n.get("name", n["id"]))
        self.n, self.addr, self.user, self.password, self.o = n, addr, user, password, owner
        self.key = n.get("name") or n["id"]
        self.waiting = []          # [(due, msg dict)]
        self.stop = threading.Event()

    def run(self):
        delay = 2
        while not self.stop.is_set():
            try:
                self.s = ircclient.Session(self.addr, self.user, self.password, self.n["id"], nick=self.n.get("nickname"))
                delay = 2
                self.loop()
            except (OSError, ircclient.IRCError) as e:
                print(f"notifier: {self.key}: {e}", flush=True)
            if self.stop.wait(delay):
                return
            delay = min(delay * 2, 60)

    def loop(self):
        while not self.stop.is_set():
            try:
                m = self.s.recv(1.0)
            except ircclient.IRCError as e:
                if str(e) != "no reply":
                    raise
                m = None
            if m is not None:
                self.line(m)
            self.s.events.clear()
            now = time.monotonic()
            # One at a time, taken off before it is looked at: due() reads lines, and one's own reply among them
            # drops the conversation's other waiting lines (line())
            while True:
                ready = next((w for w in self.waiting if w[0] <= now), None)
                if ready is None:
                    break
                self.waiting = [w for w in self.waiting if w is not ready]
                self.due(ready[1])

    def nicks(self):
        return (self.s.nick, self.n.get("nickname", ""))

    def line(self, m):
        if m.command != "PRIVMSG" or len(m.params) < 2 or "batch" in m.tags:
            return
        text = plain(m.params[-1])
        if text.startswith("\x01"):
            if not text.strip("\x01").startswith("ACTION "):
                return
            text = text.strip("\x01")[7:]
        target = m.params[0]
        ischan = lambda t: t[:1] in self.s.isupport.get("CHANTYPES", "#&")     # noqa: E731
        where = target if ischan(target) or m.nick == self.s.nick else m.nick
        if m.nick == self.s.nick:       # one's own, from any device: what came before it there is read
            self.waiting = [w for w in self.waiting if w[1]["where"].lower() != where.lower()]
            return
        kind = mention.kind(target, m.nick, text, self.nicks(), ischan)
        msgid = m.tags.get("msgid", "")
        if not kind or (msgid and self.o.done(msgid)):
            return
        self.waiting.append((time.monotonic() + DELAY, {
            "kind": kind, "where": where, "from": m.nick, "text": text, "id": msgid,
            "time": m.tags.get("time", "")}))

    def marker(self, where):
        """soju's read marker of where; the other lines read meanwhile are looked at as any line is."""
        try:
            ircclient.check_target(where)
            self.s.send(f"MARKREAD {where}")
            got = self.s.until(lambda m: m.command == "MARKREAD" and m.params[0].lower() == where.lower(),
                               fail=("MARKREAD",))
        except (ircclient.IRCError, ValueError):
            return ""
        for m in got[:-1]:
            self.line(m)
        v = got[-1].params[1] if len(got[-1].params) > 1 else "*"
        return "" if v == "*" else v.removeprefix("timestamp=")

    def due(self, msg):
        key = f"{self.key}/{msg['where']}"
        if key.lower() in self.o.muted():
            return
        marker = self.marker(msg["where"])
        if marker and msg["time"] and marker >= msg["time"]:
            return          # read on a device meanwhile
        if msg["id"]:
            self.o.remember(msg["id"])
        self.o.pushes.push(content(msg["kind"], self.n.get("name", self.key), msg["where"], msg["from"], msg["text"],
                                   key))


class Notifier:
    def __init__(self, addr, user, password, data, base, send=None):
        self.addr, self.user, self.password = addr, user, password
        self.data, self.base = data, base
        self.pushes = Pushes(data, send)
        self.watches = {}
        self._lock = threading.Lock()
        self._done = self._load()

    def _load(self):
        got = hubconf._read("notified.json", [], self.base)
        return [x for x in got if isinstance(x, str)][-KEEP:]

    def done(self, msgid):
        with self._lock:
            return msgid in self._done

    def remember(self, msgid):
        with self._lock:
            self._done = (self._done + [msgid])[-KEEP:]
            hubconf.write("notified.json", self._done, self.base)

    def muted(self):
        return hubconf.muted(os.path.join(self.data, "chat", "files"))

    def refresh(self):
        """A Watch for every network soju has, a new one as it comes, gone as it goes."""
        b = ircclient.Bouncer(self.addr, self.user, self.password)
        try:
            nets = {n["id"]: n for n in b.networks()}
        finally:
            b.close()
        for nid in [i for i in self.watches if i not in nets]:
            self.watches.pop(nid).stop.set()
        for nid, n in nets.items():
            if nid not in self.watches or not self.watches[nid].is_alive():
                self.watches[nid] = Watch(n, self.addr, self.user, self.password, self)
                self.watches[nid].start()

    def run(self, every=30, stop=None):
        stop = stop or threading.Event()
        while not stop.is_set():
            try:
                self.refresh()
            except (OSError, ircclient.IRCError) as e:
                print(f"notifier: soju: {e}", flush=True)
            stop.wait(every)
        for w in self.watches.values():
            w.stop.set()
