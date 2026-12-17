#!/usr/bin/env python3
"""A channel owner's commands (#5192, commands.py): as IRC lines (the channel open or one named, one line only), and
through chatd.py against testnet.py's soju and Ergo, as chatd_test.py runs it (skipped where they aren't built).

    .github/ci/check.py --test plugins/chat/backend/commands_test.py
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import commands  # noqa: E402
from chatd_test import WHY, Base, Chatd, read_until, rnd, say  # noqa: E402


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
        # A name without # is a channel, as /join takes it: never the one open instead (the review)
        self.assertEqual(["PART #foo"], commands.lines("part", "foo", "#x"))
        self.assertEqual(["INVITE a #foo"], commands.lines("invite", "a foo", "#x"))
        # No more names in one MODE than a server takes: the rest would be dropped unsaid
        self.assertEqual(["MODE #x +ooo a b c", "MODE #x +o d"], commands.lines("op", "a b c d", "#x"))
        self.assertEqual(["WHO #x"], commands.lines("raw", "WHO #x", "bob"))

    def test_refused(self):
        for word, rest, target in [("op", "a", "bob"), ("kick", "", "#x"), ("quote", "", "#x"), ("op", "a,b", "#x"),
                                   ("quote", "MODE #x\nPRIVMSG #x :hi", "#x"), ("topic", "a\r\nQUIT", "#x"),
                                   ("mode", "-s", "bob"), ("invite", "a", "bob")]:
            with self.assertRaises(ValueError, msg=(word, rest)):
                commands.lines(word, rest, target)

    def test_typed(self):
        """#5207: a bare /me went to #nightdrive as the line "/me". A command without what it needs says what is
        missing, and nothing that starts with a single / is said as text; // says one."""
        for text in ("/me", "/me ", "/ME   ", "/me\n"):
            self.assertEqual(("wrong", "/me needs words: /me waves"), commands.typed(text), repr(text))
        self.assertEqual(("say", "waves", True), commands.typed("/me waves"))
        self.assertEqual(("say", "waves\nagain", True), commands.typed("/me\nwaves\nagain"))
        self.assertEqual(("wrong", "/join needs a channel: /join #channel"), commands.typed("/join "))
        self.assertEqual(("command", "msg", ""), commands.typed("/msg"))        # chatd.py: "/msg takes a name"
        self.assertEqual(("command", "topic", ""), commands.typed("/topic"))    # asked, or "Not in a channel"
        for text in ("/usr/bin is here", "/", "/ hi", "/123"):
            kind, why = commands.typed(text)
            self.assertEqual("wrong", kind, text)
            self.assertIn("//", why)
        self.assertEqual(("say", "/usr/bin", False), commands.typed("//usr/bin"))
        self.assertEqual(("say", "hi /me", False), commands.typed("hi /me"))

    def test_known(self):
        self.assertEqual("quote", commands.known("raw"))
        self.assertIsNone(commands.known("frobnicate"))
        self.assertIsNone(commands.known("msg"))        # chatd.py's own


@unittest.skipUnless(not WHY, WHY)
class OwnerCommands(Base):
    def test_a_channel_owners_commands(self):
        """#5192: ChanServ told the owner to /MODE #chan -s, and Chat knew only /me, /msg and /join. The first in a
        channel is its operator (Ergo): /mode, /topic, /op, /kick and /quote reach it, a mode set is said in the
        channel, and what the server refuses (not an operator) is said too."""
        home, env = self.fresh("own")
        nick, erin = rnd("own"), rnd("erin")
        ch = "#" + rnd("owned")
        d = Chatd(self.net, home, self.networks, env)
        try:
            d.expect(lambda e: e["event"] == "hello")
            d.cmd(cmd="start", nick=nick, picks=[{"network": "testa", "name": ch}])
            d.expect(lambda e: e["event"] == "history" and e["target"] == ch, 30, "joined")
            sock = self.other(erin, "JOIN " + ch)
            d.expect(lambda e: e["event"] == "member" and e["nick"] == erin, what="erin joins")

            d.cmd(cmd="send", network="testa", target=ch, text=f"/mode {ch} +s")
            got = d.expect(lambda e: e["event"] == "msg" and e.get("kind") == "note" and e["text"] == "sets +s",
                           what="+s said in the channel")
            self.assertEqual((ch, nick), (got["target"], got["from"]))
            d.cmd(cmd="send", network="testa", target=ch, text="/MODE -s")       # the channel open, as ChanServ says it
            d.expect(lambda e: e["event"] == "msg" and e["text"] == "sets -s", what="-s")

            d.cmd(cmd="send", network="testa", target=ch, text="/mode")        # asked: what they are, said there
            got = d.expect(lambda e: e["event"] == "msg" and e["text"].startswith("modes are +"), what="324")
            self.assertEqual(ch, got["target"])
            d.cmd(cmd="send", network="testa", target=ch, text="/mode #nowhere" + rnd("") + " -s")
            self.assertIn("#nowhere", d.expect(lambda e: e["event"] == "failed", what="403")["why"])
            d.cmd(cmd="send", network="testa", target=ch, text="/topic Owned by a test")
            got = d.expect(lambda e: e["event"] == "topic" and e["channel"] == ch, what="the topic")
            self.assertEqual("Owned by a test", got["topic"])
            d.cmd(cmd="send", network="testa", target=erin, text=f"/topic {ch} From a private one")
            d.expect(lambda e: e["event"] == "topic" and e["topic"] == "From a private one", what="topic by name")

            d.cmd(cmd="send", network="testa", target=ch, text=f"/op {erin}")
            d.expect(lambda e: e["event"] == "msg" and e["text"] == f"sets +o {erin}", what="/op")
            d.cmd(cmd="send", network="testa", target=ch, text=f"/deop {erin}")
            d.expect(lambda e: e["event"] == "msg" and e["text"] == f"sets -o {erin}", what="/deop")
            d.cmd(cmd="send", network="testa", target=ch, text="/quote MODE " + ch + " +m")
            d.expect(lambda e: e["event"] == "msg" and e["text"] == "sets +m", what="/quote")

            # Erin, no longer an operator, can't: the server's word comes back as Chat's
            say(sock, f"MODE {ch} -m")
            self.assertIn("482", read_until(sock, " 482 "))
            d.cmd(cmd="send", network="testa", target=ch, text=f"/kick {erin} bye now")
            d.expect(lambda e: e["event"] == "member" and e["nick"] == erin and e["kind"] == "part", what="kicked")
            self.assertIn(f"KICK {ch} {erin} :bye now", read_until(sock, "bye now"))

            d.cmd(cmd="send", network="testa", target=erin, text="/op someone")
            self.assertIn("Not in a channel", d.expect(lambda e: e["event"] == "failed", what="no channel")["why"])
            # Without what they need (#5207): said on the field's line, nothing sent
            for text, why in [("/me", "/me needs words"), ("/me ", "/me needs words"), ("/msg", "/msg takes a name")]:
                d.cmd(cmd="send", network="testa", target=ch, text=text)
                got = d.expect(lambda e: e["event"] == "failed", what=text)
                self.assertIn(why, got["why"])
                self.assertEqual(ch, got.get("target"))
            d.cmd(cmd="send", network="testa", target=erin, text="/topic")
            self.assertIn("Not in a channel", d.expect(lambda e: e["event"] == "failed", what="bare /topic")["why"])
            d.cmd(cmd="send", network="testa", target=ch, text="/me waves")
            d.expect(lambda e: e["event"] == "msg" and e["text"] == "waves" and e.get("kind") == "action", what="/me")
            d.cmd(cmd="send", network="testa", target=ch, text="/quote MODE " + ch + "\nPRIVMSG " + ch + " :sneaked")
            self.assertIn("one line", d.expect(lambda e: e["event"] == "failed", what="a line break")["why"])

            # A second channel erin made: not its operator, and the server's 482 is said
            ch2 = "#" + rnd("theirs")
            say(sock, "JOIN " + ch2)
            read_until(sock, " 366 ")
            d.cmd(cmd="send", network="testa", target=ch, text="/join " + ch2)
            d.expect(lambda e: e["event"] == "history" and e["target"] == ch2, 15, "joined theirs")
            d.cmd(cmd="send", network="testa", target=ch2, text="/topic mine now")
            got = d.expect(lambda e: e["event"] == "failed", what="482")
            self.assertIn(ch2, got["why"])
            time.sleep(0.5)
        finally:
            d.stop()
        everything = d.seen + list(d.q.queue)
        self.assertFalse([e for e in everything if e["event"] == "msg" and "sneaked" in e["text"]])
        self.assertFalse([e for e in everything if e["event"] == "msg" and e["text"].startswith("/")])


if __name__ == "__main__":
    unittest.main()
