#!/usr/bin/env python3
"""A channel owner's commands as IRC lines (#5192, commands.py): the channel open or one named, one line only.

    .github/ci/check.py --test plugins/chat/backend/commands_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import commands  # noqa: E402


class Lines(unittest.TestCase):
    def test_mode_in_the_channel_open_or_named(self):
        self.assertEqual(["MODE #x -s"], commands.lines("mode", "-s", "#x"))
        self.assertEqual(["MODE #y +b *!*@bad"], commands.lines("MODE", "#y +b *!*@bad", "#x"))
        self.assertEqual(["MODE #y"], commands.lines("mode", "#y", "bob"))

    def test_topic_set_or_asked(self):
        self.assertEqual(["TOPIC #x :Hello: all"], commands.lines("topic", "Hello: all", "#x"))
        self.assertEqual(["TOPIC #y :new"], commands.lines("t", "#y new", "bob"))
        self.assertEqual(["TOPIC #x"], commands.lines("topic", "", "#x"))

    def test_op_kick_invite_part_quote(self):
        self.assertEqual(["MODE #x +oo a b"], commands.lines("op", "a b", "#x"))
        self.assertEqual(["MODE #x -v a"], commands.lines("devoice", "a", "#x"))
        self.assertEqual(["KICK #x a :go away"], commands.lines("kick", "a go away", "#x"))
        self.assertEqual(["KICK #x a"], commands.lines("kick", "a", "#x"))
        self.assertEqual(["INVITE a #y"], commands.lines("invite", "a #y", "bob"))
        self.assertEqual(["PART #x"], commands.lines("leave", "", "#x"))
        self.assertEqual(["WHO #x"], commands.lines("raw", "WHO #x", "bob"))

    def test_refused(self):
        for word, rest, target in [("op", "a", "bob"), ("kick", "", "#x"), ("quote", "", "#x"), ("op", "a,b", "#x"),
                                   ("quote", "MODE #x\nPRIVMSG #x :hi", "#x"), ("topic", "a\r\nQUIT", "#x"),
                                   ("mode", "-s", "bob"), ("invite", "a", "bob")]:
            with self.assertRaises(ValueError, msg=(word, rest)):
                commands.lines(word, rest, target)

    def test_known(self):
        self.assertEqual("quote", commands.known("raw"))
        self.assertIsNone(commands.known("frobnicate"))
        self.assertIsNone(commands.known("msg"))        # chatd.py's own


if __name__ == "__main__":
    unittest.main()
