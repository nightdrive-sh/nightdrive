#!/usr/bin/env python3
"""A channel's operators for the people panel's Ops (#5202, ops.py): NAMES's marks, MODE +o / -o read as the server's
ISUPPORT says, and the names event that carries them.

    .github/ci/check.py --test plugins/chat/backend/ops_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ircclient  # noqa: E402
import network  # noqa: E402
import ops  # noqa: E402


class Marks(unittest.TestCase):
    def test_names_entries(self):
        self.assertEqual(("otso", True), ops.split_name("@otso", {}))
        self.assertEqual(("otso", True), ops.split_name("~+otso", {}))
        self.assertEqual(("otso", False), ops.split_name("+otso", {}))
        self.assertEqual(("otso", False), ops.split_name("%otso", {}))
        self.assertEqual(("otso", True), ops.split_name("@otso!o@example.org", {}))
        self.assertEqual(("otso", False), ops.split_name("otso", {}))

    def test_a_server_with_fewer_marks(self):
        # IRCnet: PREFIX=(ov)@+, no ~ or &: a ~ there is part of the name, not a mark
        self.assertEqual(("~x", False), ops.split_name("~x", {"PREFIX": "(ov)@+"}))

    def test_mode_changes(self):
        sup = {"PREFIX": "(qaohv)~&@%+", "CHANMODES": "beI,k,l,imnpst"}
        self.assertEqual([("otso", True)], ops.changes(sup, "+o", ["otso"]))
        self.assertEqual([("otso", False), ("nova", True)], ops.changes(sup, "-o+o", ["otso", "nova"]))
        # A ban, a key and a voice take their parameters before the op's
        self.assertEqual([("nova", True)], ops.changes(sup, "+bkvo", ["*!*@x", "secret", "quill", "nova"]))
        # A limit takes one only when set
        self.assertEqual([("nova", True)], ops.changes(sup, "-l+o", ["nova"]))
        self.assertEqual([("nova", True)], ops.changes(sup, "+lo", ["10", "nova"]))
        self.assertEqual([], ops.changes(sup, "+nt", []))
        self.assertEqual([("q", True)], ops.changes(sup, "+q", ["q"]))


class Tracked(unittest.TestCase):
    def test_names_and_modes_tell_the_ops(self):
        told = []
        net = type("N", (), {"me": "me", "info": {}, "emit": lambda self, ev, **kw: told.append((ev, kw))})()
        t = network.Tracked.__new__(network.Tracked)
        t.net, t.nick, t.isupport, t.joined = net, "me", {}, {}
        t.topics, t.names, t.away, t._names_in, t.asked_join, t.opped = {}, {}, set(), {}, set(), set()
        t.ops, t._ops_in = {}, {}

        def last():
            return [kw for ev, kw in told if ev == "names"][-1]

        t._track(ircclient.parse(":irc.test 353 me = #x :me @otso +quill ~nova"))
        t._track(ircclient.parse(":irc.test 366 me #x :End of /NAMES list."))
        self.assertEqual(["me", "otso", "quill", "nova"], last()["nicks"])
        self.assertEqual(["nova", "otso"], last()["ops"])
        t._track(ircclient.parse(":otso!o@h MODE #x -o+o otso quill"))
        self.assertEqual(["nova", "quill"], last()["ops"])
        t._track(ircclient.parse(":otso!o@h MODE #x +o-o Otso NOVA"))
        self.assertEqual(["otso", "quill"], last()["ops"], "a MODE's nick in another case is NAMES's")
        t._track(ircclient.parse(":otso!o@h MODE #x -o+o otso nova"))
        t._track(ircclient.parse(":quill!q@h NICK quill_"))
        self.assertEqual(["nova", "quill_"], last()["ops"])
        self.assertIn(("renamed", {"nick": "quill", "to": "quill_"}), told, "the window carries quill's time over (#5203)")
        t._track(ircclient.parse(":nova!n@h PART #x"))
        t._track(ircclient.parse(":nova!n@h JOIN #x"))
        t._track(ircclient.parse(":quill_!q@h NICK quill"))
        self.assertEqual(["quill"], last()["ops"], "one who left is no operator on coming back")

    def test_a_mode_inside_a_names_reply(self):
        told = []
        net = type("N", (), {"me": "me", "info": {}, "emit": lambda self, ev, **kw: told.append((ev, kw))})()
        t = network.Tracked.__new__(network.Tracked)
        t.net, t.nick, t.isupport, t.joined = net, "me", {}, {}
        t.topics, t.names, t.away, t._names_in, t.asked_join, t.opped = {}, {"#x": []}, set(), {}, set(), set()
        t.ops, t._ops_in = {}, {}
        t._track(ircclient.parse(":irc.test 353 me = #x :me nova"))
        t._track(ircclient.parse(":x!x@h MODE #x +o nova"))
        t._track(ircclient.parse(":irc.test 366 me #x :End of /NAMES list."))
        self.assertEqual(["nova"], [kw for ev, kw in told if ev == "names"][-1]["ops"])


if __name__ == "__main__":
    unittest.main()
