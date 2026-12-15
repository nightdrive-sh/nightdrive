"""One network of Chat's (#5149): a thread with a Session bound to it in soju, which tells the window what happens there.

Everything the window sees comes as an event (chatd.py's emit): a channel joined or left, its topic, who is in it, a
message, a read marker, whether a person is here. The lines are read in Session._track, so a line that arrives while
another call waits (a JOIN's reply, a send's echo) is told all the same; a chathistory batch's lines aren't (they are
history, sent whole). The window's commands come in a queue and run between reads, on this thread only: a Session
isn't shared.
"""

import os
import queue
import re
import threading
import time

import hubconf
import ircclient
import ops
import realname
from reserve import SERVICES, Names

READ_WAIT = 0.2          # seconds a read waits before the queue is looked at again
CONNECT_WAIT = float(os.environ.get("CHAT_CONNECT_WAIT") or 120)   # a first connection: EFnet took 46 s (#5148)
# Said in a channel the window joined and found no one in, oneself its operator (#5197): it was made by joining, and is
# one's own while one stays. Registering is left to the user, by hand (README: Your own channel), as the network's
# networks.json "register" says: the line to type, "none" (no services: IRCnet), or nothing known (DALnet's ChanServ
# wants a password and a description, a server of one's own may have none)
NEW_CHANNEL = "A new channel: you're its operator."


def new_channel(info, channel):
    how = info.get("register")
    if how == "none":
        return f"{NEW_CHANNEL} Nothing on {info.get('name', 'this network')} keeps it for you: it lasts while someone is in it."
    if how:
        return f"{NEW_CHANNEL} To keep it yours, register it: {how.format(channel=channel)}"
    return f"{NEW_CHANNEL} To keep it yours, register it with the network's ChanServ, if it has one."

HISTORY = 100            # lines of history per channel or person, on connecting
# Services that speak unasked (#5193): ChanServ's greeting on a join, SaslServ's login lines, MemoServ, Global's news.
# Their words become a conversation only once the user has written to one (/msg ChanServ REGISTER …); until then a
# line about a channel ("[#chan] Welcome …") is a quiet line in that channel, and the rest is dropped
QUIET = {"chanserv", "saslserv", "memoserv", "operserv", "hostserv", "botserv", "global", "alis", "infoserv",
         "groupserv", "helpserv", "statserv", "histserv"}
_ABOUT = re.compile(r"\[([#&][^\]\s]+)\]\s*(.*)", re.S)
_FORMAT = re.compile(r"\x03(\d{1,2}(,\d{1,2})?)?|[\x02\x0f\x11\x16\x1d\x1e\x1f]")   # mIRC colours and styles


def plain(text):
    return _FORMAT.sub("", text)


class Tracked(ircclient.Session):
    """A Session that tells chatd of every line that changes what the window shows."""

    def __init__(self, net, *a, **kw):
        self.net = net
        self.topics, self.names, self.away = {}, {}, set()
        self.typed = set()          # channels a typed command named (Network.raw): their 403 and 442 are said
        self.asked_join = set()     # channels the window joined: one found empty is new, and said so (#5197)
        self.opped = set()          # channels whose NAMES gave oneself an operator's mark
        self._names_in = {}         # channel -> nicks of a NAMES reply still coming
        self.ops, self._ops_in = {}, {}     # channel -> its operators' nicks (#5202), and a NAMES reply's still coming
        self.voices, self._voices_in = {}, {}   # the same for its voiced (+v), for a name's menu (#5205)
        self.modes = {}             # channel -> its flags ("nst"), for the channel's details (#5205)
        self.realnames = {}         # nick in lower case -> what is shown of their realname ("" hidden), #5220
        self.who_asked = set()      # channels and nicks a WHO went to on this connection: asked once
        self._who_in = {}           # a WHO reply still coming: nick -> shown realname
        super().__init__(*a, **kw)

    def ischannel(self, t):
        return t[:1] in self.isupport.get("CHANTYPES", "#&") if t else False

    def _track(self, m):
        super()._track(m)
        if "batch" in m.tags:       # history and search: sent whole by their callers
            return
        net, c, p = self.net, m.command, m.params
        own = m.nick == self.nick
        if c in ("PRIVMSG", "NOTICE") and len(p) > 1 and (m.nick.lower() in SERVICES or p[0].lower() in SERVICES):
            if m.nick.lower() == "nickserv":        # read by the reservation, never shown (#5158)
                net.names.heard(plain(p[-1]))
        elif c in ("PRIVMSG", "NOTICE") and len(p) > 1 and p[0] != "*" and m.nick:
            line = net.line(m, self)
            if line:
                net.emit("msg", **line)
                net.d.notice(net, line, self)
        elif c == "JOIN" and p:
            if len(p) > 2 and not own:      # extended-join: their account and realname
                self._realnames({m.nick: realname.shown(m.nick, m.user, p[2])})
            if own:
                self.names.setdefault(p[0], [])
                net.emit("joined", channel=p[0])
            else:
                self._member(p[0], m.nick, True)
        elif c == "PART" and p:
            if own:
                self.modes.pop(p[0], None)      # joined again, its flags are told anew (#5205)
                net.emit("parted", channel=p[0])
            else:
                self._member(p[0], m.nick, False)
        elif c == "KICK" and len(p) > 1:
            if p[1] == self.nick:
                self.modes.pop(p[0], None)
                net.emit("parted", channel=p[0], why=f"You were removed from {p[0]}" + (f": {p[2]}" if len(p) > 2 else ""))
            else:
                self._member(p[0], p[1], False)
        elif c == "QUIT" and not own:
            for ch in [ch for ch, ns in self.names.items() if m.nick in ns]:
                self._member(ch, m.nick, False)
        elif c == "NICK" and p and p[0] == self.nick:        # one's own, renamed (_Conn._track has followed it)
            net.renamed()
        elif c == "NICK" and p and not own:
            if m.nick.lower() in self.realnames:
                self.realnames[p[0].lower()] = self.realnames.pop(m.nick.lower())
            # Before the names: the window carries the person's last-spoke time to the new name (#5203)
            if any(m.nick in ns for ns in self.names.values()):
                net.emit("renamed", nick=m.nick, to=p[0])
            for ch, ns in self.names.items():
                if m.nick in ns:
                    ns[ns.index(m.nick)] = p[0]
                    for marked in (self.ops, self.voices):
                        if m.nick in marked.get(ch, ()):
                            marked[ch] = (marked[ch] - {m.nick}) | {p[0]}
                    self._emit_names(ch)
        elif c in ("332", "TOPIC") and len(p) > 1:
            ch = p[1] if c == "332" else p[0]
            self.topics[ch] = plain(p[-1])
            net.emit("topic", channel=ch, topic=self.topics[ch])
        elif c == "353" and len(p) > 3:
            for n in p[-1].split():
                nick, op = ops.split_name(n, self.isupport)
                self._names_in.setdefault(p[2], []).append(nick)
                if op:
                    self._ops_in.setdefault(p[2], set()).add(nick)
                if ops.split_name(n, self.isupport, ops.VOICE_MARKS)[1]:
                    self._voices_in.setdefault(p[2], set()).add(nick)
                # On Libera an empty channel registered by someone else can be joined too: ChanServ takes the op
                # away, so a channel is new only with one's own @ (or more) in its NAMES
                if nick.lower() == self.nick.lower() and op:
                    self.opped.add(p[2].lower())
        elif c == "366" and len(p) > 1:
            self.names[p[1]] = self._names_in.pop(p[1], [])
            self.ops[p[1]] = self._ops_in.pop(p[1], set())
            self.voices[p[1]] = self._voices_in.pop(p[1], set())
            self._emit_names(p[1])
            if p[1].lower() in self.asked_join:
                self.asked_join.discard(p[1].lower())
                opped = p[1].lower() in self.opped
                if opped and [n.lower() for n in self.names[p[1]]] == [self.nick.lower()]:
                    net.emit("msg", target=p[1], **{"from": ""}, text=new_channel(net.info, p[1]),
                             time="", id="", kind="note")
            self.opped.discard(p[1].lower())
        elif c == "SETNAME" and p:
            if own:
                net.realname = p[0]         # soju's on connecting, and the echo of one's own (#5220)
            self._realnames({m.nick: realname.shown(m.nick, m.user, p[0])})     # one's own row in Users too
        elif c == "352":
            got = realname.who_reply(p)
            if got:
                self._who_in[got[0]] = realname.shown(*got)
        elif c == "315" and self._who_in:
            self._realnames(self._who_in)
            self._who_in = {}
        elif c == "FAIL" and p[:1] == ["SETNAME"]:
            net.emit("failed", why=f"{net.info.get('name', net.key)} didn't take your description: {p[-1]}")
        elif c == "AWAY" and m.nick:
            (self.away.add if p and p[-1] else self.away.discard)(m.nick)
            net.emit("away", nick=m.nick, away=bool(p and p[-1]))
        elif c in ("730", "731") and p:         # MONITOR: on, off
            for who in p[-1].split(","):
                if who:
                    net.emit("here", nick=who.split("!")[0], here=c == "730")
        elif c == ircclient.ERR_NOSUCHNICK and len(p) > 1:      # a message to someone not on the network
            net.emit("here", nick=p[1], here=False)
            net.emit("failed", target=p[1], why=f"{p[1]} isn't here, the message wasn't delivered")
        elif c in ("404", "412", "417") and len(p) > 1:          # can't send there (moderated, not registered), too long
            net.emit("failed", target=p[1], why=f"Couldn't send to {p[1]}: {p[-1]}")
        elif c == "MODE" and len(p) > 1 and self.ischannel(p[0]):     # a channel's mode set, /op'd: said there
            given = ops.changes(self.isupport, p[1], p[2:])
            voiced = ops.changes(self.isupport, p[1], p[2:], ops.VOICE_MARKS)
            if (given or voiced) and p[0] in self.names:
                # A MODE between NAMES's lines and its end goes to the reply still coming too, or 366 would undo it
                pending = p[0] in self._names_in
                for done, coming, changed in ((self.ops, self._ops_in, given), (self.voices, self._voices_in, voiced)):
                    for marked, ns in ((done, self.names[p[0]]),) + (((coming, self._names_in[p[0]]),) if pending else ()):
                        marked[p[0]] = ops.apply(marked.get(p[0], set()), changed, ns)
                self._emit_names(p[0])
            if p[0] in self.modes:
                self._flags(p[0], ops.flags(self.isupport, self.modes[p[0]], p[1], p[2:]))
            net.emit("msg", target=p[0], **{"from": m.nick or "The server"}, text="sets " + " ".join(p[1:]),
                     time=m.tags.get("time", ""), id=m.tags.get("msgid", ""), kind="note")
        # An owner's command refused (#5192): not an operator, no such name, an unknown mode. Not a JOIN's or a PART's
        # (403, 442, 471-477): those are told by their own (join(), "parted")
        elif c in ("403", "442") and len(p) > 2 and p[1].lower() in self.typed:
            self.typed.discard(p[1].lower())
            net.emit("failed", why=f"{p[1]}: {p[-1]}")
        elif c == "324" and len(p) > 2:      # its modes, asked at a join (#5205): kept; said there when /mode asked them
            self._flags(p[1], ops.flags(self.isupport, "", p[2], p[3:]))
            if p[1].lower() not in self.typed:
                return
            self.typed.discard(p[1].lower())
            net.emit("msg", target=p[1], **{"from": m.nick or "The server"}, text="modes are " + " ".join(p[2:]),
                     time=m.tags.get("time", ""), id=m.tags.get("msgid", ""), kind="note")
        elif c == "331" and len(p) > 1:         # /topic asked, and there is none
            self.topics[p[1]] = ""
            net.emit("topic", channel=p[1], topic="")
        elif c in ("441", "443", "461", "467", "472", "481", "482", "501", "502", "421") and len(p) > 1:
            net.emit("failed", why=f"{p[1]}: {p[-1]}" if len(p) > 2 else p[-1])
        elif c in ("433", "432", "435", "437") and len(p) > 2 and p[1] != "*":      # a new name refused: taken, not allowed
            net.refused(p[1], p[-1])
        elif c == "330" and len(p) > 2 and p[1] == self.nick:     # WHOIS: logged in as
            net.names.account(p[2])
        elif c == "900" and len(p) > 2:
            net.names.account(p[2])
        elif c == "MARKREAD" and len(p) > 1 and p[1] != "*":
            net.emit("marker", target=self.conversation(p[0], ""), time=p[1].removeprefix("timestamp="))

    def _emit_names(self, channel):
        ns = self.names.get(channel, [])
        self.net.emit("names", channel=channel, nicks=self._shown(ns), away=sorted(self.away),
                      ops=sorted(n for n in self.ops.get(channel, ()) if n in ns),
                      voices=sorted(n for n in self.voices.get(channel, ()) if n in ns))

    def _realnames(self, got):
        """nick -> realname shown: kept, and told to the window when it changes what it has."""
        new = {n: r for n, r in got.items() if self.realnames.get(n.lower()) != r}
        if new:
            self.realnames.update((n.lower(), r) for n, r in new.items())
            self.net.emit("realnames", names=new)

    def _flags(self, channel, flags):
        if self.modes.get(channel) != flags:
            self.modes[channel] = flags
            self.net.emit("modes", channel=channel, modes=flags)

    def _member(self, channel, nick, joined):
        ns = self.names.setdefault(channel, [])
        if joined and nick not in ns:
            ns.append(nick)
        elif not joined and nick in ns:
            ns.remove(nick)
            self.ops.get(channel, set()).discard(nick)
            self.voices.get(channel, set()).discard(nick)
        self.net.emit("member", channel=channel, nick=nick, kind="join" if joined else "part")

    def _shown(self, nicks):
        """The names as the network has them, one's own too: where one's name is taken it is aurora_ beside the
        other aurora, and showing both as aurora would hide who is who (#5158)."""
        return list(nicks)

    def conversation(self, target, sender):
        """A message's place: the channel, or the other person of a private one, whichever way it went."""
        if self.ischannel(target):
            return target
        return target if sender in ("", self.nick) else sender


class NeverUp(ircclient.IRCError):
    """A network soju didn't have that didn't come up in CONNECT_WAIT: taken out of soju again. A server of one's own
    then goes from Chat too (#5200): most likely a mistyped address, never connected, so nothing is lost."""


class Network(threading.Thread):
    def __init__(self, key, info, chatd):
        super().__init__(daemon=True, name="net-" + key)
        self.key, self.info, self.d = key, info, chatd
        self.q = queue.Queue()
        self.sess = None
        self.monitored = set()
        self.names = Names(self)
        self.asked = set()      # the QUIET services the user has written to (or opened): shown as conversations
        self.dropped = False
        self.realname = ""      # one's realname on this network as soju has it (#5220)

    @property
    def me(self):
        return self.d.nick

    def emit(self, _event, **kw):
        self.d.emit(_event, network=self.key, **kw)

    def do(self, fn, *args):
        """A command from the window, run on this thread."""
        self.q.put((fn, args))

    def line(self, m, sess):
        text, kind = plain(m.params[-1]), "msg"
        if text.startswith("\x01"):
            body = text.strip("\x01")
            if not body.startswith("ACTION "):
                return None         # VERSION, PING and the rest of CTCP: nothing to show
            text, kind = body[7:], "action"
        if m.command == "NOTICE" and not m.nick or "." in m.nick and not sess.ischannel(m.params[0]):
            return None             # the server's own notices
        if m.nick.lower() in SERVICES or m.params[0].lower() in SERVICES:
            return None             # Chat's own words with NickServ and soju (history too): REGISTER has the password
        who, to = m.nick.lower(), m.params[0].lower()
        if to in QUIET:
            self.asked.add(to)      # one's own line to a service (from here or another device): its answers show
        elif who in QUIET and who not in self.asked and not sess.ischannel(to):
            about = _ABOUT.match(text)
            if not about:
                return None
            return {"target": about.group(1), "from": m.nick, "text": about.group(2), "time": m.tags.get("time", ""),
                    "id": m.tags.get("msgid", ""), "kind": "note"}
        return {"target": sess.conversation(m.params[0], m.nick), "from": self.me if m.nick == sess.nick else m.nick,
                "text": text, "time": m.tags.get("time", ""), "id": m.tags.get("msgid", ""), "kind": kind}

    # -- the thread
    def run(self):
        try:
            self._connect()
        except Exception as e:      # noqa: BLE001: whatever stops a network is told, not a crash of chatd
            self.d.forget(self)        # the next join tries again; the window drops the rows it added for it
            why = str(e) or type(e).__name__
            try:
                if isinstance(e, NeverUp) and self.info.get("own") and self.d.unserver(self.key, why):
                    why += ", so it is no longer among your servers"     # its row goes with it, and the window says why
            except OSError:
                pass        # the shared folder unwritable: the down is told all the same
            self.emit("down", why=why)
            return
        while not self.dropped:
            try:
                while True:
                    fn, args = self.q.get_nowait()
                    try:
                        fn(*args)
                    except (ircclient.IRCError, ValueError) as e:
                        self.emit("failed", target=args[0] if args else "", why=str(e))
                    except OSError:
                        self._reconnect()
                    if self.dropped:
                        return
            except queue.Empty:
                pass
            self.names.tick()
            try:
                self.sess.recv(READ_WAIT)
            except ircclient.IRCError as e:
                if str(e) != "no reply":
                    self.emit("status", text=f"Lost the connection to {self.info.get('name', self.key)}, connecting again…")
                    self._reconnect()
            except OSError:
                self._reconnect()
            self.sess.events.clear()        # told already in _track

    def _connect(self):
        d = self.d
        b = ircclient.Bouncer(d.addr, d.user, d.password)
        try:
            net = next((n for n in b.networks() if n.get("name") == self.key), None)
            if not net and self.key not in d.known:
                # A server of one's own removed while this thread started (#5200): not added back to soju
                raise ircclient.IRCError(f"{self.info.get('name', self.key)} was removed")
            if not net:
                # New: added, and waited for, so the joins that follow reach it. One that doesn't come up is taken
                # out of soju again, not left trying for ever. One soju has already is bound at once, up or not:
                # its channels and history are there, and soju reconnects it by itself
                self.emit("status", text=f"Connecting to {self.info.get('name', self.key)}…", busy=True)
                attrs = {"name": self.key, "host": self.info["host"], "port": str(self.info["port"]),
                         "tls": "1" if self.info.get("tls", True) else "0", "nickname": d.nick, "realname": d.about()}
                net = {"id": b.add_network(**attrs)}
                end = time.monotonic() + CONNECT_WAIT
                while time.monotonic() < end:
                    state = next((n.get("state") for n in b.networks() if n["id"] == net["id"]), "")
                    if state == "connected":
                        break
                    time.sleep(0.5)
                else:
                    b.del_network(net["id"])
                    self.emit("status", text="")
                    raise NeverUp(f"{self.info.get('name', self.key)} didn't answer")
            self.netid = net["id"]
            self.realname = net.get("realname", "")
        finally:
            b.close()
        self._open()
        self.emit("status", text="")

    def _open(self):
        d = self.d
        self.sess = Tracked(self, d.addr, d.user, d.password, self.netid, nick=d.nick)
        try:
            self._burst()
        except Exception:
            self.sess.sock.close()      # not left bound in soju while the next try opens another
            raise

    def _burst(self):
        self.emit("connected", nick=self.sess.nick)
        for ch in self.sess.channels():
            self.sess.send(f"NAMES {ch}")       # soju.im/no-implicit-names: who is here only when asked
            self.sess.send(f"MODE {ch}")        # its flags (+t, +s), for the channel's details (#5205)
            self._history(ch)
        for t in self.sess.people():
            if self.d.closed(self.key, t["target"], t["latest"]) or t["target"].lower() in SERVICES:
                continue
            lines = self._lines(t["target"])       # a QUIET service is asked once a line of one's own is among them
            if t["target"].lower() in QUIET and t["target"].lower() not in self.asked:
                continue
            nick = self.shown_name(t["target"], lines)
            self.emit("conversation", nick=nick, latest=t["latest"])
            self._history(nick, lines)
            self.watch(nick)
        self.sess.send(f"WHOIS {self.sess.nick}")      # logged in? 330 tells (_track), whoever reserved the name
        self.nickname()
        self.describe()         # set on another computer while this one's soju was on its own, or never sent here
        self.names.burst()
        self.names.first()      # never offered here yet (a first join; or Chat stopped before it was): offered now

    def drop(self):
        """A server of one's own removed (#5200, chatd.unserver, which took it out of soju): this thread ends. Run on
        this thread, between reads."""
        self.dropped = True
        try:
            self.sess.sock.close()
        except OSError:
            pass
        self.d.forget(self)

    def _reconnect(self):
        try:
            self.sess.sock.close()
        except OSError:
            pass
        delay = 2
        while True:
            time.sleep(delay)
            # A server of one's own removed on another computer (#5200): soju has no such network any more, and the
            # binds would fail for ever
            if self.info.get("own"):
                self.d.own_servers()        # read anew: known may be up to date already (a search, another thread)
            if self.info.get("own") and self.key not in self.d.known:
                self.dropped = True
                self.d.forget(self)
                self.d.emit("networks", networks=self.d.shown_networks())
                self.emit("status", text="")
                self.emit("down", why="removed from your servers on another computer")
                return
            try:
                self.monitored.clear()
                self._open()
                self.emit("status", text="")
                return
            except (OSError, ircclient.IRCError):
                delay = min(delay * 2, 60)

    def shown_name(self, target, lines):
        """A person's name as they last wrote it: soju's TARGETS gives it casefolded ("chanserv", "otso", #5199), the
        lines have it as it came. Their own latest line first, else the name one last wrote to; the key stays lower."""
        low = target.lower()
        for ln in reversed(lines):
            if ln["from"] != self.me and ln["from"].lower() == low:
                return ln["from"]
        for ln in reversed(lines):
            if ln["from"] == self.me and ln["target"].lower() == low:
                return ln["target"]
        return target

    def _lines(self, target):
        """A conversation's latest lines; a service's greetings before one's own first line to it are left out (the
        quiet line they made in a channel is for when they come, not history's)."""
        lines = []
        for m in self.sess._batch(f"CHATHISTORY LATEST {target} * {HISTORY}", "chathistory"):
            if m.command in ("PRIVMSG", "NOTICE"):
                ln = self.line(m, self.sess)
                if ln and ln["kind"] != "note":
                    lines.append(ln)
        return lines

    def _history(self, target, lines=None):
        lines = self._lines(target) if lines is None else lines
        marker = self.sess.joined.get(target, "") if self.sess.ischannel(target) else self.sess.read_marker(target)
        self.emit("history", target=target, lines=lines, marker=marker)

    # -- the window's commands (run on this thread through do())
    def join(self, channel):
        try:
            self.sess.join(channel)
        except ircclient.IRCError as e:
            self.emit("parted", channel=channel, why=f"Couldn't join {channel}: {str(e).split(':', 1)[-1].strip()}")
            return
        self.sess.asked_join.add(channel.lower())
        self.sess.send(f"NAMES {channel}")
        self.sess.send(f"MODE {channel}")
        self._history(channel)

    def part(self, channel):
        self.sess.part(channel)

    def send(self, target, text, action=False):
        """One message, split where it is too long for one line. Sent without waiting: soju passes a label on only
        to a network that has labeled-response, which Libera's and hackint's servers don't, so a send can't know its
        own reply. The echo comes as any line does, and so does a 401 or 404 (_track tells them)."""
        ircclient.check_target(target)
        if target.lower() in QUIET:
            self.asked.add(target.lower())      # before its echo and the service's answer come
        for chunk in split(text, ircclient.MAX_TEXT - (9 if action else 0)):
            body = f"\x01ACTION {chunk}\x01" if action else chunk
            self.sess.send(f"PRIVMSG {target} :{body}")

    def raw(self, line):
        """A line the user typed as IRC (/mode, /topic, /quote …, commands.py); what comes back is told in _track.
        The channels it names are kept: a 403 or 442 about one is said, where a JOIN's or PART's has its own word."""
        if any(c in line for c in "\r\n\0"):
            raise ValueError("one line only")
        self.sess.typed.update(w.lower() for w in line.split()[1:3] if self.sess.ischannel(w))
        self.sess.send(line)

    def seen(self, target, stamp):
        if stamp:
            self.sess.mark_read(target, stamp)

    def watch(self, nick):
        """Whether a person is here, now and as it changes (MONITOR), where the network has it."""
        if "MONITOR" in self.sess.isupport and nick.lower() not in self.monitored:
            self.monitored.add(nick.lower())
            self.sess.send(f"MONITOR + {nick}")

    def who(self, target):
        """Realnames (#5220) of a channel's people or one person, asked once a connection: the window asks when it shows
        them (the people panel, a name's card), not at every join, so a burst of channels isn't a burst of WHOs. What
        changes later comes by itself (extended-join, SETNAME, NICK)."""
        ircclient.check_target(target)
        low = target.lower()
        if low in self.sess.who_asked or not self.sess.ischannel(target) and low in self.sess.realnames:
            return
        self.sess.who_asked.add(low)
        self.sess.send(f"WHO {target}")

    def describe(self, cleared=False):
        """One's realname here made the description chosen (hubconf, every network's): SETNAME, which soju keeps for
        the network and passes on where the network has it, else it connects there again to give it. None chosen is
        the nick only when the user cleared it: a computer that has none yet (a new one) leaves soju's as it is."""
        wanted = self.d.about() if cleared or hubconf.about() else ""
        if wanted and wanted != self.realname:
            self.realname = wanted
            self.sess.send(f"SETNAME :{wanted}")

    def talk(self, nick):
        if nick.lower() in QUIET:
            self.asked.add(nick.lower())        # opened by the user: what the service says shows there
        self.watch(nick)
        self._history(nick)

    def untalk(self, nick):
        """A conversation closed: a service in it speaks quietly again until the user writes to it."""
        self.asked.discard(nick.lower())

    # -- one's own name on this network (#5158)
    @property
    def wanted(self):
        return self.d.state.get("nicks", {}).get(self.key) or self.d.nick

    def nickname(self, why=""):
        """What the network calls one, and whether it is what one asked for: a name taken there gets a _ from soju."""
        now = self.sess.nick
        # The name chosen for every network is never "taken", even where another was kept (it came free since)
        taken = now.lower() not in (self.wanted.lower(), self.d.nick.lower())
        self.emit("nick", nick=now, wanted=self.wanted, taken=taken, why=why)

    def rename(self, nick):
        """Another name here, or the one the network gave kept: soju keeps it for the next connection too."""
        nick = nick.strip()
        if not re.fullmatch(r"[A-Za-z\[\]\\`^{}_|][A-Za-z0-9\[\]\\`^{}_|-]{0,31}", nick):
            raise ValueError("Letters, numbers, _ and - only, starting with a letter.")
        with self.d.lock:
            self.d.state.setdefault("nicks", {})[self.key] = nick
            self.d._save()
        if nick == self.sess.nick:
            # Kept as Chat's choice only: telling soju (network update -nick) would reconnect the network, and its
            # _ comes back by itself while the name stays taken
            self.nickname()
        else:
            self.sess.send(f"NICK {nick}")      # soju passes it on and keeps it as the network's nickname

    def renamed(self):
        self.nickname()

    def refused(self, nick, text):
        name = self.info.get("name", self.key)
        self.nickname(f"{nick} is taken on {name} too." if "use" in text.lower() or "taken" in text.lower()
                      else f"{name} doesn't take {nick}: {text}")


def split(text, limit):
    """Text in pieces of at most limit bytes, at a space where there is one."""
    out = []
    while len(text.encode()) > limit:
        cut = text.encode()[:limit].decode("utf-8", "ignore")
        at = cut.rfind(" ")
        piece = cut[:at] if at > limit // 2 else cut
        out.append(piece)
        text = text[len(piece):].lstrip(" ")
    return out + [text] if text else out
