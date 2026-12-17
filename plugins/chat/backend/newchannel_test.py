#!/usr/bin/env python3
"""Find a channel's join or start (#5197): a name no one is in joined, and so made, with the quiet line that says it
is one's own; a server of one's own typed in Other networks (servers.py), a channel joined there, and the server back at
the next start. Against testnet.py's soju and Ergo, as chatd_test.py runs them (skipped where they aren't built).

    .github/ci/check.py --test plugins/chat/backend/newchannel_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ircclient  # noqa: E402
import network  # noqa: E402
import servers  # noqa: E402
from chatd_test import WHY, Base, Chatd, rnd  # noqa: E402


class Parse(unittest.TestCase):
    def test_host_and_port(self):
        self.assertEqual(("irc.example.org", 6697), servers.parse(" irc.Example.org "))
        self.assertEqual(("irc.example.org", 7000), servers.parse("ircs://irc.example.org:7000/"))
        for bad in ("", "irc example.org", "irc.example.org:none", "irc.example.org:70000", "-x.org", "a/b"):
            with self.assertRaises(ValueError, msg=bad):
                servers.parse(bad)

    def test_a_known_one_keeps_its_key(self):
        known = {"libera": {"name": "Libera", "host": "irc.libera.chat", "port": 6697}}
        self.assertEqual(("libera", None), servers.add(known, "irc.libera.chat", 6697))
        key, new = servers.add(known, "irc.libera.chat", 7000)
        self.assertEqual("irc.libera.chat", key)
        self.assertEqual(7000, new["port"])
        known[key] = new
        self.assertEqual("irc.libera.chat-7001", servers.add(known, "irc.libera.chat", 7001)[0])
        self.assertEqual(("irc.libera.chat", None), servers.add(known, "irc.libera.chat", 7000))


class NewLine(unittest.TestCase):
    def names(self, line, info):
        """A NAMES reply for a channel the window joined, as Tracked reads it: the quiet lines it says."""
        told = []
        net = type("N", (), {"me": "me", "info": info, "emit": lambda self, ev, **kw: told.append((ev, kw))})()
        t = network.Tracked.__new__(network.Tracked)
        t.net, t.nick, t.isupport, t.joined = net, "me", {}, {}
        t.topics, t.names, t.away, t._names_in, t.asked_join, t.opped = {}, {}, set(), {}, {"#x"}, set()
        t.ops, t._ops_in, t.voices, t._voices_in, t.modes = {}, {}, {}, {}, {}
        t._track(ircclient.parse(":irc.test 353 me = #x :" + line))
        t._track(ircclient.parse(":irc.test 366 me #x :End of /NAMES list."))
        return [kw["text"] for ev, kw in told if ev == "msg"]

    def test_only_with_ones_own_op(self):
        # Libera: an empty channel someone else registered can be joined, but not as its operator (the review's)
        self.assertEqual([], self.names("me", {"name": "Libera"}))
        self.assertEqual([], self.names("@me @other", {"name": "Libera"}))
        libera = {"name": "Libera", "register": "/msg ChanServ REGISTER {channel}"}
        self.assertEqual(["A new channel: you're its operator. To keep it yours, register it: /msg ChanServ REGISTER #x"],
                         self.names("@me", libera))
        self.assertIn("Nothing on IRCnet keeps it", self.names("@+me", {"name": "IRCnet", "register": "none"})[0])
        self.assertIn("if it has one", self.names("@me", {"name": "own"})[0])


@unittest.skipUnless(not WHY, WHY)
class NewChannel(Base):
    def test_a_name_no_one_is_in_is_made_and_said(self):
        home, env = self.fresh("new")
        ch = "#" + rnd("made")
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=rnd("new"), picks=[])
            d.cmd(cmd="join", network="testa", name=ch)
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == ch, 30, "joined")
            got = d.expect(lambda e: e["event"] == "msg" and e.get("kind") == "note" and e["target"] == ch, what="new")
            self.assertEqual("", got["from"])
            self.assertIn("you're its operator", got["text"])
            self.assertIn("if it has one", got["text"])        # testa has no register line

            # One with someone in it already isn't new: no such line
            busy = "#" + rnd("busy")
            self.other(rnd("zed"), "JOIN " + busy)
            d.cmd(cmd="join", network="testa", name=busy)
            d.expect(lambda e: e["event"] == "names" and e["channel"] == busy, 15, "names")
            d.cmd(cmd="join", network="testa", name="#" + rnd("after"))     # its note comes after busy's would
            d.expect(lambda e: e["event"] == "msg" and e.get("kind") == "note" and e["target"] != ch, what="after's")
            self.assertFalse([e for e in d.seen + list(d.q.queue) if e["event"] == "msg" and e["target"] == busy])
        finally:
            d.stop()

    def test_a_server_of_ones_own(self):
        home, env = self.fresh("srv")
        port = self.net.ports["TestB"]
        ch = "#" + rnd("own")
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=rnd("srv"), picks=[])
            d.cmd(cmd="server", value="localhost:bad")
            self.assertIn("isn't a port", d.expect(lambda e: e["event"] == "failed", what="bad port")["why"])
            # TestB by its address: Chat knows it already, so it is TestB
            d.cmd(cmd="server", value=f"127.0.0.1:{port}")
            self.assertEqual("testb", d.expect(lambda e: e["event"] == "server", what="known")["network"])
            # localhost is a server Chat doesn't know: added (Ergo here is plain, a test's tls false)
            d.cmd(cmd="server", value=f"localhost:{port}", tls=False)
            nets = d.expect(lambda e: e["event"] == "networks", what="networks")["networks"]
            self.assertEqual({"name": "localhost", "address": "shown", "about": "", "own": True}, nets["localhost"])
            self.assertEqual("localhost", d.expect(lambda e: e["event"] == "server", what="added")["network"])
            d.expect(lambda e: e["event"] == "directory", 30, "its channels listed at once")
            d.cmd(cmd="join", network="localhost", name=ch)
            d.expect(lambda e: e["event"] == "joined" and e["network"] == "localhost" and e["channel"] == ch, 30,
                     "joined on one's own")
        finally:
            d.stop()

        d = Chatd(self.net, home, self.networks, env)
        try:
            hello = d.expect(lambda e: e["event"] == "hello")
            self.assertTrue(hello["networks"]["localhost"]["own"])
            d.expect(lambda e: e["event"] == "joined" and e["network"] == "localhost" and e["channel"] == ch, 30,
                     "back after a start")
        finally:
            d.stop()


if __name__ == "__main__":
    unittest.main()
