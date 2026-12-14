#!/usr/bin/env python3
"""ircclient against a real soju in front of two Ergo test networks (testnet.py), all on loopback (#5148).

Skips itself where soju or Ergo isn't built (CI): plugins/chat/backend/build-poc.sh builds them.
"""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ircclient  # noqa: E402
import testnet  # noqa: E402

WHY = testnet.available()


def say(sock, line):
    sock.sendall(line.encode() + b"\r\n")


@unittest.skipUnless(not WHY, WHY)
class ChatBackendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.net = testnet.TestNet().start()
        b = ircclient.Bouncer(cls.net.addr, cls.net.user, cls.net.password)
        cls.ids = {name: b.add_network(**cls.net.network(name), nickname="tester") for name in ("TestA", "TestB")}
        end = time.monotonic() + 10
        while time.monotonic() < end:
            if all(n.get("state") == "connected" for n in b.networks()):
                break
            time.sleep(0.1)
        cls.bouncer = b
        cls.a = cls.session("TestA")
        cls.b = cls.session("TestB")
        # someone else on network A, straight to the server: the other side of a channel and a conversation
        cls.bob = testnet.direct(cls.net.ports["TestA"], "bob")
        say(cls.bob, "JOIN #lobby")
        cls.a.join("#lobby")
        cls.b.join("#elsewhere")

    @classmethod
    def tearDownClass(cls):
        for c in (cls.a, cls.b, cls.bouncer):
            c.close()
        cls.bob.close()
        cls.net.stop()

    @classmethod
    def session(cls, name):
        return ircclient.Session(cls.net.addr, cls.net.user, cls.net.password, cls.ids[name])

    def wait_for(self, sess, pred, timeout=5):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            got = [m for m in sess.messages(0.2) if pred(m)]
            if got:
                return got
        self.fail("no such message came")

    def history_with(self, sess, target, text, timeout=3):
        """The history's texts once text is in it: soju stores a message after it has passed it on, so the echo
        of one's own comes a moment before the history has it (the app shows the echo, not a reread history)."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            texts = [m["text"] for m in sess.history(target)]
            if text in texts:
                return texts
            time.sleep(0.05)
        self.fail(f"{text!r} not in {target}'s history: {texts}")

    def test_two_networks_over_one_bouncer(self):
        nets = {n["name"]: n for n in self.bouncer.networks()}
        self.assertEqual({"TestA", "TestB"}, set(nets))
        self.assertEqual("connected", nets["TestA"]["state"])
        self.assertEqual(["#lobby"], self.a.channels())
        self.assertEqual(["#elsewhere"], self.b.channels())

    def test_channel_message_both_ways_and_history(self):
        say(self.bob, "PRIVMSG #lobby :hello lobby")
        self.wait_for(self.a, lambda m: m["text"] == "hello lobby")
        sent = self.a.send_message("#lobby", "hi bob")
        self.assertTrue(sent["id"] and sent["time"], sent)
        texts = self.history_with(self.a, "#lobby", "hi bob")
        self.assertLess(texts.index("hello lobby"), texts.index("hi bob"))

    def test_private_conversation_shows_as_a_person(self):
        say(self.bob, "PRIVMSG tester :just you and me")
        self.wait_for(self.a, lambda m: m["text"] == "just you and me")
        self.assertIn("bob", [t["target"] for t in self.a.people()])
        self.assertEqual("just you and me", self.history_with(self.a, "bob", "just you and me")[-1])
        self.assertNotIn("bob", [t["target"] for t in self.b.people()])     # it was on network A

    def test_message_to_someone_not_there_says_so(self):
        with self.assertRaises(ircclient.IRCError) as e:
            self.a.send_message("nobodyhere", "are you there")
        self.assertTrue(str(e.exception).startswith("401"), e.exception)

    def test_history_kept_while_no_client_is_connected(self):
        type(self).a.close()        # the only client bound to TestA: soju alone is on the network now
        say(self.bob, "PRIVMSG #lobby :said while you were away")
        time.sleep(0.5)
        type(self).a = self.session("TestA")
        self.history_with(self.a, "#lobby", "said while you were away")
        self.assertEqual(["#lobby"], self.a.channels())

    def test_own_send_not_confused_with_another_device(self):
        other = self.session("TestA")       # the same account on another device
        try:
            other.send("PRIVMSG #lobby :from the phone")
            sent = self.a.send_message("#lobby", "from the desk")
            self.assertEqual("from the desk", sent["text"])
            self.assertIn("from the phone", [m["text"] for m in self.wait_for(
                self.a, lambda m: m["text"] == "from the phone")])
        finally:
            other.close()

    def test_channels_follow_another_client(self):
        other = self.session("TestA")
        try:
            other.join("#side")
            self.a.messages(0.5)
            self.assertIn("#side", self.a.channels())
            other.part("#side")
            self.a.messages(0.5)
            self.assertNotIn("#side", self.a.channels())
        finally:
            other.close()

    def test_bad_targets_are_refused_before_sending(self):
        for bad in ("0", "#a,#b", "bob :x", ""):
            with self.assertRaises(ValueError):
                self.a.send_message(bad, "hi")
        with self.assertRaises(ValueError):
            self.a.join("0")
        with self.assertRaises(ValueError):
            self.a.send_message("#lobby", "x" * 600)

    def test_read_marker_is_shared_by_clients(self):
        sent = self.a.send_message("#lobby", "mark me read")
        self.assertEqual(sent["time"], self.a.mark_read("#lobby", sent["time"]))
        s = self.session("TestA")
        try:
            self.assertEqual(sent["time"], s.read_marker("#lobby"))
            self.assertEqual(sent["time"], s.joined["#lobby"])      # and it came with the channel at connect
        finally:
            s.close()

    def test_search(self):
        self.a.send_message("#lobby", "a needle in the haystack")
        say(self.bob, "PRIVMSG tester :another needle here")
        self.wait_for(self.a, lambda m: m["text"] == "another needle here")
        self.history_with(self.a, "#lobby", "a needle in the haystack")
        self.history_with(self.a, "bob", "another needle here")
        found = {m["text"] for m in self.a.search("needle")}
        self.assertEqual({"a needle in the haystack", "another needle here"}, found)
        self.assertEqual(["a needle in the haystack"], [m["text"] for m in self.a.search("needle", "#lobby")])
        self.assertEqual([], self.b.search("needle"))       # another network's history isn't searched

    def test_channel_list(self):
        chans = {c["name"]: c for c in self.a.list_channels()}
        self.assertEqual(2, chans["#lobby"]["users"])
        self.assertNotIn("#elsewhere", chans)

    def test_directory_straight_from_the_network(self):
        chans, notes = ircclient.list_direct("127.0.0.1", self.net.ports["TestA"], tls=False)
        self.assertIn("#lobby", [c["name"] for c in chans])
        self.assertEqual(chans, sorted(chans, key=lambda c: -c["users"]))


if __name__ == "__main__":
    unittest.main()
