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
        own = {}
        self.assertEqual(("libera", False), servers.add(known, own, "irc.libera.chat", 6697))
        self.assertEqual(("irc.libera.chat", True), servers.add(known, own, "irc.libera.chat", 7000))
        self.assertEqual(("irc.libera.chat-7001", True), servers.add(known, own, "irc.libera.chat", 7001))
        self.assertEqual({"irc.libera.chat", "irc.libera.chat-7001"}, set(own))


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
            self.assertIn("/msg ChanServ REGISTER " + ch, got["text"])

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
