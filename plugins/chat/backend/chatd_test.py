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
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import testnet  # noqa: E402

WHY = testnet.available()


def say(sock, line):
    sock.sendall(line.encode() + b"\r\n")


def rnd(prefix):
    return prefix + "".join(random.choice(string.ascii_lowercase) for _ in range(5))


class Chatd:
    """chatd.py in a process of its own, as the window runs it."""

    def __init__(self, net, home, networks, extra=None):
        env = {**os.environ, **(extra or {}), "CHAT_ADDR": net.addr, "CHAT_USER": net.user, "CHAT_PASSWORD": net.password}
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


if __name__ == "__main__":
    unittest.main()
