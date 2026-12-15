#!/usr/bin/env python3
"""chatd.py as the window uses it, against testnet.py's soju and two Ergo networks on loopback (#5149): a nickname,
a channel joined, messages both ways, a private message from someone else, one to nobody, the search's directory, and
everything back after chatd is started again (the window closed and opened).

Skips itself where soju or Ergo isn't built (CI): plugins/chat/backend/build-poc.sh builds them.
"""

import json
import os
import queue
import random
import shutil
import string
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import testnet  # noqa: E402

WHY = testnet.available()


def say(sock, line):
    sock.sendall(line.encode() + b"\r\n")


def read_until(sock, text, timeout=10):
    """What a plain client got, up to a line with text in it."""
    sock.settimeout(timeout)
    buf = b""
    end = time.monotonic() + timeout
    while text.encode() not in buf and time.monotonic() < end:
        data = sock.recv(65536)
        if not data:
            break
        buf += data
    return buf.decode(errors="replace")


def rnd(prefix):
    return prefix + "".join(random.choice(string.ascii_lowercase) for _ in range(5))


class Chatd:
    """chatd.py in a process of its own, as the window runs it."""

    def __init__(self, net, home, networks, extra=None):
        env = {**os.environ, "CHAT_NO_KEYRING": "1", "CHAT_ADDR": net.addr, "CHAT_USER": net.user, "CHAT_PASSWORD": net.password, **(extra or {})}
        self.p = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "chatd.py"), "--home", home,
                                   "--networks", networks], env=env, text=True,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.q = queue.Queue()
        self.seen = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.p.stdout:
            self.q.put(json.loads(line))

    def cmd(self, **c):
        self.p.stdin.write(json.dumps(c) + "\n")
        self.p.stdin.flush()

    def expect(self, pred, timeout=15, what=""):
        for e in self.seen:         # one that came while waiting for another
            if pred(e):
                self.seen.remove(e)
                return e
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                e = self.q.get(timeout=end - time.monotonic())
            except queue.Empty:
                break
            if pred(e):
                return e
            self.seen.append(e)
        raise AssertionError(f"no event {what}; got {[x.get('event') for x in self.seen][-30:]}")

    def stop(self):
        self.p.stdin.close()
        self.p.wait(10)


@unittest.skipUnless(not WHY, WHY)
class ChatdTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net = testnet.TestNet().start()
        cls.tmp = tempfile.mkdtemp(prefix="chatd-test-")
        cls.networks = os.path.join(cls.tmp, "networks.json")
        nets = {k.lower(): {"name": k, "host": "127.0.0.1", "port": p, "tls": False, "address": "shown"}
                for k, p in cls.net.ports.items()}
        # TestA mails a code, as Libera does (Ergo's NickServ, with its own VERIFY line); TestB has no reservations
        nets["testa"]["reserve"] = {"how": "code", "verify": "VERIFY {account} {code}", "hides": True}
        nets["testb"]["reserve"] = {"how": "none"}
        with open(cls.networks, "w") as f:
            json.dump({"networks": nets, "suggested": [{"network": "testa", "name": "#lobby", "picked": True,
                                                         "why": "a test"}]}, f)
        cls.home = os.path.join(cls.tmp, "home")
        cls.nick = rnd("me")
        cls.others = []

    @classmethod
    def tearDownClass(cls):
        for s in cls.others:
            s.close()
        cls.net.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def other(self, nick, *lines):
        s = testnet.direct(self.net.ports["TestA"], nick)
        self.others.append(s)
        for ln in lines:
            say(s, ln)
        return s

    def test_a_whole_session_and_again(self):
        d = Chatd(self.net, self.home, self.networks)
        try:
            hello = d.expect(lambda e: e["event"] == "hello", what="hello")
            self.assertEqual("", hello["nick"])
            self.assertEqual("#lobby", hello["suggested"][0]["name"])

            d.cmd(cmd="start", nick=self.nick, picks=[{"network": "testa", "name": "#lobby"}])
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == "#lobby", 30, "joined")
            d.expect(lambda e: e["event"] == "history" and e["target"] == "#lobby", what="history")

            bob = rnd("bob")
            self.other(bob, "JOIN #lobby", "PRIVMSG #lobby :hello lobby")
            d.expect(lambda e: e["event"] == "member" and e["nick"] == bob, what="bob joins")
            got = d.expect(lambda e: e["event"] == "msg" and e["text"] == "hello lobby", what="bob's line")
            self.assertEqual(("#lobby", bob, "msg"), (got["target"], got["from"], got["kind"]))

            d.cmd(cmd="send", network="testa", target="#lobby", text="/me waves")
            got = d.expect(lambda e: e["event"] == "msg" and e["text"] == "waves", what="own action's echo")
            self.assertEqual((self.nick, "action"), (got["from"], got["kind"]))
            d.cmd(cmd="send", network="testa", target="#lobby", text="hi " + bob)
            d.expect(lambda e: e["event"] == "msg" and e["text"] == "hi " + bob, what="own line's echo")

            # A private message from a second test nickname: a conversation of its own, named for them
            carol = rnd("carol")
            self.other(carol, "JOIN #lobby", f"PRIVMSG {self.nick} :psst, just you")
            got = d.expect(lambda e: e["event"] == "msg" and e["text"] == "psst, just you", what="carol's message")
            self.assertEqual((carol, carol), (got["target"], got["from"]))
            d.cmd(cmd="talk", network="testa", nick=carol)
            here = d.expect(lambda e: e["event"] == "here" and e["nick"].lower() == carol, what="carol is here")
            self.assertTrue(here["here"])
            d.cmd(cmd="seen", network="testa", target=carol, time=got["time"])
            d.expect(lambda e: e["event"] == "marker" and e["target"] == carol, what="read marker")

            d.cmd(cmd="send", network="testa", target="nobodyhere", text="are you there")
            got = d.expect(lambda e: e["event"] == "failed", what="401")
            self.assertEqual("nobodyhere isn't here, the message wasn't delivered", got["why"])

            d.cmd(cmd="directory")
            got = d.expect(lambda e: e["event"] == "directory" and e["channels"], 30, "directory")
            self.assertIn(("testa", "#lobby"), [(c["network"], c["name"]) for c in got["channels"]])
        finally:
            d.stop()

        # The window closed and opened: the nickname, the channel, its lines and the conversation come back from soju
        d = Chatd(self.net, self.home, self.networks)
        try:
            self.assertEqual(self.nick, d.expect(lambda e: e["event"] == "hello")["nick"])
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == "#lobby", 30, "joined again")
            h = d.expect(lambda e: e["event"] == "history" and e["target"] == "#lobby", what="history again")
            self.assertEqual(["hello lobby", "waves", "hi " + bob], [ln["text"] for ln in h["lines"]][-3:])
            d.expect(lambda e: e["event"] == "conversation" and e["nick"] == carol, what="carol's conversation")
            h = d.expect(lambda e: e["event"] == "history" and e["target"] == carol, what="carol's history")
            self.assertEqual("psst, just you", h["lines"][-1]["text"])
            self.assertEqual(h["lines"][-1]["time"], h["marker"])     # read here, read there
            d.cmd(cmd="close", network="testa", nick=carol)
            time.sleep(0.3)
        finally:
            d.stop()

        # Closed stays closed until carol writes again
        d = Chatd(self.net, self.home, self.networks)
        try:
            d.expect(lambda e: e["event"] == "history" and e["target"] == "#lobby", 30, "history")
            time.sleep(0.5)
            self.assertNotIn(("conversation", carol), [(e["event"], e.get("nick")) for e in d.seen])
        finally:
            d.stop()

    def fresh(self, who):
        """A new person: a soju user of their own (no networks yet) and a home of their own."""
        user = self.net.add_user(rnd(who))
        return os.path.join(self.tmp, user), {"CHAT_USER": user}

    def test_reserve_a_name_without_commands(self):
        """#5158: a new user joins, is offered the reservation, gives an e-mail and the code mailed to it, and is
        logged in on the next connection by soju itself; NickServ and the password never reach the window."""
        import re
        home, env = self.fresh("res")
        nick, email = rnd("res"), rnd("mail") + "@example.test"
        d = Chatd(self.net, home, self.networks, env)
        everything = []
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=nick, picks=[{"network": "testa", "name": "#lobby"}])
            got = d.expect(lambda e: e["event"] == "reserve" and e["state"] == "offer", 30, "the offer")
            self.assertEqual(("testa", "code", nick), (got["network"], got["how"], got["nick"]))
            self.assertIn("hides this computer's address", got["why"])

            d.cmd(cmd="reserve", network="testa", value="not an address")
            self.assertIn("e-mail", d.expect(lambda e: e["event"] == "failed", what="a bad address")["why"])
            d.cmd(cmd="reserve", network="testa", value=email)
            d.cmd(cmd="reserve", network="testa", value=email)      # pressed twice: one REGISTER, one password
            got = d.expect(lambda e: e["event"] == "reserve" and e["state"] == "code", 30, "asked for the code")
            self.assertEqual("", got["error"])
            code = re.search(r"Verification code: (\S+)", self.net.mail.wait(email)).group(1)
            time.sleep(2)
            self.assertEqual(1, len([m for m in self.net.mail.mails if email in m["to"]]))
            self.assertFalse([e for e in d.seen if e["event"] == "reserve" and e["error"]])

            d.cmd(cmd="code", network="testa", value="wrong" + code)
            got = d.expect(lambda e: e["event"] == "reserve" and e["state"] == "code" and e["error"], 30, "a wrong code")
            self.assertNotIn("/", got["error"])
            d.cmd(cmd="code", network="testa", value=code)
            d.expect(lambda e: e["event"] == "reserve" and e["state"] == "done", 30, "reserved")
            d.cmd(cmd="dismiss", network="testa")
            d.expect(lambda e: e["event"] == "reserve" and e["state"] == "", what="the card gone")

            kept = os.path.join(home, "names.json")
            self.assertEqual(0o600, os.stat(kept).st_mode & 0o777)
            with open(kept) as f:
                pw = json.load(f)["testa"]["password"]
            d.cmd(cmd="password", network="testa")
            self.assertEqual(pw, d.expect(lambda e: e["event"] == "password", what="the password, asked")["password"])
            time.sleep(0.5)
        finally:
            d.stop()
            everything = d.seen + list(d.q.queue)
        # Nothing of NickServ's in the window: no conversation, no line, and the password only where it was asked
        told = [json.dumps(e) for e in everything if e["event"] != "password"]
        self.assertFalse([t for t in told if pw in t])
        self.assertFalse([t for t in told if "nickserv" in t.lower()])

        # The next connection: soju logs in with what it kept from the REGISTER, no one types anything
        import ircclient
        b = ircclient.Bouncer(self.net.addr, env["CHAT_USER"], self.net.password)
        netid = next(n["id"] for n in b.networks() if n["name"] == "testa")
        s = ircclient.Session(self.net.addr, env["CHAT_USER"], self.net.password, netid, nick=nick)
        for state in ("false", "true"):
            s.send(f"PRIVMSG BouncerServ :network update -enabled={state}")
            want = "connected" if state == "true" else "disconnected"
            end = time.monotonic() + 15
            while next(n.get("state") for n in b.networks() if n["id"] == netid) != want:
                self.assertLess(time.monotonic(), end, f"testa never {want}")
                time.sleep(0.2)
        s.close()
        b.close()
        d = Chatd(self.net, home, self.networks, env)
        try:
            got = d.expect(lambda e: e["event"] == "account" and e["network"] == "testa", 30, "logged in")
            self.assertEqual(nick, got["account"])
            time.sleep(0.5)
            self.assertNotIn("reserve", [e["event"] for e in d.seen if e.get("state")])   # nothing more to ask
        finally:
            d.stop()

    def test_msg_typed_in_a_channel_goes_to_the_person(self):
        """#5176: /msg name text typed in a channel's field went to the channel as it was. It goes to the person, in
        a conversation of its own; /join joins; a command Chat doesn't know is said and sent nowhere; //x says /x."""
        home, env = self.fresh("msg")
        nick, dave = rnd("msg"), rnd("dave")
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=nick, picks=[{"network": "testa", "name": "#msgs"}])
            d.expect(lambda e: e["event"] == "history" and e["target"] == "#msgs", 30, "joined")
            sock = self.other(dave, "JOIN #msgs")
            d.expect(lambda e: e["event"] == "member" and e["nick"] == dave, what="dave joins")

            d.cmd(cmd="send", network="testa", target="#msgs", text=f"/msg {dave} just for you")
            got = d.expect(lambda e: e["event"] == "conversation" and e["nick"] == dave, what="the conversation")
            self.assertTrue(got["open"])
            got = d.expect(lambda e: e["event"] == "msg" and e["text"] == "just for you", what="the echo")
            self.assertEqual((dave, nick), (got["target"], got["from"]))
            self.assertIn(f"PRIVMSG {dave} :just for you", read_until(sock, "just for you"))

            # The name ends at a line break too (⇧⏎ after it), and what follows is said as it is, not as a command
            d.cmd(cmd="send", network="testa", target="#msgs", text=f"/msg {dave}\n/join #nope")
            got = d.expect(lambda e: e["event"] == "msg" and e["text"] == "/join #nope", what="said, not joined")
            self.assertEqual(dave, got["target"])
            d.cmd(cmd="send", network="testa", target="#msgs", text="/msg bad,name hi")
            self.assertIn("takes a name", d.expect(lambda e: e["event"] == "failed", what="a bad name")["why"])

            d.cmd(cmd="send", network="testa", target="#msgs", text="/frobnicate now")
            self.assertIn("/frobnicate", d.expect(lambda e: e["event"] == "failed", what="unknown command")["why"])
            d.cmd(cmd="send", network="testa", target="#msgs", text="//slash at the start")
            d.expect(lambda e: e["event"] == "msg" and e["text"] == "/slash at the start", what="// said as /")
            d.cmd(cmd="send", network="testa", target="#msgs", text="/join #msgs2")
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == "#msgs2", 15, "/join")
            time.sleep(0.5)
        finally:
            d.stop()
        everything = d.seen + list(d.q.queue)
        # Nothing of the commands reached the channel
        sent = [e["text"] for e in everything if e["event"] == "msg" and e["target"] == "#msgs"]
        self.assertFalse([t for t in sent if "just for you" in t or "frobnicate" in t or "#msgs2" in t])
        self.assertFalse([e for e in everything if e["event"] == "joined" and e["channel"] == "#nope"])
        self.assertFalse([e for e in everything if e["event"] == "conversation" and "," in e["nick"]])

    def test_a_channel_owners_commands(self):
        """#5192: ChanServ told the owner to /MODE #chan -s, and Chat knew only /me, /msg and /join. The first in a
        channel is its operator (Ergo): /mode, /topic, /op, /kick and /quote reach it, a mode set is said in the
        channel, and what the server refuses (not an operator) is said too."""
        home, env = self.fresh("own")
        nick, erin = rnd("own"), rnd("erin")
        ch = "#" + rnd("owned")
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=nick, picks=[{"network": "testa", "name": ch}])
            d.expect(lambda e: e["event"] == "history" and e["target"] == ch, 30, "joined")
            sock = self.other(erin, "JOIN " + ch)
            d.expect(lambda e: e["event"] == "member" and e["nick"] == erin, what="erin joins")

            d.cmd(cmd="send", network="testa", target=ch, text=f"/mode {ch} +s")
            got = d.expect(lambda e: e["event"] == "msg" and e.get("kind") == "note" and e["text"] == "sets +s",
                           what="+s said in the channel")
            self.assertEqual((ch, nick), (got["target"], got["from"]))
            d.cmd(cmd="send", network="testa", target=ch, text="/MODE -s")       # the channel open, as ChanServ says it
            d.expect(lambda e: e["event"] == "msg" and e["text"] == "sets -s", what="-s")

            d.cmd(cmd="send", network="testa", target=ch, text="/topic Owned by a test")
            got = d.expect(lambda e: e["event"] == "topic" and e["channel"] == ch, what="the topic")
            self.assertEqual("Owned by a test", got["topic"])
            d.cmd(cmd="send", network="testa", target=erin, text=f"/topic {ch} From a private one")
            d.expect(lambda e: e["event"] == "topic" and e["topic"] == "From a private one", what="topic by name")

            d.cmd(cmd="send", network="testa", target=ch, text=f"/op {erin}")
            d.expect(lambda e: e["event"] == "msg" and e["text"] == f"sets +o {erin}", what="/op")
            d.cmd(cmd="send", network="testa", target=ch, text=f"/deop {erin}")
            d.expect(lambda e: e["event"] == "msg" and e["text"] == f"sets -o {erin}", what="/deop")
            d.cmd(cmd="send", network="testa", target=ch, text="/quote MODE " + ch + " +m")
            d.expect(lambda e: e["event"] == "msg" and e["text"] == "sets +m", what="/quote")

            # Erin, no longer an operator, can't: the server's word comes back as Chat's
            say(sock, f"MODE {ch} -m")
            self.assertIn("482", read_until(sock, " 482 "))
            d.cmd(cmd="send", network="testa", target=ch, text=f"/kick {erin} bye now")
            d.expect(lambda e: e["event"] == "member" and e["nick"] == erin and e["kind"] == "part", what="kicked")
            self.assertIn(f"KICK {ch} {erin} :bye now", read_until(sock, "bye now"))

            d.cmd(cmd="send", network="testa", target=erin, text="/op someone")
            self.assertIn("Not in a channel", d.expect(lambda e: e["event"] == "failed", what="no channel")["why"])
            d.cmd(cmd="send", network="testa", target=ch, text="/quote MODE " + ch + "\nPRIVMSG " + ch + " :sneaked")
            self.assertIn("one line", d.expect(lambda e: e["event"] == "failed", what="a line break")["why"])

            # A second channel erin made: not its operator, and the server's 482 is said
            ch2 = "#" + rnd("theirs")
            say(sock, "JOIN " + ch2)
            read_until(sock, " 366 ")
            d.cmd(cmd="send", network="testa", target=ch, text="/join " + ch2)
            d.expect(lambda e: e["event"] == "history" and e["target"] == ch2, 15, "joined theirs")
            d.cmd(cmd="send", network="testa", target=ch2, text="/topic mine now")
            got = d.expect(lambda e: e["event"] == "failed", what="482")
            self.assertIn(ch2, got["why"])
            time.sleep(0.5)
        finally:
            d.stop()
        everything = d.seen + list(d.q.queue)
        self.assertFalse([e for e in everything if e["event"] == "msg" and "sneaked" in e["text"]])
        self.assertFalse([e for e in everything if e["event"] == "msg" and e["text"].startswith("/")])

    def test_code_confirmed_by_the_mails_link(self):
        """#5175: the code awaited, but the account was confirmed outside Chat (Libera's mail has a link): Chat
        opened again asks NickServ and says it's done instead of asking for the code again."""
        import re
        home, env = self.fresh("lnk")
        nick, email = rnd("lnk"), rnd("mail") + "@example.test"
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=nick, picks=[{"network": "testa", "name": "#lnk"}])
            d.expect(lambda e: e["event"] == "reserve" and e["state"] == "offer", 30, "the offer")
            d.cmd(cmd="reserve", network="testa", value=email)
            d.expect(lambda e: e["event"] == "reserve" and e["state"] == "code", 30, "asked for the code")
            d.cmd(cmd="dismiss", network="testa")           # Not now: the mail is read elsewhere
            d.expect(lambda e: e["event"] == "reserve" and e["state"] == "", what="the card gone")
        finally:
            d.stop()

        # Chat opened again while the code still waits: asked again
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "reserve" and e["state"] == "code", 30, "the code asked again")
        finally:
            d.stop()

        # The mail's link, opened in a browser: the account is confirmed without Chat
        code = re.search(r"Verification code: (\S+)", self.net.mail.wait(email)).group(1)
        browser = self.other(rnd("web"), f"PRIVMSG NickServ :VERIFY {nick} {code}")
        read_until(browser, "logged in")
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "reserve" and e["state"] == "done", 30, "done, not the code again")
            self.assertFalse([e for e in d.seen if e["event"] == "reserve" and e["state"] == "code"])
        finally:
            d.stop()

    def test_a_taken_name_is_told_and_changed_and_no_reservation_said(self):
        """#5158: someone has the name on TestB already: Chat says so and takes another there, kept for next time;
        TestB can't reserve names, and says so once."""
        home, env = self.fresh("tk")
        nick = rnd("tk")
        holder = testnet.direct(self.net.ports["TestB"], nick)
        self.others.append(holder)
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=nick, picks=[{"network": "testb", "name": "#tk"}])
            got = d.expect(lambda e: e["event"] == "nick" and e["network"] == "testb", 30, "the name told")
            self.assertEqual((True, nick, nick + "_"), (got["taken"], got["wanted"], got["nick"]))
            got = d.expect(lambda e: e["event"] == "reserve" and e["network"] == "testb", what="no reservations")
            self.assertEqual(("none", "none"), (got["state"], got["how"]))
            self.assertIn("can't be reserved", got["why"])

            d.cmd(cmd="rename", network="testb", value="bad name")
            d.expect(lambda e: e["event"] == "failed", what="a bad name")
            other = rnd("tk")
            d.cmd(cmd="rename", network="testb", value=other)
            got = d.expect(lambda e: e["event"] == "nick" and e["nick"] == other, 15, "renamed")
            self.assertFalse(got["taken"])
            d.cmd(cmd="rename", network="testb", value=nick)          # still the other's
            got = d.expect(lambda e: e["event"] == "nick" and e["why"], 15, "taken too")
            self.assertEqual((True, other), (got["taken"], got["nick"]))
            self.assertIn("is taken", got["why"])
            d.cmd(cmd="rename", network="testb", value=other)         # keep the one there
            d.expect(lambda e: e["event"] == "nick" and not e["taken"], 15, "kept")
            d.cmd(cmd="dismiss", network="testb")
            time.sleep(0.5)
        finally:
            d.stop()
        d = Chatd(self.net, home, self.networks, env)
        try:
            got = d.expect(lambda e: e["event"] == "nick" and e["network"] == "testb", 30, "the name again")
            self.assertEqual((other, False), (got["nick"], got["taken"]))
            time.sleep(0.5)
            self.assertFalse([e for e in d.seen if e["event"] == "reserve" and e["state"]])    # said once
        finally:
            d.stop()

    def test_reservation_refused_waits_and_comes_back(self):
        """reserve.py's answers without a network (#5158's review): a refused REGISTER takes its password back from
        names.json and soju; Not now on the code asks for it again the next time; a code is only taken when asked."""
        import reserve
        home = os.path.join(self.tmp, "fake")
        os.makedirs(home)
        sent, told = [], []
        d = type("D", (), {})()
        d.home, d.state, d.lock, d.nick = home, {}, threading.RLock(), "aurora"
        d._save = lambda: None
        sess = type("S", (), {"nick": "aurora", "send": lambda self, line: sent.append(line)})()
        net = type("N", (), {"key": "testa", "d": d, "sess": sess, "info": {"name": "TestA", "reserve": {"how": "code"}},
                             "emit": lambda self, ev, **kw: told.append((ev, kw))})()
        names = reserve.Names(net)
        names.first()
        names.code("abc")                                   # no code asked yet: nothing sent
        self.assertEqual([], sent)
        names.reserve("a@example.test")
        names.reserve("a@example.test")                     # a second press while the first is awaited
        self.assertEqual(1, len([s for s in sent if "REGISTER" in s]))
        names.heard("aurora is already registered.")
        names.pending["last"] -= 10
        names.tick()
        self.assertEqual(("offer", "aurora is already registered."), (names.state["state"], names.state["error"]))
        with open(os.path.join(home, "names.json")) as f:
            self.assertNotIn("testa", json.load(f))
        self.assertIn("PRIVMSG BouncerServ :sasl reset", sent)

        names.reserve("a@example.test")
        names.heard("A passcode has been sent to a@example.test.")
        names.pending["last"] -= 10
        names.tick()
        self.assertEqual("code", names.state["state"])
        names.dismiss()                                     # Not now while the mail is on its way
        self.assertEqual("", told[-1][1]["state"])
        names.burst()                                       # Chat opened again: NickServ asked first (#5175)
        self.assertEqual("PRIVMSG NickServ :INFO aurora", sent[-1])
        self.assertEqual("asking", told[-1][1]["state"])    # not a code field that drops what is typed meanwhile
        names.heard("Information on aurora (account aurora):")
        names.heard("aurora has not completed registration verification")
        names.pending["last"] -= 10
        names.tick()
        self.assertEqual("code", told[-1][1]["state"])
        names.dismiss()
        names.burst()                                       # confirmed by the mail's link meanwhile (Atheme's words)
        names.heard("Information on aurora (account aurora):")
        names.heard("Registered : Dec 14 21:40:02 2026 (12h 3m ago)")
        names.pending["last"] -= 10
        names.tick()
        self.assertEqual("done", told[-1][1]["state"])

        # Never confirmed, and days old: the network dropped it, so the reservation is offered again (#5182's review)
        names._set(**{**names.state, "state": "code", "since": time.time() - 5 * 86400})
        names.burst()
        names.heard("aurora is not registered.")
        names.pending["last"] -= 10
        names.tick()
        self.assertEqual("offer", told[-1][1]["state"])
        self.assertIn("lapsed", told[-1][1]["error"])

    def test_reserved_name_goes_to_the_keyring(self):
        """Jari 15.12.2026: once the name is the user's, its password goes to the login keyring too, under Chat's own
        attributes. A fake secret-tool here: the user's keyring is never reached (#4751)."""
        import reserve
        from unittest import mock
        home = os.path.join(self.tmp, "keys")
        os.makedirs(home)
        tool = os.path.join(home, "secret-tool")
        with open(tool, "w") as f:
            f.write(f"#!/bin/sh\necho \"$@\" > {home}/args\ncat > {home}/stdin\n")
        os.chmod(tool, 0o755)
        told = []
        d = type("D", (), {})()
        d.home, d.state, d.lock, d.nick = home, {}, threading.RLock(), "aurora"
        d._save = lambda: None
        sess = type("S", (), {"nick": "aurora", "send": lambda self, line: None})()
        net = type("N", (), {"key": "testa", "d": d, "sess": sess, "info": {"name": "TestA", "reserve": {"how": "code"}},
                             "emit": lambda self, ev, **kw: told.append((ev, kw))})()
        names = reserve.Names(net)
        names._keep("aurora", "made-up-pw")
        env = {"PATH": home + os.pathsep + os.environ.get("PATH", ""), "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent"}
        with mock.patch.dict(os.environ, env):
            os.environ.pop("CHAT_NO_KEYRING", None)
            names._set(state="done")
            names._to_keyring()
        with open(os.path.join(home, "args")) as f:
            self.assertEqual("store --label=Chat: TestA aurora service nightdrive-chat network testa account aurora", f.read().strip())
        with open(os.path.join(home, "stdin")) as f:
            self.assertEqual("made-up-pw", f.read())
        self.assertEqual("saved", told[-1][1]["keyring"])
        os.unlink(os.path.join(home, "args"))
        names._set(state="seen", keyring="no")              # it didn't go: tried again when Chat opens
        with mock.patch.dict(os.environ, env), mock.patch.object(threading, "Thread") as thread:
            names.burst()
        self.assertEqual(names._to_keyring, thread.call_args.kwargs["target"])
        names.show_password("card")
        self.assertEqual(("password", True), (told[-1][0], told[-1][1]["card"]))

    def test_own_soju_in_its_folder(self):
        """Without --addr chatd keeps a soju of its own: started (no systemd here: the tests have no desktop), an
        account made once and kept 0600, and the same account the next time."""
        from soju_service import Soju
        home = os.path.join(self.tmp, "own")
        soju = Soju(home)
        try:
            user, password = soju.ensure()
            self.assertEqual(0o600, os.stat(soju.account).st_mode & 0o777)
            self.assertEqual(0o700, os.stat(soju.dir).st_mode & 0o777)
            import ircclient
            ircclient.Bouncer(soju.addr, user, password).close()
            self.assertEqual((user, password), Soju(home).ensure())     # running: found, not started again
        finally:
            if soju.proc:
                soju.proc.terminate()
                soju.proc.wait(5)
        self.assertIsNotNone(soju.proc, "started by systemd-run: a test mustn't reach the user's systemd")

    def test_a_refusal_comes_without_a_label(self):
        """Libera's and hackint's servers have no labeled-response, so soju passes their 401 on without the send's
        label: it is told from whatever line brings it (#5149's review)."""
        import ircclient
        import network
        told = []
        net = type("N", (), {"me": "me", "emit": lambda self, ev, **kw: told.append((ev, kw))})()
        t = network.Tracked.__new__(network.Tracked)
        t.net, t.nick, t.isupport, t.joined = net, "me", {}, {}
        t.topics, t.names, t.away, t._names_in = {}, {}, set(), {}
        t._track(ircclient.parse(":irc.test 401 me nobody :No such nick/channel"))
        t._track(ircclient.parse(":irc.test 404 me #quiet :Cannot send to channel (+m)"))
        self.assertIn(("failed", {"target": "nobody", "why": "nobody isn't here, the message wasn't delivered"}), told)
        self.assertIn(("here", {"nick": "nobody", "here": False}), told)
        self.assertIn(("failed", {"target": "#quiet", "why": "Couldn't send to #quiet: Cannot send to channel (+m)"}), told)

    def test_lost_account_file_gets_a_new_password(self):
        from soju_service import Soju
        import ircclient
        home = os.path.join(self.tmp, "lost")
        soju = Soju(home)
        try:
            soju.ensure()
            os.unlink(soju.account)         # stopped halfway once, or removed: the user is in soju.db already
            user, password = Soju(home).ensure()
            ircclient.Bouncer(soju.addr, user, password).close()
        finally:
            if soju.proc:
                soju.proc.terminate()
                soju.proc.wait(5)

    def test_network_that_never_comes_up_is_told_and_tried_again(self):
        nets = os.path.join(self.tmp, "dead.json")
        with open(nets, "w") as f:
            json.dump({"networks": {"dead": {"name": "Dead", "host": "127.0.0.1", "port": 9, "tls": False}}}, f)
        d = Chatd(self.net, os.path.join(self.tmp, "deadhome"), nets, {"CHAT_CONNECT_WAIT": "2"})
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=rnd("me"), picks=[{"network": "dead", "name": "#x"}])
            d.expect(lambda e: e["event"] == "down" and e["network"] == "dead", 20, "down")
            d.cmd(cmd="join", network="dead", name="#y")        # a new try, not a queue no thread reads
            d.expect(lambda e: e["event"] == "down" and e["network"] == "dead", 20, "down again")
        finally:
            d.stop()

    def test_split(self):
        import network
        parts = network.split("word " * 200, 100)
        self.assertTrue(all(len(p.encode()) <= 100 for p in parts))
        self.assertEqual(("word " * 200).split(), " ".join(parts).split())
        self.assertEqual(["äö" * 10], network.split("äö" * 10, 100))


class SlowConnectTest(unittest.TestCase):
    """#5190: a soju that doesn't answer (a Hub out of reach) is said as connecting, turning, after a second; hello
    comes first, so the window shows at once. No soju needed: a socket that takes the connection and says nothing."""

    def test_connecting_is_said(self):
        import socket
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        tmp = tempfile.mkdtemp(prefix="chatd-slow-")
        try:
            with open(os.path.join(tmp, "state.json"), "w") as f:
                json.dump({"nick": "someone"}, f)
            nets = os.path.join(tmp, "networks.json")
            with open(nets, "w") as f:
                json.dump({"networks": {}}, f)
            d = Chatd(types.SimpleNamespace(addr=f"127.0.0.1:{srv.getsockname()[1]}", user="u", password="p"), tmp, nets,
                      {"CHAT_NO_SIGNALS": "1"})
            try:
                start = time.monotonic()
                d.expect(lambda e: e["event"] == "hello", 5, "hello")
                self.assertLess(time.monotonic() - start, 3)
                e = d.expect(lambda e: e["event"] == "status", 5, "connecting")
                self.assertTrue(e.get("busy"))
                self.assertIn("Connecting", e["text"])
            finally:
                d.p.kill()
                d.p.wait(5)
        finally:
            srv.close()
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
