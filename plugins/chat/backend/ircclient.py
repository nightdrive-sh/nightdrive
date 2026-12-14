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
keeping whatever else arrives in `events` for the caller. A long-running backend reads `events` from a thread.

CLI (JSON out), for trying it by hand:
    ircclient.py --addr unix:/path/irc.sock --user U --password P networks
    ircclient.py … --network NAME channels | history TARGET [N] | send TARGET TEXT | search TEXT | list [MASK] | targets
    ircclient.py directory HOST PORT [plain]     (a network's LIST, no soju)
"""

import argparse
import base64
import json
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
)
ERR_NOSUCHNICK = "401"
ERR_NOSUCHCHANNEL = "403"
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
    params = head.split()
    command = params.pop(0).upper() if params else ""
    if sep:
        params.append(trailing)
    return Message(tags, prefix, command, params)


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
        return m

    def until(self, done, timeout=TIMEOUT, fail=()):
        """Read until done(m) is true; returns the messages read on the way (the last one too).
        Lines that aren't ours go to events; a numeric (or ERROR) in fail raises, and so does a FAIL whose command is
        in fail (FAIL BOUNCER … for fail=("BOUNCER",)): BOUNCER itself isn't an error, so a line answered by one
        lists it only as FAIL's."""
        got = []
        deadline = time.monotonic() + timeout
        while True:
            m = self.recv(max(0.1, deadline - time.monotonic()))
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
    if addr.startswith("unix:"):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect(addr[5:])
        return s
    host, _, port = addr.rpartition(":")
    return socket.create_connection((host, int(port)), timeout=TIMEOUT)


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
        super().__init__(addr, user, password, nick=nick, bind=netid)
        self.netid = netid
        self.joined = {}        # channel -> its read marker ('' when none)
        self._take_burst(self.events)

    def _take_burst(self, msgs):
        for m in msgs:
            if m.command == "JOIN" and m.nick == self.nick:
                self.joined.setdefault(m.params[0], "")
            elif m.command == "MARKREAD" and len(m.params) > 1 and m.params[0] in self.joined:
                self.joined[m.params[0]] = m.params[1].removeprefix("timestamp=").replace("*", "")

    def channels(self):
        return sorted(self.joined)

    def join(self, channel):
        if channel.lower() in (c.lower() for c in self.joined):
            return      # the server says nothing to a JOIN of a channel one is on
        self.send(f"JOIN {channel}")
        got = self.until(lambda m: m.command == "JOIN" and m.nick == self.nick and m.params[0].lower() == channel.lower(),
                         fail=("403", "471", "473", "474", "475", "477", "FAIL"))
        self._take_burst(got + self.sync())

    def part(self, channel):
        self.send(f"PART {channel}")
        self.until(lambda m: m.command == "PART" and m.nick == self.nick, fail=("403", "442"))
        self.joined.pop(channel, None)

    def send_message(self, target, text):
        """Sends one message; returns it as the server echoed it (its id and time), or raises IRCError(401) when
        there is nobody of that name: IRC keeps no message for someone who isn't there."""
        self.send(f"PRIVMSG {target} :{text}")

        def mine(m):
            return m.command == "PRIVMSG" and m.nick == self.nick and m.params[0] == target
        got = self.until(lambda m: mine(m) or m.command in (ERR_NOSUCHNICK, ERR_NOSUCHCHANNEL, "404"))
        last = got[-1]
        self.events.extend(got[:-1])
        if last.command != "PRIVMSG":
            raise IRCError(f"{last.command} {last.params[1] if len(last.params) > 1 else ''}: {last.params[-1]}")
        return as_dict(last)

    def _batch(self, line, timeout=TIMEOUT):
        """Sends a command answered by one batch; returns the PRIVMSG/NOTICE lines inside it."""
        self.send(line)
        ref, out = None, []
        while True:
            m = self.recv(timeout)
            if m.command == "FAIL":
                raise IRCError(" ".join(m.params))
            if m.command == "BATCH" and m.params[0].startswith("+") and ref is None:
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
        return [as_dict(m) for m in self._batch(f"CHATHISTORY {verb} {target} {when} {limit}")
                if m.command in ("PRIVMSG", "NOTICE")]

    def targets(self, since="1970-01-01T00:00:00.000Z", limit=100):
        """Channels and people with messages since then, newest first: the sidebar's conversations come from here."""
        now = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() + 60))
        out = []
        for m in self._batch(f"CHATHISTORY TARGETS timestamp={now} timestamp={since} {limit}"):
            if m.command == "CHATHISTORY" and m.params[0] == "TARGETS":
                out.append({"target": m.params[1], "latest": m.params[2]})
        return out

    def people(self, since="1970-01-01T00:00:00.000Z"):
        prefixes = self.isupport.get("CHANTYPES", "#&")
        return [t for t in self.targets(since) if t["target"][:1] not in prefixes]

    def search(self, text, target=None, limit=50):
        """Messages with the text, oldest first. soju (0.11) wants `in`: without a target, each channel and
        conversation with history is searched in turn."""
        if target:
            return [as_dict(m) for m in self._batch("SEARCH " + format_tags({"in": target, "text": text, "limit": limit}))]
        out = []
        for t in self.targets():
            out += self.search(text, t["target"], limit)
        out.sort(key=lambda d: d["time"])
        return out[-limit:]

    def mark_read(self, target, timestamp):
        self.send(f"MARKREAD {target} timestamp={timestamp}")
        m = self.until(lambda m: m.command == "MARKREAD" and m.params[0] == target, fail=("MARKREAD",))[-1]
        return m.params[1].removeprefix("timestamp=")

    def read_marker(self, target):
        self.send(f"MARKREAD {target}")
        m = self.until(lambda m: m.command == "MARKREAD" and m.params[0] == target, fail=("MARKREAD",))[-1]
        v = m.params[1]
        return "" if v == "*" else v.removeprefix("timestamp=")

    def list_channels(self, mask="", timeout=LIST_TIMEOUT):
        """The network's own channel list (322 … 323): [{name, users, topic}], biggest first. Slow on a big network."""
        self.send(f"LIST {mask}".rstrip())
        out = []
        for m in self.until(lambda m: m.command == "323", timeout=timeout, fail=("416",)):
            if m.command == "322" and len(m.params) >= 3:
                out.append({"name": m.params[1], "users": int(m.params[2] or 0), "topic": m.params[-1]})
        out.sort(key=lambda c: -c["users"])
        return out

    def messages(self, timeout=0.0):
        """New PRIVMSG/NOTICEs that arrived (and the ones kept in events), as dicts."""
        if timeout:
            try:
                self.events.append(self.recv(timeout))
                self.events.extend(self.sync())
            except IRCError:
                pass
        out = [as_dict(m) for m in self.events if m.command in ("PRIVMSG", "NOTICE") and m.params[0] != "*"]
        self.events = [m for m in self.events if m.command not in ("PRIVMSG", "NOTICE")]
        return out


# ---- a network's channel list, without the bouncer ---------------------------------------------------------------------

def list_direct(host, port, tls=True, timeout=LIST_TIMEOUT):
    """A network's channels straight from one of its servers, for the search's directory: a short connection
    under a random nickname (LIST needs no account), then QUIT. Not through soju, which would have to keep the
    network joined. Returns [{name, users, topic}], biggest first, and the notices the server said on the way
    (IRCnet's: LIST is deprecated there and partial)."""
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
            raw = f.readline()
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
            elif m.command == "322" and len(m.params) >= 3:
                out.append({"name": m.params[1], "users": int(m.params[2] or 0), "topic": m.params[-1]})
            elif m.command == "323":
                break
            elif m.command == "ERROR":
                raise IRCError(m.params[-1] if m.params else "ERROR")
            elif (listing and m.command == "NOTICE") or m.command in ("416", "263"):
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
    ap.add_argument("--password", default="")
    ap.add_argument("--network", help="a network's name or id (for everything but networks)")
    ap.add_argument("cmd", choices=["networks", "channels", "history", "send", "search", "list", "targets", "directory"])
    ap.add_argument("args", nargs="*")
    a = ap.parse_args(argv)
    if a.cmd == "directory":        # directory HOST PORT [plain]: no bouncer involved
        chans, notes = list_direct(a.args[0], int(a.args[1]), tls=a.args[2:] != ["plain"])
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
