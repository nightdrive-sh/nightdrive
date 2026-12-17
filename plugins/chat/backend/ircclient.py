#!/usr/bin/env python3
"""A small client for Chat's one connection: a soju bouncer (#5148).

Chat speaks to soju only, on this computer or the Hub, and soju keeps the networks, the history and the read markers.
Two kinds of connection to it, both plain IRC with IRCv3 extensions:

- Bouncer(): not bound to a network. It lists, adds and removes networks (soju.im/bouncer-networks).
- Session(): bound to one network (BOUNCER BIND before CAP END). Everything that happens on a network goes through
  one of these: its channels, the history (draft/chathistory), the conversations with one person (CHATHISTORY
  TARGETS), sending, read markers (draft/read-marker), the server's channel list (LIST) and search (soju.im/search).
  soju has no mode that carries several networks over one connection, so the app keeps one Session per network.

Synchronous on purpose: each call sends its command and reads until the reply ends (a batch's end, a numeric, a PONG),
within one deadline, keeping whatever else arrives in `events` for messages(). One thread per connection: a backend
gives each Session its own and calls nothing on it from another.

CLI (JSON out), for trying it by hand:
    CHAT_PASSWORD=P ircclient.py --addr unix:/path/irc.sock --user U networks   (tls:host:port for a remote soju)
    ircclient.py … --network NAME channels | history TARGET [N] | send TARGET TEXT | search TEXT | list [MASK] | targets
    ircclient.py directory HOST PORT [plain]     (a network's LIST, no soju)
"""

import argparse
import base64
import json
import os
import random
import socket
import ssl
import string
import sys
import time

TIMEOUT = 10.0          # seconds a reply may take before a call gives up
LIST_TIMEOUT = 120.0    # a big network's LIST takes long: Libera's ~20 s here, see the README
CAPS = (
    "batch", "server-time", "message-tags", "echo-message", "labeled-response", "sasl",
    "draft/chathistory", "draft/event-playback", "draft/read-marker", "soju.im/search",
    "soju.im/bouncer-networks", "soju.im/bouncer-networks-notify", "soju.im/no-implicit-names", "away-notify",
    "setname", "extended-join",     # others' realnames as they change and as they join (#5220)
)
ERR_NOSUCHNICK = "401"
ERR_NOSUCHCHANNEL = "403"
SEND_ERRORS = {"401", "403", "404", "412", "417", "481"}    # no such nick/channel, can't send there, no text, too long
MAX_TEXT = 400      # bytes of text in one PRIVMSG: 512 less the prefix soju and the network put before it
_NOT_ERRORS = {"BOUNCER", "MARKREAD"}    # commands named in `fail` only for their FAIL lines


class IRCError(Exception):
    """A reply that says no: FAIL, an error numeric, or no reply at all."""


# ---- message format ---------------------------------------------------------------------------------------------------

_TAG_UNESCAPE = {":": ";", "s": " ", "\\": "\\", "r": "\r", "n": "\n"}


def _unescape(v):
    out, i = [], 0
    while i < len(v):
        if v[i] == "\\" and i + 1 < len(v):
            out.append(_TAG_UNESCAPE.get(v[i + 1], v[i + 1]))
            i += 2
        else:
            if v[i] != "\\":
                out.append(v[i])
            i += 1
    return "".join(out)


def escape_tag(v):
    return (str(v).replace("\\", "\\\\").replace(";", "\\:").replace(" ", "\\s")
            .replace("\r", "\\r").replace("\n", "\\n"))


def parse_tags(s):
    """'a=1;b' -> {'a': '1', 'b': ''}: message tags, and bouncer-networks attributes in the same format."""
    tags = {}
    for part in s.split(";") if s else []:
        k, _, v = part.partition("=")
        tags[k] = _unescape(v)
    return tags


def format_tags(d):
    return ";".join(f"{k}={escape_tag(v)}" for k, v in d.items())


class Message:
    __slots__ = ("tags", "prefix", "command", "params")

    def __init__(self, tags, prefix, command, params):
        self.tags, self.prefix, self.command, self.params = tags, prefix, command, params

    @property
    def nick(self):
        return self.prefix.split("!", 1)[0] if self.prefix else ""

    @property
    def user(self):
        """The ident (nick!user@host), "" without one."""
        return self.prefix.split("!", 1)[1].split("@", 1)[0] if self.prefix and "!" in self.prefix else ""

    def __repr__(self):
        return f"Message({self.prefix!r}, {self.command!r}, {self.params!r})"


def parse(line):
    tags, prefix = {}, ""
    if line.startswith("@"):
        t, _, line = line.partition(" ")
        tags = parse_tags(t[1:])
    if line.startswith(":"):
        prefix, _, line = line.partition(" ")
        prefix = prefix[1:]
    head, sep, trailing = line.partition(" :")
    # Only a space separates parameters: str.split() would also split on the control characters that format text
    # (\x1f underline is whitespace to Python), and an IRCnet channel named with them broke LIST's numbers (#5198).
    params = [p for p in head.split(" ") if p]
    command = params.pop(0).upper() if params else ""
    if sep:
        params.append(trailing)
    return Message(tags, prefix, command, params)


def check_target(t):
    """A channel or a nickname as one IRC parameter: a space or comma would send to others, and JOIN 0 parts every
    channel (soju would forget them all)."""
    if not t or t == "0" or t[0] == ":" or any(c in t for c in " ,\r\n\0"):
        raise ValueError(f"not a channel or nickname: {t!r}")
    return t


def as_dict(m):
    """A PRIVMSG/NOTICE as the app wants it: who, where, what, when, its id."""
    return {"from": m.nick, "target": m.params[0] if m.params else "", "text": m.params[-1] if len(m.params) > 1 else "",
            "time": m.tags.get("time", ""), "id": m.tags.get("msgid", ""), "notice": m.command == "NOTICE"}


# ---- connection -------------------------------------------------------------------------------------------------------

class _Conn:
    def __init__(self, addr, user, password, nick=None, bind=None):
        self.sock = _open(addr)
        self.sock.settimeout(TIMEOUT)
        self.buf = b""
        self.events = []        # what arrived while a call waited for its own reply
        self.caps = set()
        self.isupport = {}
        self.nick = nick or user
        self._register(user, password, bind)

    # -- lines
    def send(self, line):
        if "\r" in line or "\n" in line:
            raise ValueError("a line break in an IRC line")
        self.sock.sendall(line.encode() + b"\r\n")

    def recv(self, timeout=TIMEOUT):
        deadline = time.monotonic() + timeout
        while b"\r\n" not in self.buf and b"\n" not in self.buf:
            left = deadline - time.monotonic()
            if left <= 0:
                raise IRCError("no reply")
            self.sock.settimeout(left)
            try:
                data = self.sock.recv(65536)
            except socket.timeout:
                raise IRCError("no reply") from None
            if not data:
                raise IRCError("connection closed")
            self.buf += data
        line, _, self.buf = self.buf.partition(b"\n")
        m = parse(line.rstrip(b"\r").decode("utf-8", "replace"))
        if m.command == "PING":
            self.send("PONG :" + (m.params[-1] if m.params else ""))
        self._track(m)
        return m

    def _track(self, m):
        """Keeps up with what a line changes, whoever's call read it: one's own nick (the network may rename it)."""
        if m.command == "NICK" and m.nick == self.nick and m.params:
            self.nick = m.params[0]

    def until(self, done, timeout=TIMEOUT, fail=()):
        """Read until done(m) is true; returns the messages read on the way (the last one too).
        Lines that aren't ours go to events; a numeric (or ERROR) in fail raises, and so does a FAIL whose command is
        in fail (FAIL BOUNCER … for fail=("BOUNCER",)): BOUNCER itself isn't an error, so a line answered by one
        lists it only as FAIL's."""
        got = []
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:       # one deadline for the whole reply: a busy channel's lines don't extend it
                self.events.extend(got)
                raise IRCError("no reply")
            m = self.recv(left)
            got.append(m)
            if done(m):
                return got
            if (m.command in fail and m.command not in _NOT_ERRORS) or (m.command == "FAIL" and m.params[:1] and m.params[0] in fail):
                raise IRCError(" ".join(m.params))

    def sync(self):
        """A round trip: everything the server sent before it is read once this returns."""
        token = f"sync{time.monotonic_ns()}"
        self.send("PING " + token)
        got = self.until(lambda m: m.command == "PONG" and m.params[-1] == token)
        return got[:-1]

    def close(self):
        try:
            self.send("QUIT")
        except OSError:
            pass
        self.sock.close()

    # -- registration
    def _register(self, user, password, bind):
        self.send("CAP LS 302")
        offered = {}
        while True:
            m = self.recv()
            if m.command == "CAP" and m.params[1] == "LS":
                for c in m.params[-1].split():
                    k, _, v = c.partition("=")
                    offered[k] = v
                if m.params[2] != "*":
                    break
        want = [c for c in CAPS if c in offered]
        self.send("CAP REQ :" + " ".join(want))
        m = self.until(lambda m: m.command == "CAP" and m.params[1] in ("ACK", "NAK"))[-1]
        if m.params[1] == "ACK":
            self.caps = set(m.params[-1].split())
        self.send("AUTHENTICATE PLAIN")
        self.until(lambda m: m.command == "AUTHENTICATE")
        self.send("AUTHENTICATE " + base64.b64encode(f"{user}\0{user}\0{password}".encode()).decode())
        m = self.until(lambda m: m.command in ("903", "904", "905", "906"))[-1]
        if m.command != "903":
            raise IRCError("login failed: " + m.params[-1])
        if bind is not None:
            self.send(f"BOUNCER BIND {bind}")
        self.send(f"NICK {self.nick}")
        self.send(f"USER {user} 0 * :{user}")
        self.send("CAP END")
        for m in self.until(lambda m: m.command in ("376", "422"), fail=("ERROR", "BOUNCER")):
            if m.command == "001":
                self.nick = m.params[0]
            elif m.command == "005":
                for tok in m.params[1:-1]:
                    k, _, v = tok.partition("=")
                    self.isupport[k] = v
        self.events.extend(self.sync())   # soju's JOIN, MARKREAD and BOUNCER NETWORK burst comes after the MOTD


def _open(addr):
    """unix:PATH (soju on this computer), tls:HOST:PORT (on the Hub: the password and the chat cross the network),
    or HOST:PORT in plain text, only for loopback."""
    if addr.startswith("unix:"):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(addr[5:])
        return s
    tls = addr.startswith("tls:")
    host, _, port = addr.removeprefix("tls:").rpartition(":")
    s = socket.create_connection((host, int(port)), timeout=TIMEOUT)
    return ssl.create_default_context().wrap_socket(s, server_hostname=host) if tls else s


# ---- the bouncer: networks --------------------------------------------------------------------------------------------

class Bouncer(_Conn):
    def __init__(self, addr, user, password):
        super().__init__(addr, user, password)

    def networks(self):
        """[{id, name, host, state, nickname, …}] from BOUNCER LISTNETWORKS."""
        self.send("BOUNCER LISTNETWORKS")
        out = []
        for m in self.until(lambda m: m.command == "BATCH" and m.params[0].startswith("-")):
            # a notify (bouncer-networks-notify: a state change) may come between, outside the batch
            if m.command == "BOUNCER" and m.params[0] == "NETWORK" and "batch" in m.tags:
                out.append({"id": m.params[1], **parse_tags(m.params[2])})
        return out

    def add_network(self, **attrs):
        """attrs as soju takes them: name, host, port, tls (0/1), nickname, pass… Returns the new network's id."""
        self.send("BOUNCER ADDNETWORK " + format_tags(attrs))
        m = self.until(lambda m: m.command == "BOUNCER" and m.params[0] == "ADDNETWORK", fail=("BOUNCER",))[-1]
        return m.params[1]

    def del_network(self, netid):
        self.send(f"BOUNCER DELNETWORK {netid}")
        self.until(lambda m: m.command == "BOUNCER" and m.params[0] == "DELNETWORK", fail=("BOUNCER",))


# ---- a session on one network -----------------------------------------------------------------------------------------

class Session(_Conn):
    def __init__(self, addr, user, password, netid, nick=None):
        self.joined = {}        # channel -> its read marker ('' when none), kept by _track from the connect on
        super().__init__(addr, user, password, nick=nick, bind=netid)
        self.netid = netid
        self._labels = 0

    def _track(self, m):
        """The channels one is on and their read markers follow every line read, also what another client of the
        same soju does (a join, a part, a marker moved on the phone) and a kick."""
        super()._track(m)
        own = m.nick == self.nick
        if m.command == "JOIN" and own and m.params:
            self.joined.setdefault(m.params[0], "")
        elif m.command == "PART" and own and m.params:
            self._forget(m.params[0])
        elif m.command == "KICK" and len(m.params) > 1 and m.params[1] == self.nick:
            self._forget(m.params[0])
        elif m.command == "MARKREAD" and len(m.params) > 1:
            key = next((c for c in self.joined if c.lower() == m.params[0].lower()), None)
            if key:
                self.joined[key] = "" if m.params[1] == "*" else m.params[1].removeprefix("timestamp=")

    def _forget(self, channel):
        for c in [c for c in self.joined if c.lower() == channel.lower()]:
            del self.joined[c]

    def _label(self):
        self._labels += 1
        return f"c{self._labels}"

    def channels(self):
        return sorted(self.joined)

    def join(self, channel):
        check_target(channel)
        self.send(f"JOIN {channel}")
        if channel.lower() in (c.lower() for c in self.joined):
            # On it upstream already, and nothing answers a second JOIN. Sent all the same: soju puts a channel in its
            # own list, the one it joins again by itself and keeps with every client closed, only from a client's JOIN,
            # not from one the network made: Ergo's multiclient puts a second login of an account on the first one's
            # channels, as a move to the Hub does while this computer's soju is still on them (#5194)
            self.events.extend(self.sync())
            return
        got = self.until(lambda m: m.command == "JOIN" and m.nick == self.nick and m.params[0].lower() == channel.lower(),
                         fail=("403", "405", "471", "473", "474", "475", "477", "FAIL"))
        self.events.extend(got[:-1] + self.sync())     # the read marker that follows a JOIN

    def part(self, channel):
        check_target(channel)
        self.send(f"PART {channel}")
        self.until(lambda m: m.command == "PART" and m.nick == self.nick and m.params[0].lower() == channel.lower(),
                   fail=("403", "442"))

    def send_message(self, target, text):
        """Sends one message; returns it as the server echoed it (its id and time), or raises IRCError("401 …") when
        there is nobody of that name: IRC keeps no message for someone who isn't there. A label (labeled-response)
        tells this send's echo from a message one's other device sent meanwhile. Text over MAX_TEXT bytes is the
        caller's to split: a network would cut it."""
        check_target(target)
        if not text or "\n" in text or "\r" in text:
            raise ValueError("one line of text")
        if len(text.encode()) > MAX_TEXT:
            raise ValueError(f"over {MAX_TEXT} bytes: split it")
        label = self._label()
        labeled = "labeled-response" in self.caps
        self.send((f"@label={label} " if labeled else "") + f"PRIVMSG {target} :{text}")

        def reply(m):
            if labeled:
                return m.tags.get("label") == label
            return (m.command == "PRIVMSG" and m.nick == self.nick and m.params[0] == target
                    and m.params[-1] == text) or m.command in SEND_ERRORS
        got = self.until(reply)
        last = got[-1]
        self.events.extend(got[:-1])
        if last.command != "PRIVMSG":
            raise IRCError(f"{last.command} {last.params[1] if len(last.params) > 1 else ''}: {last.params[-1]}")
        return as_dict(last)

    def _batch(self, line, kind, timeout=TIMEOUT):
        """Sends a command answered by one batch of that kind (chathistory, draft/chathistory-targets,
        soju.im/search); returns the lines inside it. Another batch (a netsplit) isn't taken for it."""
        self.send(line)
        ref, out = None, []
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise IRCError("no reply")
            m = self.recv(left)
            if m.command == "FAIL" and m.params[:1] == [line.split()[0]]:
                raise IRCError(" ".join(m.params))
            if ref is None and (m.command in ("421", "461") or m.command in SEND_ERRORS):
                raise IRCError(f"{m.command}: {m.params[-1]}")
            if m.command == "BATCH" and ref is None and len(m.params) > 1 and m.params[0].startswith("+") \
                    and m.params[1] == kind:
                ref = m.params[0][1:]
            elif m.command == "BATCH" and ref and m.params[0] == "-" + ref:
                return out
            elif ref and m.tags.get("batch") == ref:
                out.append(m)
            else:
                self.events.append(m)

    def history(self, target, limit=50, before=None):
        """The latest messages in a channel or with one person, oldest first."""
        when = f"timestamp={before}" if before else "*"
        verb = "BEFORE" if before else "LATEST"
        check_target(target)
        return [as_dict(m) for m in self._batch(f"CHATHISTORY {verb} {target} {when} {limit}", "chathistory")
                if m.command in ("PRIVMSG", "NOTICE")]

    def targets(self, since="1970-01-01T00:00:00.000Z", limit=100):
        """Channels and people with messages since then, newest first: the sidebar's conversations come from here."""
        now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() + 60))
        out = []
        for m in self._batch(f"CHATHISTORY TARGETS timestamp={now} timestamp={since} {limit}",
                             "draft/chathistory-targets"):
            if m.command == "CHATHISTORY" and m.params[0] == "TARGETS":
                out.append({"target": m.params[1], "latest": m.params[2]})
        return out

    def people(self, since="1970-01-01T00:00:00.000Z"):
        prefixes = self.isupport.get("CHANTYPES", "#&")
        return [t for t in self.targets(since) if t["target"][:1] not in prefixes]

    def search(self, text, target=None, limit=50):
        """Messages with the text, oldest first. soju (0.11) wants `in`: without a target, each channel and
        conversation with history is searched in turn (the 100 with the newest messages)."""
        if target:
            check_target(target)
            return [as_dict(m) for m in self._batch("SEARCH " + format_tags({"in": target, "text": text, "limit": limit}),
                                                    "soju.im/search")]
        out = []
        for t in self.targets():
            out += self.search(text, t["target"], limit)
        out.sort(key=lambda d: d["time"])
        return out[-limit:]

    def mark_read(self, target, timestamp):
        check_target(target)
        self.send(f"MARKREAD {target} timestamp={timestamp}")
        m = self.until(lambda m: m.command == "MARKREAD" and m.params[0] == target, fail=("MARKREAD",))[-1]
        return m.params[1].removeprefix("timestamp=")

    def read_marker(self, target):
        check_target(target)
        self.send(f"MARKREAD {target}")
        m = self.until(lambda m: m.command == "MARKREAD" and m.params[0] == target, fail=("MARKREAD",))[-1]
        v = m.params[1]
        return "" if v == "*" else v.removeprefix("timestamp=")

    def list_channels(self, mask="", timeout=LIST_TIMEOUT):
        """The network's own channel list (322 … 323): [{name, users, topic}], biggest first. Slow on a big network."""
        self.send(f"LIST {mask}".rstrip())
        out = []
        for m in self.until(lambda m: m.command == "323", timeout=timeout, fail=("416",)):
            if m.command == "322" and len(m.params) >= 3 and m.params[2].isdigit():
                out.append({"name": m.params[1], "users": int(m.params[2]), "topic": m.params[-1]})
        out.sort(key=lambda c: -c["users"])
        return out

    def messages(self, timeout=0.0):
        """New PRIVMSG/NOTICEs that arrived (and the ones kept in events), as dicts; the other lines have done their
        part in _track and are dropped. Waits up to timeout for one; a closed connection raises (reconnect)."""
        if timeout:
            try:
                self.events.append(self.recv(timeout))
                self.events.extend(self.sync())
            except IRCError as e:
                if str(e) != "no reply":
                    raise
        got, self.events = self.events, []
        return [as_dict(m) for m in got if m.command in ("PRIVMSG", "NOTICE") and m.params[0] != "*"]


# ---- a network's channel list, without the bouncer ---------------------------------------------------------------------

def list_direct(host, port, tls=True, timeout=LIST_TIMEOUT):
    """A network's channels straight from one of its servers, for the search's directory: a short connection
    under a random nickname (LIST needs no account), then QUIT. Not through soju, which would have to keep the
    network joined. Returns [{name, users, topic}], biggest first, and the notices the server said on the way
    (IRCnet says LIST is deprecated there, but on 15.12.2026 it still gave all 5,113 channels)."""
    nick = "".join(random.choice(string.ascii_lowercase) for _ in range(7)) + str(random.randint(10, 99))
    sock = socket.create_connection((host, port), timeout=30)
    if tls:
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
    sock.settimeout(timeout)
    f = sock.makefile("rb")
    out, notes, listing = [], [], False

    def send(line):
        sock.sendall(line.encode() + b"\r\n")
    send(f"NICK {nick}")
    send(f"USER {nick} 0 * :{nick}")
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                raw = f.readline()
            except (socket.timeout, TimeoutError):
                raise IRCError("no reply") from None
            if not raw:
                raise IRCError("connection closed")
            m = parse(raw.rstrip(b"\r\n").decode("utf-8", "replace"))
            if m.command == "PING":
                send("PONG :" + (m.params[-1] if m.params else ""))
            elif m.command == "433":
                nick += "_"
                send(f"NICK {nick}")
            elif m.command in ("376", "422") and not listing:
                listing = True
                send("LIST")
            elif m.command == "322" and len(m.params) >= 3 and m.params[2].isdigit():    # a bad line costs one channel
                out.append({"name": m.params[1], "users": int(m.params[2]), "topic": m.params[-1]})
            elif m.command == "323":
                break
            elif m.command == "ERROR":
                raise IRCError(m.params[-1] if m.params else "ERROR")
            elif m.command in ("416", "263"):      # too many results / server busy: try again later
                raise IRCError(f"{m.command}: {m.params[-1]}")
            elif listing and m.command == "NOTICE":
                notes.append(m.params[-1])
        else:
            raise IRCError("no reply")
    finally:
        try:
            send("QUIT")
        except OSError:
            pass
        sock.close()
    out.sort(key=lambda c: -c["users"])
    return out, notes


# ---- CLI --------------------------------------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--addr", default="-", help="unix:/path/to/soju.sock or host:port")
    ap.add_argument("--user", default="")
    ap.add_argument("--password", default=os.environ.get("CHAT_PASSWORD", ""),
                    help="better in $CHAT_PASSWORD: an argument shows in the process list")
    ap.add_argument("--network", help="a network's name or id (for everything but networks)")
    ap.add_argument("cmd", choices=["networks", "channels", "history", "send", "search", "list", "targets", "directory"])
    ap.add_argument("args", nargs="*")
    a = ap.parse_args(argv)
    if a.cmd == "directory":        # directory HOST PORT [plain]: no bouncer involved
        try:
            chans, notes = list_direct(a.args[0], int(a.args[1]), tls=a.args[2:] != ["plain"])
        except (IRCError, OSError) as e:
            print(str(e), file=sys.stderr)
            return 1
        print(json.dumps({"channels": chans, "notes": notes}, indent=1, ensure_ascii=False))
        return 0
    if a.cmd == "networks":
        b = Bouncer(a.addr, a.user, a.password)
        print(json.dumps(b.networks(), indent=1))
        return 0
    b = Bouncer(a.addr, a.user, a.password)
    nets = b.networks()
    b.close()
    net = next((n for n in nets if a.network in (n["id"], n.get("name"))), None)
    if not net:
        print("no such network: " + str(a.network), file=sys.stderr)
        return 2
    s = Session(a.addr, a.user, a.password, net["id"])
    try:
        if a.cmd == "channels":
            out = s.channels()
        elif a.cmd == "history":
            out = s.history(a.args[0], int(a.args[1]) if len(a.args) > 1 else 50)
        elif a.cmd == "send":
            out = s.send_message(a.args[0], " ".join(a.args[1:]))
        elif a.cmd == "search":
            out = s.search(" ".join(a.args))
        elif a.cmd == "list":
            out = s.list_channels(a.args[0] if a.args else "")
        else:
            out = s.targets()
    except IRCError as e:
        print(str(e), file=sys.stderr)
        return 1
    finally:
        s.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
