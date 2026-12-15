#!/usr/bin/env python3
"""One's own servers (#5200): kept in the folder every computer shares through the Hub (hubconf.py's settings.json),
moved there from #5197's state.json, removed with ⋯ › Remove (unserver) from every computer and from soju, and gone by
themselves when the first connection never comes up. The two computers are two homes on one soju user and one shared
folder, against testnet.py's soju and Ergo as chatd_test.py runs them (skipped where they aren't built).

    .github/ci/check.py --test plugins/chat/backend/ownservers_test.py
"""
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hubconf  # noqa: E402
import ircclient  # noqa: E402
import testnet  # noqa: E402
from chatd_test import WHY, Base, Chatd, rnd  # noqa: E402


class Shared(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.hub = os.path.join(self.tmp.name, "hub")
        os.environ["CHAT_HUB_DIR"] = self.hub

    def tearDown(self):
        os.environ.pop("CHAT_HUB_DIR", None)
        self.tmp.cleanup()

    def test_kept_beside_muted(self):
        hubconf.set_muted("libera/#x", True)
        got = hubconf.set_servers({"irc.example.org": {"name": "irc.example.org", "host": "irc.example.org",
                                                       "port": 6697, "tls": True}})
        self.assertTrue(got["irc.example.org"]["own"])
        self.assertEqual({"libera/#x"}, hubconf.muted())
        self.assertEqual({}, hubconf.set_servers({"irc.example.org": None}))
        self.assertEqual({"libera/#x"}, hubconf.muted())

    def test_a_broken_entry_is_left_out(self):
        hubconf.write("settings.json", {"servers": {"a": {"host": "a"}, "b": "x", "c": {"host": "c", "port": 1}}})
        self.assertEqual(["c"], list(hubconf.servers()))
        hubconf.write("settings.json", {"servers": []})
        self.assertEqual({}, hubconf.servers())

    def test_moved_from_this_computers_state(self):
        import chatd
        home = os.path.join(self.tmp.name, "home")
        os.makedirs(home)
        old = {"irc.example.org": {"name": "irc.example.org", "host": "irc.example.org", "port": 6697, "tls": True,
                                   "address": "shown", "reserve": {"how": "unknown"}, "own": True}}
        with open(os.path.join(home, "state.json"), "w") as f:
            json.dump({"nick": "me", "closed": {}, "servers": old}, f)
        known = {"libera": {"name": "Libera", "host": "irc.libera.chat", "port": 6697}}
        chatd.Chatd(home, known, addr="unix:/nonexistent", user="u", password="p")
        self.assertEqual(old, hubconf.servers())
        self.assertIn("irc.example.org", known)
        with open(os.path.join(home, "state.json")) as f:
            self.assertNotIn("servers", json.load(f))


@unittest.skipUnless(not WHY, WHY)
class Computers(Base):
    def soju_networks(self, user):
        b = ircclient.Bouncer(self.net.addr, user, self.net.password)
        try:
            return {n.get("name") for n in b.networks()}
        finally:
            b.close()

    def test_shared_and_removed_everywhere(self):
        home, env = self.fresh("two")
        port = self.net.ports["TestB"]
        nick, ch = rnd("two"), "#" + rnd("own")
        a = Chatd(self.net, home, self.networks, env)
        b = None
        try:
            a.expect(lambda e: e["event"] == "hello")
            a.cmd(cmd="start", nick=nick, picks=[])
            a.cmd(cmd="server", value=f"localhost:{port}", tls=False)
            a.expect(lambda e: e["event"] == "server" and e["network"] == "localhost", what="added")
            a.cmd(cmd="join", network="localhost", name=ch)
            a.expect(lambda e: e["event"] == "joined" and e["network"] == "localhost", 30, "joined")

            # The other computer: the same soju and shared folder, a home of its own. It knows the server by name
            b = Chatd(self.net, home + "-b", self.networks, env)
            hello = b.expect(lambda e: e["event"] == "hello")
            self.assertEqual("localhost", hello["networks"]["localhost"]["name"])
            self.assertTrue(hello["networks"]["localhost"]["own"])
            b.cmd(cmd="start", nick=nick, picks=[])
            b.expect(lambda e: e["event"] == "joined" and e["network"] == "localhost", 30, "joined on the other")

            a.cmd(cmd="unserver", network="testb")
            self.assertIn("isn't a server you added", a.expect(lambda e: e["event"] == "failed", what="not own")["why"])
            a.cmd(cmd="unserver", network="localhost")
            self.assertEqual("", a.expect(lambda e: e["event"] == "unserver", what="removed")["why"])
            a.expect(lambda e: e["event"] == "networks" and "localhost" not in e["networks"], what="networks without it")
            self.assertEqual({}, hubconf.servers(env["CHAT_HUB_DIR"]))
            for _ in range(40):         # soju's DELNETWORK, on the network's own thread
                if "localhost" not in self.soju_networks(env["CHAT_USER"]):
                    break
                time.sleep(0.25)
            self.assertNotIn("localhost", self.soju_networks(env["CHAT_USER"]))

            # The other computer's connection there ends, and its channels go, rather than binding for ever
            down = b.expect(lambda e: e["event"] == "down" and e["network"] == "localhost", 30, "down on the other")
            self.assertIn("another computer", down["why"])
            b.cmd(cmd="directory")
            b.expect(lambda e: e["event"] == "networks" and "localhost" not in e["networks"], 10, "networks on the other")
        finally:
            a.stop()
            if b:
                b.stop()

    def test_one_that_never_comes_up_goes(self):
        home, env = self.fresh("dead")
        dead = testnet._free_port()         # nothing listens there
        d = Chatd(self.net, home, self.networks, {**env, "CHAT_CONNECT_WAIT": "3"})
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=rnd("dead"), picks=[])
            d.cmd(cmd="server", value=f"localhost:{dead}", tls=False)
            d.expect(lambda e: e["event"] == "server" and e["network"] == "localhost", what="added")
            d.cmd(cmd="join", network="localhost", name="#x")
            gone = d.expect(lambda e: e["event"] == "unserver", 30, "removed by itself")
            self.assertIn("didn't answer", gone["why"])
            down = d.expect(lambda e: e["event"] == "down" and e["network"] == "localhost", 10, "down")
            self.assertIn("no longer among your servers", down["why"])
            self.assertEqual({}, hubconf.servers(env["CHAT_HUB_DIR"]))
            self.assertNotIn("localhost", self.soju_networks(env["CHAT_USER"]))
        finally:
            d.stop()


if __name__ == "__main__":
    unittest.main()
