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


class VoicesAndFlags(unittest.TestCase):
    """#5205: the voiced, for a name's menu (Give voice, Take voice), and the channel's flags, for its details (Edit
    topic where +t lets one, Visible in searches as +s)."""
    sup = {"PREFIX": "(qaohv)~&@%+", "CHANMODES": "beI,k,l,imnpst"}

    def test_voice_marks(self):
        self.assertEqual(("quill", True), ops.split_name("+quill", {}, ops.VOICE_MARKS))
        self.assertEqual(("otso", True), ops.split_name("@+otso", {}, ops.VOICE_MARKS))
        self.assertEqual(("otso", False), ops.split_name("@otso", {}, ops.VOICE_MARKS))
        self.assertEqual([("quill", True), ("nova", False)],
                         ops.changes(self.sup, "+vo-v", ["quill", "x", "nova"], ops.VOICE_MARKS))

    def test_flags(self):
        self.assertEqual("nt", ops.flags(self.sup, "", "+nt", []))
        self.assertEqual("nst", ops.flags(self.sup, "nt", "+s", []))
        self.assertEqual("n", ops.flags(self.sup, "nst", "-st", []))
        # A key, a limit, a ban and an op take their parameters and aren't flags
        self.assertEqual("mnt", ops.flags(self.sup, "", "+ntklbom", ["key", "10", "*!*@x", "otso"]))
        self.assertEqual("t", ops.flags(self.sup, "t", "-l+v", ["quill"]))

    def test_tracked(self):
        told = []
        net = type("N", (), {"me": "me", "info": {}, "emit": lambda self, ev, **kw: told.append((ev, kw))})()
        t = network.Tracked.__new__(network.Tracked)
        t.net, t.nick, t.isupport, t.joined = net, "me", {}, {}
        t.topics, t.names, t.away, t._names_in, t.asked_join, t.opped, t.typed = {}, {}, set(), {}, set(), set(), set()
        t.ops, t._ops_in, t.voices, t._voices_in, t.modes = {}, {}, {}, {}, {}
        t.realnames, t.who_asked, t._who_in = {}, set(), {}
        t._track(ircclient.parse(":irc.test 353 me = #x :@me +quill nova"))
        t._track(ircclient.parse(":irc.test 366 me #x :End of /NAMES list."))
        t._track(ircclient.parse(":irc.test 324 me #x +ntl 20"))
        t._track(ircclient.parse(":me!m@h MODE #x +v-v+s nova quill"))
        names = [kw for ev, kw in told if ev == "names"]
        self.assertEqual(["quill"], names[0]["voices"])
        self.assertEqual(["nova"], names[-1]["voices"])
        self.assertEqual(["nt", "nst"], [kw["modes"] for ev, kw in told if ev == "modes"])
        # Left and joined again: the same flags are told anew, as the window's row is new
        t._track(ircclient.parse(":me!m@h PART #x"))
        t._track(ircclient.parse(":irc.test 324 me #x +nst"))
        self.assertEqual(["nt", "nst", "nst"], [kw["modes"] for ev, kw in told if ev == "modes"])
        # Not typed: the 324 isn't said in the channel
        self.assertFalse([kw for ev, kw in told if ev == "msg" and "modes are" in kw.get("text", "")])


class Tracked(unittest.TestCase):
    def test_names_and_modes_tell_the_ops(self):
        told = []
        net = type("N", (), {"me": "me", "info": {}, "emit": lambda self, ev, **kw: told.append((ev, kw))})()
        t = network.Tracked.__new__(network.Tracked)
        t.net, t.nick, t.isupport, t.joined = net, "me", {}, {}
        t.topics, t.names, t.away, t._names_in, t.asked_join, t.opped = {}, {}, set(), {}, set(), set()
        t.ops, t._ops_in, t.voices, t._voices_in, t.modes = {}, {}, {}, {}, {}
        t.realnames, t.who_asked, t._who_in = {}, set(), {}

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
        t.ops, t._ops_in, t.voices, t._voices_in, t.modes = {}, {}, {}, {}, {}
        t.realnames, t.who_asked, t._who_in = {}, set(), {}
        t._track(ircclient.parse(":irc.test 353 me = #x :me nova"))
        t._track(ircclient.parse(":x!x@h MODE #x +o nova"))
        t._track(ircclient.parse(":irc.test 366 me #x :End of /NAMES list."))
        self.assertEqual(["nova"], [kw for ev, kw in told if ev == "names"][-1]["ops"])


if __name__ == "__main__":
    unittest.main()
