#!/usr/bin/env python3
"""One's own servers (#5200): kept in the folder every computer shares through the Hub (hubconf.py's servers.json),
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
        hubconf.write("servers.json", {"a": {"host": "a"}, "b": "x", "c": {"host": "c", "port": 1}})
        self.assertEqual(["c"], list(hubconf.servers()))
        hubconf.write("servers.json", [])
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

    def test_a_hub_joined_later_is_synced_once_though_the_folder_is_there(self):
        # A server added (or a mute) made the folder before any Hub: the first sync mustn't be skipped (the review's)
        import chatd
        from unittest import mock
        home = os.path.join(self.tmp.name, "home")
        joined = os.path.join(self.tmp.name, "hub.json")
        open(joined, "w").close()
        hubconf.set_servers({"irc.example.org": {"name": "irc.example.org", "host": "irc.example.org", "port": 6697}})
        d = chatd.Chatd(home, {}, addr=None, user=None, password=None)
        with mock.patch.object(chatd, "HUB_JOINED", joined), mock.patch.object(chatd.subprocess, "run") as run:
            d.find_hub()
            d.find_hub()
        self.assertEqual(1, run.call_count)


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

    def test_removed_where_no_thread_is_on_it(self):
        # B adds X and joins while A runs: A has no thread for X, yet its Remove takes X out of soju (the review's)
        home, env = self.fresh("nothread")
        port = self.net.ports["TestB"]
        nick = rnd("nt")
        a = Chatd(self.net, home, self.networks, env)
        b = None
        try:
            a.expect(lambda e: e["event"] == "hello")
            a.cmd(cmd="start", nick=nick, picks=[{"network": "testa", "name": "#" + rnd("a")}])
            a.expect(lambda e: e["event"] == "joined", 30, "joined on testa")
            b = Chatd(self.net, home + "-b", self.networks, env)
            b.expect(lambda e: e["event"] == "hello")
            b.cmd(cmd="start", nick=nick, picks=[])
            b.cmd(cmd="server", value=f"localhost:{port}", tls=False)
            b.expect(lambda e: e["event"] == "server" and e["network"] == "localhost", what="added on B")
            b.cmd(cmd="join", network="localhost", name="#" + rnd("b"))
            b.expect(lambda e: e["event"] == "joined" and e["network"] == "localhost", 30, "joined on B")
            a.cmd(cmd="directory")      # Find a channel opened: A learns of X
            a.expect(lambda e: e["event"] == "networks" and "localhost" in e["networks"], 10, "known on A")
            a.cmd(cmd="unserver", network="localhost")
            a.expect(lambda e: e["event"] == "unserver", 10, "removed on A")
            self.assertNotIn("localhost", self.soju_networks(env["CHAT_USER"]))
        finally:
            a.stop()
            if b:
                b.stop()

    def test_one_soju_has_but_chat_lost_is_kept_again(self):
        # servers.json lost in a sync conflict: soju's record of it brings it back, removable
        home, env = self.fresh("lost")
        port = self.net.ports["TestB"]
        bo = ircclient.Bouncer(self.net.addr, env["CHAT_USER"], self.net.password)
        try:
            bo.add_network(name="lost.example", host="127.0.0.1", port=str(port), tls="0", nickname=rnd("l"))
        finally:
            bo.close()
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=rnd("lost"), picks=[])
            nets = d.expect(lambda e: e["event"] == "networks" and "lost.example" in e["networks"], 30, "adopted")
            self.assertTrue(nets["networks"]["lost.example"]["own"])
            self.assertEqual(port, hubconf.servers(env["CHAT_HUB_DIR"])["lost.example"]["port"])
            d.expect(lambda e: e["event"] == "connected" and e["network"] == "lost.example", 30, "connected")
            d.cmd(cmd="unserver", network="lost.example")
            d.expect(lambda e: e["event"] == "unserver", 10, "removed")
            self.assertNotIn("lost.example", self.soju_networks(env["CHAT_USER"]))
        finally:
            d.stop()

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
