#!/usr/bin/env python3
"""Chat's watcher (#5280): keeps the top bar's Chat icon and menu right while Chat's window is closed.

With the window closed nothing of Chat's runs but soju (chatd is the window's), so this small client of soju does, as
the Hub's notifier (../hub/notifier.py) does there. One connection lists the networks and their state
(soju.im/bouncer-networks-notify tells each change); one per network, bound to it as the window's are, reads its
channels, the people one talks with, their read markers and the lines after them (unseen.py's rule), then follows
what comes: a line, a marker moved on any device (draft/read-marker: soju tells every client of the user), a join or a
part. What it knows goes to one file, written whole on each change, $XDG_STATE_HOME/nightdrive/chat/unseen.json: the
bar's ../status reads the dot from it and ../ChatMenu.qml the rows. A change to the dot or the state refreshes the
bar's module at once (`qs ipc call bar refreshModule chat`, as Ferry's hook does): no signal says a line was seen
(chat.mention and chat.message are the window's, and only while it lacks the keyboard), and the bar polls nothing.

Which soju: the Hub's where `hub setup … chat on` put one (hubconf.py), else this computer's own, used only while it
runs: nothing starts it but opening Chat (soju_service.py), so with it stopped the file says "off" and keeps what was
unseen. Runs as the user unit nightdrive-chat-watch (../systemd), enabled by Chat's install.

For tests and trials: --addr, --user, $CHAT_PASSWORD (testnet.py's soju), --home, --out.
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import history  # noqa: E402
import hubconf  # noqa: E402
import ircclient  # noqa: E402
import unseen  # noqa: E402
from network import QUIET, plain  # noqa: E402
from reserve import SERVICES  # noqa: E402
from soju_service import Soju  # noqa: E402

HOME = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nightdrive", "chat")
OUT = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "nightdrive", "chat",
                   "unseen.json")
NETWORKS = os.path.join(HERE, "networks.json")
OFF_WAIT = 10           # seconds between looks for this computer's soju while it isn't running (a socket's connect)
READ = 1.0              # seconds a read waits before the stop is looked at
HUB_CHECK = 30          # seconds between looks at whether a Hub's soju came or went (hub.json, synced in)


class Off(Exception):
    """This computer's soju isn't running: nothing is received, and what was unseen stays so."""


def bar_refresh():
    """The bar's Chat module read again now. Only on a desktop (a test has no XDG_RUNTIME_DIR of the user's)."""
    if not os.environ.get("XDG_RUNTIME_DIR"):
        return
    try:
        # --any-display: from a user unit qs may not see the session's display, and finds no bar without it
        subprocess.run(["qs", "ipc", "--any-display", "call", "bar", "refreshModule", "chat"], capture_output=True,
                       timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def write(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(doc, f, ensure_ascii=False)
    os.replace(tmp, path)       # whole: the menu's FileView never reads half of it


class Watcher:
    def __init__(self, home, known, out, addr=None, user=None, password=None, refresh=bar_refresh):
        self.home, self.known, self.out, self.refresh = home, known, out, refresh
        self.given = (addr, user, password) if addr else None
        self.lock = threading.RLock()
        self.convs = {}         # network key -> {target lower: unseen.Conversation}; kept while soju is away
        self.netinfo = {}       # soju's network id -> its attributes (name, state, error)
        self.nets = {}          # soju's network id -> Net
        self.state, self.why, self.hub = "starting", "", False
        self.last = None        # the document last written, without its time
        self.shown = None       # (state, dot) the bar was last told
        self.stop = threading.Event()

    # -- what Chat keeps (read anew each time: the window changes it)
    def _chat_state(self):
        try:
            with open(os.path.join(self.home, "state.json")) as f:
                got = json.load(f)
            return got if isinstance(got, dict) else {}
        except (OSError, ValueError):
            return {}

    def nick(self):
        return self._chat_state().get("nick", "")

    def info(self, key):
        return self.known.get(key) or hubconf.servers().get(key) or {"name": key}

    # -- which soju
    def soju(self):
        """(addr, user, password) of the soju to watch; Off while this computer's isn't running."""
        if self.given:
            return self.given
        hub = hubconf.hub()
        self.hub = bool(hub)
        if hub:
            return hubconf.addr(hub), hub["user"], hub["password"]
        s = Soju(self.home)
        if not s.answering():
            raise Off()
        try:
            with open(s.account) as f:
                user, password = f.read().split("\n")[:2]
        except (OSError, ValueError):
            raise Off() from None
        return s.addr, user, password

    def seed(self):
        """What the file had when the watcher last ran: after a restart (a login) this computer's soju isn't running
        until Chat opens, and what waited unseen still does. Each network's own reading replaces it once soju answers."""
        try:
            with open(self.out) as f:
                rows = json.load(f).get("conversations", [])
        except (OSError, ValueError, AttributeError):
            return
        with self.lock:
            for r in rows if isinstance(rows, list) else []:
                try:       # a row it can't read (a file edited by hand) is left out, not a crash at every start
                    if not isinstance(r["network"], str):
                        continue
                    c = unseen.Conversation.restored(r)
                    self.convs.setdefault(r["network"], {})[c.target.lower()] = c
                except (KeyError, TypeError, ValueError, AttributeError):
                    continue

    def run(self):
        self.seed()
        self.publish()
        delay = 5
        while not self.stop.is_set():
            wait = OFF_WAIT
            try:
                conn = self.soju()
                self.watch(conn)
                delay, wait = 5, 0      # the soju to follow changed (a Hub came or went): at once
            except Off:
                self.set_state("off")
            except (OSError, ircclient.IRCError) as e:
                try:
                    self.soju()
                    why = e.strerror if isinstance(e, OSError) and e.strerror else str(e)    # not "[Errno 111] …"
                    self.set_state("unreachable", why or type(e).__name__)
                    wait, delay = delay, min(delay * 2, 60)
                except Off:
                    self.set_state("off")       # soju stopped under the connection
            finally:
                self.end_nets()
            self.stop.wait(wait)
        self.set_state("stopped")

    def watch(self, conn):
        """The networks and their state, a Net for each, until the connection ends."""
        b = ircclient.Bouncer(*conn)
        try:
            listed = {n["id"]: n for n in b.networks()}
            # What soju no longer has (a server of one's own removed on another computer meanwhile, another soju since
            # a Hub came or went) goes, with its rows: else its dot would stay for good
            with self.lock:
                self.netinfo = listed
                names = {n.get("name") or nid for nid, n in listed.items()}
                for key in [k for k in self.convs if k not in names]:
                    del self.convs[key]
            for nid in listed:
                self.start_net(nid, conn)
            b.events.clear()
            self.set_state("ok")
            hub_at = time.monotonic()
            while not self.stop.is_set():
                if not self.given and time.monotonic() - hub_at > HUB_CHECK:
                    hub_at = time.monotonic()
                    if bool(hubconf.hub()) != self.hub:
                        return
                try:
                    got = [b.recv(READ)]
                except ircclient.IRCError as e:
                    if str(e) != "no reply":
                        raise
                    got = []
                for m in b.events + got:
                    if m.command == "BOUNCER" and len(m.params) > 2 and m.params[0] == "NETWORK":
                        self.network_changed(m.params[1], m.params[2], conn)
                b.events.clear()
        finally:
            b.close()

    def network_changed(self, nid, attrs, conn):
        if attrs == "*":            # removed (a server of one's own, on any computer)
            net = self.nets.pop(nid, None)
            if net:
                net.stop.set()
            with self.lock:
                gone = self.netinfo.pop(nid, {})
                self.convs.pop(gone.get("name", nid), None)
        else:
            with self.lock:
                self.netinfo[nid] = {**self.netinfo.get(nid, {"id": nid}), **ircclient.parse_tags(attrs)}
            self.start_net(nid, conn)
        self.publish()

    def start_net(self, nid, conn):
        if nid not in self.nets or not self.nets[nid].is_alive():
            self.nets[nid] = Net(self, nid, conn)
            self.nets[nid].start()

    def end_nets(self):
        for net in self.nets.values():
            net.stop.set()
        self.nets = {}

    def set_state(self, state, why=""):
        if self.stop.is_set() and state != "stopped":
            return          # ending: a connection failing as it closes doesn't say otherwise
        self.state, self.why = state, why
        self.publish()

    # -- the conversations, from the networks' threads
    def _key(self, net):
        """The network's key for the Net that is current only, else None: one of a soju left behind (a Hub came or
        went: ids are small numbers, the same in both) or of a network removed may still be reading, and what it read
        isn't this soju's."""
        if self.nets.get(net.nid) is not net or net.stop.is_set() or net.nid not in self.netinfo:
            return None
        return self.netinfo[net.nid].get("name") or net.nid

    def put(self, net, convs):
        """A network's conversations as just read."""
        with self.lock:
            key = self._key(net)
            if key:
                self.convs[key] = convs

    def line(self, net, where, channel, time_, sender, text, msgid, nicks):
        with self.lock:
            key = self._key(net)
            if not key:
                return False
            convs = self.convs.setdefault(key, {})
            c = convs.get(where.lower())
            if not c:
                if channel or where.lower() in SERVICES:
                    return False        # a channel one isn't on: not one's own
                c = convs[where.lower()] = unseen.Conversation(where, False)
            if not channel and sender.lower() == where.lower():
                c.target = sender       # a person's name as they write it (soju's TARGETS casefolds it)
            c.add(time_, sender, text, nicks, msgid)
            return True

    def mark(self, net, target, stamp):
        with self.lock:
            c = self.convs.get(self._key(net), {}).get(target.lower())
            if not c or not stamp or stamp <= c.marker:
                return False
            c.mark(stamp)
            return True

    def joined(self, net, channel, on):
        with self.lock:
            key = self._key(net)
            if not key:
                return
            convs = self.convs.setdefault(key, {})
            if on and channel.lower() not in convs:
                convs[channel.lower()] = unseen.Conversation(channel, True)
            elif not on:
                convs.pop(channel.lower(), None)

    # -- the file
    def document(self):
        with self.lock:
            muted, closed = hubconf.muted(), self._chat_state().get("closed", {})
            rows = []
            for key, convs in self.convs.items():
                info = self.info(key)
                quiet = QUIET | {q.lower() for q in info.get("quiet", [])}
                for c in convs.values():
                    low = c.target.lower()
                    if not c.channel and low in quiet and not (c.asked or c.marker):
                        continue        # a service's unasked words: the window doesn't show them either
                    at = closed.get(f"{key}/{low}") if not c.channel else None
                    if at and c.latest <= at:
                        continue        # closed in the window, and no one has written since
                    rows.append(unseen.row(key, info.get("name", key), c, muted))
            rows = unseen.order(rows)
            nets = [{"network": n.get("name", nid), "name": self.info(n.get("name", nid)).get("name", n.get("name", nid)),
                     "state": n.get("state", ""), "error": n.get("error", "")}
                    for nid, n in sorted(self.netinfo.items())]
        return {"state": self.state, "why": self.why, "hub": self.hub, "unseen": unseen.total(rows),
                "networks": nets if self.state == "ok" else [], "conversations": rows}

    def publish(self):
        # Built and written under one lock: else a document built before another thread's newer one could be
        # written after it, and the dot it had cleared would come back
        with self.lock:
            doc = self.document()
            if doc == self.last:
                return
            self.last = doc
            write(self.out, {**doc, "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
            dot = (doc["state"], doc["unseen"])
            told, self.shown = self.shown, dot
        if dot != told:
            self.refresh()

    def stopped(self):
        """The watcher's end (its unit stopped, Chat turned off): run() returns within a read and the file says so,
        keeping what was unseen. Only the event here: as SIGTERM's handler it may come in the middle of a write of the
        main thread's (the lock is reentrant there), and a second write into the same .tmp would break the file."""
        self.stop.set()


class Net(threading.Thread):
    """One network: a Session bound to it, its conversations read once, then followed."""

    def __init__(self, w, nid, conn):
        super().__init__(daemon=True, name="watch-" + nid)
        self.w, self.nid, self.conn = w, nid, conn
        self.stop = threading.Event()
        self.s = None

    @property
    def key(self):
        return self.w.netinfo.get(self.nid, {}).get("name") or self.nid

    def run(self):
        delay = 2
        while not self.stop.is_set() and not self.w.stop.is_set():
            try:
                nick = self.w.netinfo.get(self.nid, {}).get("nickname") or None
                self.s = ircclient.Session(*self.conn, self.nid, nick=nick)
                delay = 2
                self.fill()
                self.follow()
            except (OSError, ircclient.IRCError, ValueError) as e:
                print(f"watch: {self.key}: {e}", file=sys.stderr, flush=True)
            finally:
                if self.s:
                    self.s.sock.close()
            if self.stop.wait(delay):
                return
            delay = min(delay * 2, 60)

    def nicks(self):
        return (self.s.nick, self.w.netinfo.get(self.nid, {}).get("nickname", ""), self.w.nick())

    def ischan(self, t):
        return t[:1] in self.s.isupport.get("CHANTYPES", "#&")

    def entry(self, m, nicks):
        """A PRIVMSG as (where, time, sender, text, msgid): where is the channel, or the other person. None for CTCP."""
        if m.command != "PRIVMSG" or len(m.params) < 2 or not m.nick:
            return None
        text = plain(m.params[-1])
        if text.startswith("\x01"):
            body = text.strip("\x01")
            if not body.startswith("ACTION "):
                return None
            text = body[7:]
        target = m.params[0]
        own = m.nick.lower() in {n.lower() for n in nicks if n}
        where = target if self.ischan(target) or own else m.nick
        return where, m.tags.get("time", ""), m.nick, text, m.tags.get("msgid", "")

    def read(self, c, marker):
        """The lines after the read marker (without one: the latest page; a channel without one has nothing new, as
        in the window): from the latest back to the marker, as history.opening pages, so a busy channel's newest
        lines (a mention among them) are the ones read when there are more than history.CAP. A name soju has that
        IRC's commands can't carry is left as it is."""
        try:
            ircclient.check_target(c.target)
        except ValueError:
            return
        size, nicks = history.page_size(self.s), self.nicks()
        pages, before, n = [], "", 0
        while n < history.CAP:
            when = f"BEFORE {c.target} timestamp={history.later(before) or before}" if before else f"LATEST {c.target} *"
            got = self.s._batch(f"CHATHISTORY {when} {size}", "chathistory")
            pages.insert(0, got)
            n += len(got)
            edge = next((m.tags["time"] for m in got if m.tags.get("time")), "")
            if not marker or len(got) < size or not edge or edge <= marker or (before and edge >= before):
                break
            before = edge
        for got in pages:       # oldest first: one's own line sees only what came before it
            for m in got:
                e = self.entry(m, nicks)
                if e:
                    c.add(e[1], e[2], e[3], nicks, e[4])
                    if not c.channel and e[2].lower() == c.target.lower():
                        c.target = e[2]

    def marker(self, target):
        """soju's read marker of a person's conversation. The lines that came while it was asked are kept for take()
        (Session.read_marker drops them: a mention, a marker moved elsewhere, lost)."""
        ircclient.check_target(target)
        self.s.send(f"MARKREAD {target}")
        got = self.s.until(lambda m: m.command == "MARKREAD" and m.params[0].lower() == target.lower(),
                           fail=("MARKREAD",))
        self.s.events.extend(got[:-1])
        v = got[-1].params[1] if len(got[-1].params) > 1 else "*"
        return "" if v == "*" else v.removeprefix("timestamp=")

    def fill(self):
        convs = {}
        for ch, marker in list(self.s.joined.items()):
            c = convs[ch.lower()] = unseen.Conversation(ch, True)
            c.mark(marker)
            if marker:
                self.read(c, marker)
        for t in self.s.people():
            if t["target"].lower() in SERVICES:
                continue
            try:
                marker = self.marker(t["target"])
            except ValueError:
                continue        # a name IRC's commands can't carry
            c = convs[t["target"].lower()] = unseen.Conversation(t["target"], False)
            c.mark(marker)
            self.read(c, marker)
            c.latest = max(c.latest, t["latest"])
        self.w.put(self, convs)
        self.take()             # what came while it was read (the same lines from history go by their msgid)
        self.w.publish()

    def follow(self):
        while not self.stop.is_set():
            try:
                self.s.events.append(self.s.recv(READ))
            except ircclient.IRCError as e:
                if str(e) != "no reply":
                    raise
            if self.take():
                self.w.publish()

    def take(self):
        got, self.s.events = self.s.events, []
        if not got:
            return False
        changed, nicks = False, self.nicks()
        for m in got:
            if m.command == "PRIVMSG" and "batch" not in m.tags:
                e = self.entry(m, nicks)
                if e:
                    changed |= self.w.line(self, e[0], self.ischan(e[0]), *e[1:], nicks)
            elif m.command == "MARKREAD" and len(m.params) > 1:
                stamp = "" if m.params[1] == "*" else m.params[1].removeprefix("timestamp=")
                changed |= self.w.mark(self, m.params[0], stamp)
            elif m.command in ("JOIN", "PART") and m.params and m.nick == self.s.nick:
                self.w.joined(self, m.params[0], m.command == "JOIN")
                changed = True
            elif m.command == "KICK" and len(m.params) > 1 and m.params[1] == self.s.nick:
                self.w.joined(self, m.params[0], False)
                changed = True
        return changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--home", default=os.environ.get("CHAT_HOME") or HOME)
    ap.add_argument("--networks", default=os.environ.get("CHAT_NETWORKS") or NETWORKS)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--addr", default=os.environ.get("CHAT_ADDR"), help="another soju (tests): unix:PATH")
    ap.add_argument("--user", default=os.environ.get("CHAT_USER"))
    a = ap.parse_args(argv)
    with open(a.networks) as f:
        known = json.load(f)["networks"]
    w = Watcher(a.home, known, a.out, a.addr, a.user, os.environ.get("CHAT_PASSWORD", "") if a.addr else None)
    signal.signal(signal.SIGTERM, lambda *_: w.stopped())
    signal.signal(signal.SIGINT, lambda *_: w.stopped())
    w.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
