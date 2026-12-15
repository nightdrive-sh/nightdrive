#!/usr/bin/env python3
"""Chat's connection (#5149): the window (IrcChat.qml) runs this and talks to it in JSON lines.

It speaks to one soju, with one thread per network (network.py): the Hub's, where `hub setup … chat on` put one
(hubconf.py's hub.json, synced to every computer, #5164), else its own on this computer (soju_service.py starts it).
The first time it finds the Hub's, a soju of this computer's own is moved there (move.py). The
window sends commands on stdin, one JSON object a line ({"cmd": "join", "network": "libera", "name": "#fedora"});
what happens comes back on stdout the same way ({"event": "msg", "network": …}). The window keeps nothing of its own:
opened again, it gets the channels, the people and their history from soju anew.

Commands: start {nick, picks}, join/part {network, name}, send {network, target, text}, seen {network, target, time},
talk/close {network, nick}, server {value: host[:port]} (one's own, #5197), unserver {network} (#5200), directory {}, focus {on}: whether the window has the keyboard (a mention or a
private line notifies only without it), mute {network, target, on}; one's name on a network (#5158): reserve {network, value: email},
code {network, value}, dismiss {network}, password {network}, rename {network, value: nick}; about {value} (one's short
description, #5220), who {network, target} (realnames of a channel's people or a person).
Events: hello, status, connected, down, joined, parted, topic, names, member, away, here, msg, history, marker,
conversation, failed, directory, networks, server, unserver, reserve, account, password, nick, muted, notify, about,
realnames (README.md, the backend's).

Kept in its folder (~/.local/share/nightdrive/chat, or --home): state.json (the nickname, the conversations closed,
the name on each network and its reservation's state), names.json (0600: the passwords Chat made, reserve.py) and
directory.json (the networks' channels for the search, fetched at most once a day). One's own servers are in
the folder shared through the Hub (hubconf.py's servers.json, #5200).

For tests and trials, another soju and other networks: --addr, --user, $CHAT_PASSWORD, --networks (testnet.py's).
"""

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import commands  # noqa: E402
import hubconf  # noqa: E402
import ircclient  # noqa: E402
import mention  # noqa: E402
import realname  # noqa: E402
import move  # noqa: E402
import network  # noqa: E402
import servers  # noqa: E402
from reserve import SERVICES  # noqa: E402
from soju_service import Soju  # noqa: E402

HOME = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "nightdrive", "chat")
NETWORKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "networks.json")
DIRECTORY_AGE = 24 * 3600     # the channel list is fetched at most once a day (#5148: ~45 s, 3 MB, nine networks)
DIRECTORY_MIN = 3             # a channel with fewer people isn't worth searching: most are someone's own
TOPIC_MAX = 160
DIRECTORY_RETRY = 3600        # a network that didn't answer is asked again after an hour
NAME_CMDS = {"reserve", "code", "dismiss", "password", "rename"}
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
HUB_JOINED = os.path.expanduser("~/.config/nightdrive/hub.json")      # config/hub/lib/settings.py's: a Hub joined
HUB_SYNC_WAIT = 30            # seconds the first sync of Chat's shared folder may take, on a computer new to it
SLOW_CONNECT = 1.0            # past this the window says it is connecting (#5190: the Hub over tailscale takes ~0.1 s)


def signal(topic, data):
    """The desktop's notification, as a signal's default rule (plugins/chat/signals.json): muted or replaced by the
    user's rules, and shown in Do not disturb's way. $CHAT_NO_SIGNALS (the tests): only told on stdout."""
    if os.environ.get("CHAT_NO_SIGNALS"):
        return
    sys.path.insert(0, os.path.join(REPO, "config/signals"))
    try:
        import rules_defaults
        rules_defaults.emit_or_notify(topic, data, src="chat")
    except Exception as e:      # noqa: BLE001: a notification that can't go mustn't stop the chat
        print(f"chatd: {topic}: {e}", file=sys.stderr)


class Chatd:
    def __init__(self, home, known, addr=None, user=None, password=None):
        self.home, self.known = home, known
        os.makedirs(home, mode=0o700, exist_ok=True)
        self.statefile = os.path.join(home, "state.json")
        self.lock = threading.RLock()       # state.json and names.json: changed and saved from the networks' threads
        self.state = self._load(self.statefile, {"nick": "", "closed": {}})
        if self.state.get("servers"):       # #5197 kept them here, this computer's alone: to the shared folder
            hubconf.set_servers(self.state.pop("servers"))
            self._save()
        self.own_servers()
        self.nick = self.state["nick"]
        self.addr, self.user, self.password = addr, user, password
        self.hub = None
        self.soju = None if addr else Soju(home)
        self.focused = False
        self.muted = hubconf.muted()
        self.nets = {}
        self._out = threading.Lock()
        self._fetching = False
        self.suggested = []

    # -- out
    def emit(self, _event, **kw):
        line = json.dumps({"event": _event, **kw}, ensure_ascii=False)
        with self._out:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()

    # -- state
    @staticmethod
    def _load(path, default):
        try:
            with open(path) as f:
                return {**default, **json.load(f)}
        except (OSError, ValueError):
            return default

    def _save(self):
        # Each network's thread saves too (its name, its reservation, #5158): one at a time, the dict copied whole
        with self.lock:
            text = json.dumps(self.state)
            tmp = self.statefile + ".tmp"
            with open(tmp, "w") as f:
                f.write(text)
            os.replace(tmp, self.statefile)

    def closed(self, key, nick, latest):
        """A conversation the user closed stays closed until someone writes in it again."""
        at = self.state["closed"].get(f"{key}/{nick.lower()}")
        return bool(at) and latest <= at

    def own_servers(self):
        """known brought up to date with one's own servers (#5197) as the shared folder has them now: another computer
        may have added or removed one (#5200). The keys newly known, or None when nothing changed."""
        shared = hubconf.servers()
        with self.lock:
            gone = [k for k, v in self.known.items() if v.get("own") and k not in shared]
            new = [k for k in shared if k not in self.known]
            for k in gone:
                del self.known[k]
            for k, v in shared.items():
                if k in self.known and not self.known[k].get("own"):
                    continue        # networks.json's own name for it now (a later Chat): it stays the one Chat knows
                self.known[k] = v
        return new if gone or new else None

    def info(self, key):
        return self.known.get(key) or {"name": key}

    # -- start
    def shown_networks(self):
        return {k: {"name": v["name"], "address": v.get("address", "shown"), "about": v.get("about", ""),
                    "own": bool(v.get("own"))} for k, v in self.known.items()}

    def hello(self):
        self.own_servers()
        self.emit("hello", nick=self.nick, suggested=self.suggested, networks=self.shown_networks())
        self.emit("muted", keys=sorted(self.muted))
        self.emit("about", text=hubconf.about())
        if self.nick:
            self.connect()

    def find_hub(self):
        """The Hub's soju, when `hub setup … chat on` made one. On a computer joined to a Hub, Chat's shared folder is
        made and synced once first, so a computer new to Chat finds the Hub's soju rather than starting one of its own."""
        if self.addr and not self.hub:
            return None         # another soju given (tests, trials)
        # Once per computer, not "while the folder is missing": a mute or a server of one's own makes the folder before
        # any Hub is joined (#5200's review), and that skipped the sync, so a local soju started beside the Hub's
        synced = os.path.join(self.home, "hub-synced")
        if os.path.exists(HUB_JOINED) and not hubconf.hub() and not os.path.exists(synced):
            os.makedirs(hubconf.folder(), mode=0o700, exist_ok=True)
            try:
                subprocess.run([os.path.join(REPO, "bin/nightdrive"), "hub", "sync"], capture_output=True,
                               timeout=HUB_SYNC_WAIT)
            except (OSError, subprocess.SubprocessError):
                pass
            open(synced, "w").close()
        return hubconf.hub()

    def connect(self):
        hub = self.find_hub()
        if hub:
            self.hub, self.soju = hub, None
            self.addr, self.user, self.password = hubconf.addr(hub), hub["user"], hub["password"]
            if os.path.exists(HUB_JOINED):
                hubconf.share_push()        # the phone's notifications from the Hub, with this computer's key
            if move.needed(self.home):
                try:
                    moved = move.move(self.home, self.addr, self.user, self.password,
                                      tell=lambda t: self.emit("status", text=t))
                    self.emit("status", text=f"Your channels are on the Hub now ({', '.join(moved)})" if moved else "")
                except move.Partly as e:
                    self.emit("status", text="Not moved to the Hub, join again there: " +
                              "; ".join(f"{k} ({v})" for k, v in e.args[0].items()))
                except (OSError, ircclient.IRCError, RuntimeError, subprocess.SubprocessError) as e:
                    # Tried again at the next start; the Hub's soju is used meanwhile all the same
                    self.emit("status", text=f"Couldn't move your channels to the Hub yet: {e}")
        if self.soju:
            why = self.soju.missing()
            if why:
                self.emit("status", text="Chat can't connect: " + why)
                return False
            try:
                self.user, self.password = self.soju.ensure()
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as e:
                self.emit("status", text=f"Chat can't connect: soju didn't start ({e})")
                return False
            self.addr = self.soju.addr
        # A Hub asleep or out of reach (tailscale down) takes up to ircclient's TIMEOUT to say so: the window, open
        # with an empty sidebar meanwhile, says why it waits rather than looking empty (#5190)
        said = []

        def connecting():
            said.append(True)
            self.emit("status", text="Connecting to Chat on your Hub…" if self.hub else "Connecting…", busy=True)
        slow = threading.Timer(SLOW_CONNECT, connecting)
        slow.daemon = True
        slow.start()
        try:
            b = ircclient.Bouncer(self.addr, self.user, self.password)
            listed = b.networks()
            b.close()
            keys = [n.get("name") for n in listed]
            self.adopt(listed)
        except (OSError, ircclient.IRCError) as e:
            slow.cancel()
            self.emit("status", text=f"Chat can't connect: {e}")
            return False
        slow.cancel()
        if said:
            self.emit("status", text="")
        for k in keys:
            self.network(k)
        return True

    def adopt(self, listed):
        """A network soju is on that Chat doesn't know is a server of one's own whose entry was lost (a computer's
        servers.json lost to another's in a sync conflict, a Chat before #5200): kept again from soju's own record of
        it, so it has its name and can be removed, rather than staying in soju for good under a bare key."""
        lost = {}
        with self.lock:
            for n in listed:
                key = n.get("name")
                if key and key not in self.known and n.get("host"):
                    lost[key] = self.known[key] = {
                        "name": key, "host": n["host"], "port": int(n.get("port") or servers.PORT),
                        "tls": n.get("tls", "1") != "0", "address": "shown", "reserve": {"how": "unknown"}, "own": True}
            if lost:
                hubconf.set_servers(lost)
        if lost:
            self.emit("networks", networks=self.shown_networks())

    def forget(self, net):
        if self.nets.get(net.key) is net:
            del self.nets[net.key]

    # -- notifications (#5164): a mention or a private line while the window doesn't have the keyboard
    def notice(self, net, line, sess):
        if self.focused or line["kind"] not in ("msg", "action") or not line["text"].strip():   # a blank line: no news
            return
        what = mention.kind(line["target"], line["from"], line["text"], (self.nick, sess.nick), sess.ischannel)
        if not what:
            return
        self.muted = hubconf.muted()        # read again: another computer may have changed it (the Hub syncs it)
        if f"{net.key}/{line['target']}".lower() in self.muted:
            return
        data = {"network": net.key, "network_name": net.info.get("name", net.key), "target": line["target"],
                "from": line["from"], "text": mention.body(line["text"]),
                "where": line["target"] if what == "mention" else line["from"]}
        self.emit("notify", kind=what, **data)
        signal("chat." + what, data)

    def mute(self, key, target, on):
        self.muted = hubconf.set_muted(f"{key}/{target}", on)
        self.emit("muted", keys=sorted(self.muted))

    def about(self):
        """The realname to send (#5220): one's description, every computer's, else the nick as before."""
        return hubconf.about() or self.nick

    def describe(self, text):
        """One's description changed: kept for every computer, and given to every network now."""
        text = realname.clean(text)
        hubconf.set_about(text)
        self.emit("about", text=text)
        for net in list(self.nets.values()):
            if net.sess:
                net.do(net.describe, True)

    def network(self, key):
        net = self.nets.get(key)
        if not net:
            net = self.nets[key] = network.Network(key, self.info(key), self)
            net.start()
        return net

    # -- commands
    def start(self, nick, picks=()):
        self.nick = self.state["nick"] = nick
        self._save()
        if self.connect():
            for p in picks:
                self.join(p["network"], p["name"])
        else:       # the rows the window added for the picks go: nothing will join them
            for key in {p["network"] for p in picks}:
                self.emit("down", network=key, why="no connection")

    def join(self, key, name):
        if key not in self.known and key not in self.nets:
            self.emit("parted", network=key, channel=name, why=f"Chat doesn't know the network {key}")
            return
        self.network(key).do(self.nets[key].join, name)

    def part(self, key, name):
        if key in self.nets:
            self.nets[key].do(self.nets[key].part, name)

    def send(self, key, target, text):
        """A line typed in the window: a message to the conversation open, or one of the commands IRC's users
        type out of habit (commands.py has a channel owner's). /msg went to the channel as text (#5176): a command is never sent as a message, and one
        Chat doesn't know is said, not sent."""
        # What is wrong with a line typed is told in its conversation (network, target), where it stays to be read,
        # not in a toast that goes before a long one is read (Jari, #5202)
        def said(why):
            self.emit("failed", network=key, target=target, why=why)
        kind, *what = commands.typed(text)
        if kind == "wrong":
            said(what[0])
            return
        if kind == "command":
            word, rest = what
            if word in ("msg", "query", "q", "m"):
                # The name up to any space or line break (⇧⏎ after it), checked before anything is opened or sent
                parts = rest.split(None, 1)
                nick, body = (parts + ["", ""])[:2]
                try:
                    ircclient.check_target(nick)
                    if nick.startswith(("#", "&")) and word in ("query", "q"):
                        raise ValueError
                except ValueError:
                    said(f"/{word} takes a name: /{word} name message")
                    return
                if nick.lower() in SERVICES:      # NickServ's words are Chat's own (#5158): never typed or shown
                    said(f"Chat speaks to {nick} itself: reserve your name from the card instead")
                    return
                if not nick.startswith(("#", "&")):
                    self.talk(key, nick)
                    self.emit("conversation", network=key, nick=nick, latest="", open=True)
                if body.strip():
                    # Said as it is (/msg bob /join #x isn't a join), but /msg bob /me waves is an action, as it was
                    me = commands.typed(body.strip())
                    self.say(key, nick, *(me[1:] if me[0] == "say" and me[2] else (body.strip(),)))
            elif word == "join":
                name = rest.split()[0]
                self.join(key, name if name.startswith(("#", "&")) else "#" + name)
            elif commands.known(word):     # an owner's commands (#5192): /mode, /topic, /op, /kick, /quote …
                try:
                    out = commands.lines(word, rest, target)
                except ValueError as e:
                    why = str(e)
                    said(why if why.startswith(("/", "Not in", "Chat")) else
                         f"/{word}: {commands.USAGE[commands.known(word)]}")
                    return
                if key not in self.nets:
                    said(f"Not connected to {key}")
                elif commands.known(word) == "part":
                    self.part(key, out[0].split()[1])
                else:
                    for ln in out:
                        self.nets[key].do(self.nets[key].raw, ln)
            else:
                # Not the whole list (Jari, #5205): what a casual user wants is behind clicks; ? has the commands
                said(f"Chat doesn't know /{word}. Most things are in a name's menu or the channel's details; "
                     "? lists the commands.")
            return
        self.say(key, target, *what)

    def say(self, key, target, text, action=False):
        """text as it is, a message a line (an action, /me, its first line only)."""
        for ln in text.split("\n"):         # a line each: IRC has no line breaks in a message
            if ln.strip():
                self.nets[key].do(self.nets[key].send, target, ln, action)
                action = False

    def seen(self, key, target, stamp):
        if key in self.nets and stamp:
            self.nets[key].do(self.nets[key].seen, target, stamp)

    def talk(self, key, nick):
        if self.state["closed"].pop(f"{key}/{nick.lower()}", None):
            self._save()
        if key in self.nets:
            self.nets[key].do(self.nets[key].talk, nick)

    def close(self, key, nick):
        self.state["closed"][f"{key}/{nick.lower()}"] = time.strftime("%Y-%m-%dT%H:%M:%S.999Z", time.gmtime())
        self._save()
        if key in self.nets:
            self.nets[key].do(self.nets[key].untalk, nick)

    def server(self, text, tls=True):
        """A server of one's own (#5197, servers.py): known from now on, and the window told its key, to look for a
        channel there. Nothing connects yet: soju adds it with the first channel joined, as a network Chat knows."""
        try:
            host, port = servers.parse(text)
        except ValueError as e:
            self.emit("failed", why=str(e))
            return
        self.own_servers()
        with self.lock:
            key, new = servers.add(self.known, host, port, tls)
            if new:
                self.known[key] = new
                hubconf.set_servers({key: new})
        if new:
            self.emit("networks", networks=self.shown_networks())
        self.emit("server", network=key)
        if new:
            self.list_one(key)

    def unserver(self, key, why=""):
        """A server of one's own taken out (#5200): ⋯ › Remove in Other networks, or by itself when its first connection
        never came up (network.py's NeverUp, which took it out of soju already; why says so). Out of soju first (it
        leaves its channels there), whether or not a thread of this computer's is on it: one soju can't be told is
        kept, not forgotten with soju still on it. Then out of every computer's (the shared folder) and of the search.
        False when it wasn't one's own (any more: removed meanwhile)."""
        with self.lock:
            if not self.known.get(key, {}).get("own"):
                if not why:
                    self.emit("failed", why=f"{self.info(key)['name']} isn't a server you added")
                return False
        if not why and self.addr:
            try:
                b = ircclient.Bouncer(self.addr, self.user, self.password)
                try:
                    for n in b.networks():
                        if n.get("name") == key:
                            b.del_network(n["id"])
                finally:
                    b.close()
            except (OSError, ircclient.IRCError) as e:
                self.emit("failed", why=f"Couldn't remove {self.info(key)['name']}: {e}")
                return False
        with self.lock:
            info = self.known.pop(key, None)
            hubconf.set_servers({key: None})
        if not info:
            return False
        net = self.nets.get(key)
        if net:
            net.do(net.drop)
        path = os.path.join(self.home, "directory.json")
        with self.lock:
            cached = self._load(path, {"fetched": 0, "channels": [], "notes": []})
            kept = [c for c in cached["channels"] if c["network"] != key]
            if len(kept) != len(cached["channels"]):
                cached["channels"] = kept
                self._write_directory(path, cached)
                self.emit("directory", **cached)
        self.emit("networks", networks=self.shown_networks())
        self.emit("unserver", network=key, name=info["name"], why=why)
        return True

    def _write_directory(self, path, data):
        # Under the lock, and a temporary file of its own: a removal and a fetch may write at once (#5200's review)
        with self.lock:
            tmp = f"{path}.{threading.get_ident()}.tmp"
            with open(tmp, "w") as f:
                json.dump(data, f, ensure_ascii=False)
            os.replace(tmp, path)

    # -- one's name on a network (#5158): reserved, or another where it is taken
    def name_cmd(self, cmd, key, value):
        net = self.nets[key]
        fn = {"reserve": net.names.reserve, "code": net.names.code, "dismiss": net.names.dismiss,
              "password": net.names.show_password, "rename": net.rename}[cmd]
        net.do(fn, *([value] if cmd in ("reserve", "code", "rename", "password") else []))

    # -- the search's directory
    def directory(self):
        new = self.own_servers()
        if new is not None:         # another computer added or removed one of one's own (#5200)
            self.emit("networks", networks=self.shown_networks())
        path = os.path.join(self.home, "directory.json")
        cached = self._load(path, {"fetched": 0, "channels": [], "notes": []})
        if cached["channels"]:
            self.emit("directory", **cached)
        if time.time() - cached["fetched"] < DIRECTORY_AGE or self._fetching:
            if new:
                self.list_one(*new)
            return
        self._fetching = True
        if not cached["channels"]:
            self.emit("directory", fetched=0, channels=[], notes=[], fetching=True)
        threading.Thread(target=self._fetch, args=(path, cached), daemon=True).start()

    def list_one(self, *keys):
        """A server just added (#5197), here or on another computer: its channels at once, put with the others', not
        after the day's wait. A full fetch running asks it already (it is in known)."""
        if self._fetching:
            return
        self._fetching = True
        path = os.path.join(self.home, "directory.json")
        cached = self._load(path, {"fetched": 0, "channels": [], "notes": []})
        threading.Thread(target=self._fetch, args=(path, cached, set(keys)), daemon=True).start()

    def _fetch(self, path, cached, only=None):
        def one(item):
            key, n = item
            try:
                chans, _ = ircclient.list_direct(n["host"], int(n["port"]), tls=n.get("tls", True))
                return key, chans, ""
            except Exception as e:      # noqa: BLE001: one network's trouble (a timeout, a line not as expected)
                return key, None, f"{n['name']}: {e or type(e).__name__}"
        out, notes, failed = [], [], set()
        try:
            asked = {k: v for k, v in self.known.items() if not only or k in only}
            with ThreadPoolExecutor(len(asked) or 1) as pool:
                for key, chans, note in pool.map(one, asked.items()):
                    if chans is None:
                        notes.append(note)
                        failed.add(key)
                        continue
                    out += [{"network": key, "name": c["name"], "people": c["users"],
                             "topic": network.plain(c["topic"])[:TOPIC_MAX]}
                            for c in chans if c["users"] >= DIRECTORY_MIN and c["name"] != "*"]
            # A network that didn't answer keeps what it had, and is asked again in an hour, not a day. Not for a server
            # of one's own: a mistyped one would have every network listed again each hour (#5197's review)
            out += [c for c in cached["channels"] if c["network"] in failed or only and c["network"] not in only]
            out = [c for c in out if c["network"] in self.known]       # not a server removed meanwhile (#5200)
            out.sort(key=lambda c: -c["people"])
            retry = {k for k in failed if not asked[k].get("own")}
            fetched = cached["fetched"] if only else time.time() - (DIRECTORY_AGE - DIRECTORY_RETRY if retry else 0)
            got = {"fetched": fetched, "channels": out, "notes": cached.get("notes", []) if only else notes}
            if only and failed:
                self.emit("failed", why=f"Couldn't list the channels of {notes[0]}")
            if out:         # nothing at all (offline): the next search tries again
                self._write_directory(path, got)
            self.emit("directory", **got)
        finally:
            self._fetching = False

    # -- in
    def serve(self, stream):
        for raw in stream:
            try:
                c = json.loads(raw)
            except ValueError:
                continue
            cmd = c.get("cmd")
            try:
                if cmd == "start":
                    self.start(c["nick"], c.get("picks", []))
                elif cmd == "join":
                    self.join(c["network"], c["name"])
                elif cmd == "part":
                    self.part(c["network"], c["name"])
                elif cmd == "send" and c["network"] in self.nets:
                    self.send(c["network"], c["target"], c["text"])
                elif cmd == "seen":
                    self.seen(c["network"], c["target"], c.get("time", ""))
                elif cmd == "talk":
                    self.talk(c["network"], c["nick"])
                elif cmd == "close":
                    self.close(c["network"], c["nick"])
                elif cmd == "server":
                    self.server(str(c["value"]), bool(c.get("tls", True)))
                elif cmd == "unserver":
                    self.unserver(c["network"])
                elif cmd == "directory":
                    self.directory()
                elif cmd == "about":
                    self.describe(c.get("value", ""))
                elif cmd == "who" and c["network"] in self.nets:
                    net = self.nets[c["network"]]
                    net.do(net.who, str(c["target"]))
                elif cmd == "focus":
                    self.focused = bool(c.get("on"))
                elif cmd == "mute":
                    self.mute(c["network"], c["target"], bool(c.get("on")))
                elif cmd in NAME_CMDS and c["network"] in self.nets:
                    self.name_cmd(cmd, c["network"], c.get("value", ""))
            except (KeyError, TypeError) as e:
                self.emit("failed", why=f"bad command {cmd}: {e}")



def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--home", default=os.environ.get("CHAT_HOME") or HOME)
    ap.add_argument("--networks", default=os.environ.get("CHAT_NETWORKS") or NETWORKS)
    ap.add_argument("--addr", default=os.environ.get("CHAT_ADDR"), help="another soju (tests): unix:PATH")
    ap.add_argument("--user", default=os.environ.get("CHAT_USER"))
    a = ap.parse_args(argv)
    with open(a.networks) as f:
        conf = json.load(f)
    d = Chatd(a.home, conf["networks"], a.addr, a.user, os.environ.get("CHAT_PASSWORD", "") if a.addr else None)
    d.suggested = conf.get("suggested", [])
    d.hello()
    d.serve(sys.stdin)      # the window closed its end: Chat closed, soju stays on the networks
    return 0


if __name__ == "__main__":
    sys.exit(main())
