#!/usr/bin/env python3
"""Services' words in Chat (#5193): ChanServ's greeting on a join and SaslServ's login lines don't become
conversations; ChanServ's greeting is a quiet line in its channel; a service the user writes to (/msg ChanServ …)
is a conversation like any, with its answers in it, until it is closed again. network.Network.line without a network,
and /msg ChanServ against chatd_test.py's soju and Ergo (skipped where they aren't built)."""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ircclient  # noqa: E402
import network  # noqa: E402
import chatd_test  # noqa: E402  (as a module: its tests aren't run again here)
from chatd_test import WHY, Chatd, rnd  # noqa: E402

ME = "aurora"


class Sess:
    nick = ME

    def ischannel(self, t):
        return t[:1] in "#&"

    conversation = network.Tracked.conversation


class Net(network.Network):
    def __init__(self, quiet=()):     # no thread, no chatd: only what line() reads
        self.asked = set()
        self.quiet = network.QUIET | set(quiet)
        self.d = type("D", (), {"nick": ME})()


def line(net, raw):
    return net.line(ircclient.parse(raw), Sess())


class ServicesTest(unittest.TestCase):
    def test_unasked_words_are_no_conversation(self):
        net = Net()
        note = line(net, ":ChanServ!s@services NOTICE aurora :[#nightdrive] Welcome, read the topic")
        self.assertEqual((note["target"], note["kind"], note["text"]), ("#nightdrive", "note", "Welcome, read the topic"))
        self.assertIsNone(line(net, ":SaslServ!s@services NOTICE aurora :Last login from: aurora on Dec 15"))
        self.assertIsNone(line(net, ":ChanServ!s@services NOTICE aurora :You are now identified"))
        self.assertIsNone(line(net, ":Global!s@services NOTICE aurora :[Logon News] all is well"))

    def test_quakenet_q_greets_quietly(self):
        # Q's greeting as it came on joining #pulina (15.12.2026, #5221): a line in the channel, not a conversation.
        # Q is QuakeNet's own (networks.json "quiet"): elsewhere a Q is a person
        q = ":Q!TheQBot@CServe.quakenet.org NOTICE aurora :[#pulina] Tervetuloa löpisemään."
        note = line(Net(quiet={"q"}), q)
        self.assertEqual((note["target"], note["kind"]), ("#pulina", "note"))
        self.assertEqual("msg", line(Net(), q)["kind"])

    def test_a_service_written_to_answers_in_its_conversation(self):
        net = Net()
        net.send = network.Network.send.__get__(net)
        net.sess = type("S", (), {"send": lambda self, ln: None})()
        net.send("ChanServ", "REGISTER #mine")
        answer = line(net, ":ChanServ!s@services NOTICE aurora :#mine is now registered to aurora.")
        self.assertEqual((answer["target"], answer["kind"]), ("ChanServ", "msg"))
        greeting = line(net, ":ChanServ!s@services NOTICE aurora :[#nightdrive] Welcome")
        self.assertEqual(greeting["target"], "ChanServ")        # in the conversation now, as the service said it
        net.untalk("ChanServ")
        self.assertEqual(line(net, ":ChanServ!s@services NOTICE aurora :[#x] Hi")["kind"], "note")

    def test_ones_own_line_in_history_makes_it_asked(self):
        net = Net()
        self.assertEqual(line(net, ":ChanServ!s@services NOTICE aurora :[#x] Hi")["kind"], "note")
        line(net, ":aurora!a@h PRIVMSG ChanServ :INFO #x")         # from another device, or in the history
        self.assertEqual(line(net, ":ChanServ!s@services NOTICE aurora :Information on #x")["kind"], "msg")
        self.assertIsNone(line(net, ":SaslServ!s@services NOTICE aurora :Last login"))      # another stays quiet

    def test_people_and_channels_are_untouched(self):
        net = Net()
        self.assertEqual(line(net, ":otso!o@h PRIVMSG aurora :[#x] hi")["target"], "otso")
        self.assertEqual(line(net, ":ChanServ!s@services PRIVMSG #x :op given")["target"], "#x")


@unittest.skipUnless(not WHY, WHY)
class WrittenToTest(unittest.TestCase):
    # chatd_test.py's test net, without its own tests run again here
    setUpClass = classmethod(chatd_test.ChatdTest.setUpClass.__func__)
    tearDownClass = classmethod(chatd_test.ChatdTest.tearDownClass.__func__)
    fresh = chatd_test.ChatdTest.fresh

    def test_a_service_written_to_is_a_conversation(self):
        """/msg ChanServ opens a conversation with its answer in it, and it is there again when Chat opens next."""
        home, env = self.fresh("svc")
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=rnd("svc"), picks=[{"network": "testa", "name": "#svc"}])
            d.expect(lambda e: e["event"] == "history" and e["target"] == "#svc", 30, "joined")
            d.cmd(cmd="send", network="testa", target="#svc", text="/msg ChanServ HELP")
            d.expect(lambda e: e["event"] == "conversation" and e["nick"] == "ChanServ", what="the conversation")
            d.expect(lambda e: e["event"] == "msg" and e["target"] == "ChanServ" and e["from"] == "ChanServ",
                     what="ChanServ's answer")
            time.sleep(0.5)
        finally:
            d.stop()
        d = Chatd(self.net, home, self.networks, env)
        try:        # soju's TARGETS gives the name casefolded
            d.expect(lambda e: e["event"] == "conversation" and e["nick"].lower() == "chanserv", 30, "back after a restart")
            got = d.expect(lambda e: e["event"] == "history" and e["target"].lower() == "chanserv", what="its history")
            self.assertTrue([ln for ln in got["lines"] if ln["from"] == "ChanServ"])
        finally:
            d.stop()


if __name__ == "__main__":
    unittest.main()
