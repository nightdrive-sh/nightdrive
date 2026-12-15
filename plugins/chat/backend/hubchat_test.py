#!/usr/bin/env python3
"""Chat with the Hub's soju (#5164), against testnet.py's soju over TLS as a Hub's is reached: two computers' chatd
(each a home of its own, the same hub.json) see the same channels, history and read marker; one closed while a
mention comes has it when opened again; a mention and a private line notify only without the window's focus, and
not from a muted channel; a computer's own soju, with a name reserved on it, moves to the Hub's and is logged in there,
its channels in the Hub's soju's own list (#5194).

Skips itself where soju or Ergo isn't built (CI): plugins/chat/backend/build-poc.sh builds them.
"""

import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hubconf  # noqa: E402
import ircclient  # noqa: E402
import testnet  # noqa: E402
from chatd_test import Chatd, rnd, say  # noqa: E402
from kept_test import saved_channels  # noqa: E402

WHY = testnet.available()


class HubChatd(Chatd):
    """chatd as a computer joined to the Hub runs it: no soju given, hub.json in its shared folder."""

    def __init__(self, net, home, networks, hubdir):
        # CHAT_ADDR empty: no soju given, as on a computer (the helper's are testnet's own)
        super().__init__(net, home, networks, {"CHAT_ADDR": "", "CHAT_HUB_DIR": hubdir, "SSL_CERT_FILE": net.cert,
                                               "CHAT_NO_SIGNALS": "1"})


@unittest.skipUnless(not WHY, WHY)
class HubChatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net = testnet.TestNet().start()
        os.environ["SSL_CERT_FILE"] = cls.net.cert        # the test's own look at the Hub's soju trusts it too
        cls.tmp = tempfile.mkdtemp(prefix="hubchat-test-")
        cls.networks = os.path.join(cls.tmp, "networks.json")
        nets = {k.lower(): {"name": k, "host": "127.0.0.1", "port": p, "tls": False, "address": "shown"}
                for k, p in cls.net.ports.items()}
        nets["testa"]["reserve"] = {"how": "code", "verify": "VERIFY {account} {code}", "hides": True}
        nets["testb"]["reserve"] = {"how": "none"}
        with open(cls.networks, "w") as f:
            json.dump({"networks": nets, "suggested": []}, f)
        cls.others = []

    @classmethod
    def tearDownClass(cls):
        for s in cls.others:
            s.close()
        cls.net.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def hub(self, name, user):
        """A Hub's chat folder with its soju's hub.json, as `hub setup … chat on` leaves it on every computer."""
        d = os.path.join(self.tmp, name)
        hubconf.write("hub.json", {"host": "localhost", "port": self.net.tls_port, "user": user,
                                   "password": self.net.password}, d)
        return d

    def other(self, nick, *lines):
        s = testnet.direct(self.net.ports["TestA"], nick)
        self.others.append(s)
        for ln in lines:
            say(s, ln)
        return s

    def test_two_computers_share_channels_history_marker(self):
        hubdir = self.hub("hub-two", self.net.add_user(rnd("two")))
        nick, bob = rnd("me"), rnd("bob")
        a = HubChatd(self.net, os.path.join(self.tmp, "a"), self.networks, hubdir)
        b = None
        try:
            a.expect(lambda e: e["event"] == "hello")
            a.cmd(cmd="start", nick=nick, picks=[{"network": "testa", "name": "#lobby"}])
            a.expect(lambda e: e["event"] == "joined" and e["channel"] == "#lobby", 30, "A joined")
            s = self.other(bob, "JOIN #lobby", "PRIVMSG #lobby :before the second computer")
            a.expect(lambda e: e["event"] == "msg" and e["text"] == "before the second computer", what="A's line")

            # The second computer: the same nickname given, nothing joined, and it has the channel and its history
            b = HubChatd(self.net, os.path.join(self.tmp, "b"), self.networks, hubdir)
            b.expect(lambda e: e["event"] == "hello")
            b.cmd(cmd="start", nick=nick, picks=[])
            got = b.expect(lambda e: e["event"] == "history" and e["target"] == "#lobby", 30, "B's history")
            self.assertIn("before the second computer", [ln["text"] for ln in got["lines"]])
            stamp = got["lines"][-1]["time"]

            # Read on A: B's marker moves
            a.cmd(cmd="seen", network="testa", target="#lobby", time=stamp)
            got = b.expect(lambda e: e["event"] == "marker" and e["target"] == "#lobby", 15, "B's marker")
            self.assertEqual(stamp, got["time"])

            # Not focused: a mention notifies on both; B focused: only A's
            b.cmd(cmd="focus", on=True)
            time.sleep(0.3)
            say(s, f"PRIVMSG #lobby :{nick}: are you there?")
            got = a.expect(lambda e: e["event"] == "notify", 15, "A's notification")
            self.assertEqual(("mention", "#lobby", bob, f"{nick}: are you there?"),
                             (got["kind"], got["where"], got["from"], got["text"]))
            b.expect(lambda e: e["event"] == "msg" and "are you there" in e["text"], what="B's line")
            time.sleep(0.5)
            self.assertFalse([e for e in b.seen + list(b.q.queue) if e["event"] == "notify"])

            # A private line notifies under the person; a muted channel doesn't, on any computer
            say(s, f"PRIVMSG {nick} :just you")
            got = a.expect(lambda e: e["event"] == "notify" and e["kind"] == "message", 15, "a private line")
            self.assertEqual((bob, bob), (got["where"], got["from"]))
            a.cmd(cmd="mute", network="testa", target="#lobby", on=True)
            self.assertEqual(["testa/#lobby"], a.expect(lambda e: e["event"] == "muted" and e["keys"], what="muted")["keys"])
            say(s, f"PRIVMSG #lobby :{nick} once more")
            a.expect(lambda e: e["event"] == "msg" and "once more" in e["text"], what="the muted line")
            time.sleep(0.5)
            self.assertFalse([e for e in a.seen + list(a.q.queue) if e["event"] == "notify" and "once more" in e["text"]])

            # A closed; a mention meanwhile is there when it opens again
            a.stop()
            say(s, f"PRIVMSG #lobby :{nick}: while you were away")
            b.expect(lambda e: e["event"] == "msg" and "while you were away" in e["text"], what="B sees it")
            a = HubChatd(self.net, os.path.join(self.tmp, "a"), self.networks, hubdir)
            got = a.expect(lambda e: e["event"] == "history" and e["target"] == "#lobby", 30, "A's history again")
            self.assertIn(f"{nick}: while you were away", [ln["text"] for ln in got["lines"]])
            self.assertEqual(stamp, got["marker"])
        finally:
            a.stop()
            if b:
                b.stop()

    def test_own_soju_moves_to_the_hub_with_its_reserved_name(self):
        home = os.path.join(self.tmp, "mover")
        nohub = os.path.join(self.tmp, "nohub")
        os.makedirs(nohub)
        nick, email = rnd("mv"), rnd("mail") + "@example.test"
        d = HubChatd(self.net, home, self.networks, nohub)     # no hub.json: its own soju, in its home
        from soju_service import Soju
        local = Soju(home)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=nick, picks=[{"network": "testa", "name": "#lobby"}])
            d.expect(lambda e: e["event"] == "reserve" and e["state"] == "offer", 30, "the offer")
            d.cmd(cmd="reserve", network="testa", value=email)
            d.expect(lambda e: e["event"] == "reserve" and e["state"] == "code", 30, "asked for the code")
            code = re.search(r"Verification code: (\S+)", self.net.mail.wait(email)).group(1)
            d.cmd(cmd="code", network="testa", value=code)
            d.expect(lambda e: e["event"] == "reserve" and e["state"] == "done", 30, "reserved")
            d.cmd(cmd="join", network="testa", name="#moving")
            d.expect(lambda e: e["event"] == "joined" and e["channel"] == "#moving", 30, "joined #moving")
            d.stop()
            self.assertTrue(local.answering(), "its own soju stays up with the window closed")

            # The Hub's soju turned on: the next start moves everything there, without a word asked
            hubdir = self.hub("hub-move", self.net.add_user(rnd("mover")))
            d = HubChatd(self.net, home, self.networks, hubdir)
            d.expect(lambda e: e["event"] == "status" and e["text"].startswith("Your channels are on the Hub"), 60,
                     "moved")
            joined = set()
            while joined != {"#lobby", "#moving"}:
                joined.add(d.expect(lambda e: e["event"] == "joined", 30, "the channels on the Hub")["channel"])
            got = d.expect(lambda e: e["event"] == "account" and e["network"] == "testa", 30, "logged in on the Hub")
            self.assertEqual(nick, got["account"])
            self.assertFalse(local.answering(), "its own soju stopped")
            self.assertFalse(__import__("move").needed(home))
            # It really is the Hub's: the Hub's user has the network, logged in with the reserved name's password
            hub = hubconf.hub(hubdir)
            b = ircclient.Bouncer(hubconf.addr(hub), hub["user"], hub["password"])
            self.assertEqual(["testa"], [n["name"] for n in b.networks()])
            b.close()
            # and its own list of channels, the one it joins again by itself with every Chat closed (#5194). TestA is
            # Ergo with multiclient: the Hub's login lands on the channels the local soju is on, and only a JOIN sent
            # all the same puts them on that list
            self.assertEqual({("#lobby", "testa"): "joined", ("#moving", "testa"): "joined"},
                             saved_channels(hubconf.addr(hub), hub["user"], hub["password"]))
            d.stop()
            self.assertEqual({("#lobby", "testa"): "joined", ("#moving", "testa"): "joined"},
                             saved_channels(hubconf.addr(hub), hub["user"], hub["password"]), "kept with Chat closed")
        finally:
            d.stop()
            local.stop()


if __name__ == "__main__":
    unittest.main()
