#!/usr/bin/env python3
"""The channels soju keeps (#5194): BouncerServ's `channel status` lists what it joins again by itself and stays on
with every Chat closed, the Hub's whole point. A channel chatd joins is there whichever way Chat closes (its stdin
ending, or killed with the window); only leaving it takes it off. hubchat_test.py checks a move to the Hub the same
way, with saved_channels from here.

Skips itself where soju or Ergo isn't built (CI): plugins/chat/backend/build-poc.sh builds them.
"""

import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ircclient  # noqa: E402
import testnet  # noqa: E402
from chatd_test import Chatd, rnd  # noqa: E402

WHY = testnet.available()


def saved_channels(addr, user, password):
    """{(channel, network): status} from BouncerServ's `channel status` on a connection bound to no network (bound to
    one, it lists only that network's): the channels in soju's database."""
    b = ircclient.Bouncer(addr, user, password)
    try:
        b.send("PRIVMSG BouncerServ :channel status")
        lines = [m.params[-1] for m in b.sync() if m.command in ("PRIVMSG", "NOTICE") and m.nick.lower() == "bouncerserv"]
    finally:
        b.close()
    out = {}
    for ln in lines:
        name, _, status = ln.partition(" [")     # "#lobby/testa [joined]"; "No channel configured." when none
        if "/" in name:
            ch, _, net = name.rpartition("/")
            out[(ch, net)] = status.rstrip("]")
    return out


@unittest.skipUnless(not WHY, WHY)
class KeptChannelsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net = testnet.TestNet().start()
        cls.tmp = tempfile.mkdtemp(prefix="kept-test-")
        cls.networks = os.path.join(cls.tmp, "networks.json")
        nets = {k.lower(): {"name": k, "host": "127.0.0.1", "port": p, "tls": False, "address": "shown"}
                for k, p in cls.net.ports.items()}
        nets["testb"]["reserve"] = {"how": "none"}      # no reservation offered: nothing but the channels
        with open(cls.networks, "w") as f:
            json.dump({"networks": nets, "suggested": []}, f)

    @classmethod
    def tearDownClass(cls):
        cls.net.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def saved(self):
        return saved_channels(self.net.addr, self.user, self.net.password)

    def test_channels_stay_in_soju_with_chat_closed(self):
        self.user = self.net.add_user(rnd("keep"))
        home, env = os.path.join(self.tmp, self.user), {"CHAT_USER": self.user}
        both = {("#kept", "testb"): "joined", ("#leaving", "testb"): "joined"}
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=rnd("me"), picks=[{"network": "testb", "name": "#kept"}])
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == "#kept", 30, "joined #kept")
            d.cmd(cmd="join", network="testb", name="#leaving")
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == "#leaving", 30, "joined #leaving")
            self.assertEqual(both, self.saved())
        finally:
            d.stop()        # stdin closed: the window's end gone
        self.assertEqual(both, self.saved(), "kept with Chat closed")

        d = Chatd(self.net, home, self.networks, env)
        try:
            got = set()
            while got != {"#kept", "#leaving"}:
                got.add(d.expect(lambda e: e["event"] == "joined", 30, "joined again")["channel"])
        finally:
            d.p.kill()      # killed, not a word to soju: a window gone with Qt.quit (#5190)
            d.p.wait(10)
        self.assertEqual(both, self.saved(), "kept with Chat killed")

        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == "#leaving", 30, "joined again")
            d.cmd(cmd="part", network="testb", name="#leaving")      # the sidebar's Leave (d)
            d.expect(lambda e: e["event"] == "parted" and e["channel"] == "#leaving", 30, "left #leaving")
            self.assertEqual({("#kept", "testb"): "joined"}, self.saved())
        finally:
            d.stop()


if __name__ == "__main__":
    unittest.main()
