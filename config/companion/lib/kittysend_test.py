"""Words into a session in kitty (kittysend.py, #6090): sent once they were seen in its input line, and nothing pressed on
a question, a draft or a line that never took them. A made-up session behind claude_draft's kitty(). control.type_text
picks this way or the keyboard's.

    .github/ci/check.py --test config/companion/lib/kittysend_test.py
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import control  # noqa: E402
import kittysend  # noqa: E402
from kittysend import claude_draft  # noqa: E402

AT = claude_draft.Target("unix:/run/k", "1")
RULE = "─" * 40


class Session:
    """Claude Code's input line, as far as a send sees it. enters: what each Enter does ("send", "nothing", "ask", or
    the line it leaves). frames: the screens before the real one shows, None for one half drawn."""

    def __init__(self, line="", asks=False, takes=True, enters=("send",), frames=()):
        self.line, self.asks, self.takes, self.enters, self.frames = line, asks, takes, list(enters), list(frames)
        self.got, self.keys, self.pastes = [], [], 0

    def kitty(self, at, what, *args, text=None):
        if what == "get-text":
            if "all" in args:       # asked for when the screen has no input line
                return "Allow this?\n"
            line = self.frames.pop(0) if self.frames else None if self.asks else self.line
            return "Allow this?\n❯ 1. Yes\n" if line is None else f"{RULE} Xcom ─\n❯ {line}\n{RULE}\n"
        if what == "send-text":
            self.pastes += 1
            start, end = kittysend.PASTE
            assert text.startswith(start) and text.endswith(end)
            self.line += text[len(start):-len(end)] if self.takes else ""
        if what == "send-key":
            self.keys.append(args[0])
            does = self.enters.pop(0) if self.enters else "send"
            if does in ("send", "ask"):
                self.got.append(self.line)
                self.line, self.asks = "", does == "ask"
            elif does != "nothing":
                self.line = does
        return ""


class Fakes(unittest.TestCase):
    def stub(self, thing, name, value):
        p = mock.patch.object(thing, name, value)
        p.start()
        self.addCleanup(p.stop)

    def setUp(self):
        self.stub(kittysend, "LOOK", 0.001)
        for name in ("BOX_WAIT", "PASTE_WAIT", "ENTER_WAIT", "SETTLE"):
            self.stub(kittysend, name, 0.03)

    def session(self, **about):
        s = Session(**about)
        self.stub(claude_draft, "kitty", s.kitty)
        return s


class Send(Fakes):
    def refused(self, words, text="hello", **about):
        s = self.session(**about)
        with self.assertRaisesRegex(ValueError, words) as e:
            kittysend.send(AT, text, True)
        s.error = e.exception
        return s

    def test_sent(self):
        s = self.session()
        kittysend.send(AT, "hello", True)
        self.assertEqual((s.got, s.line, s.keys), (["hello"], "", ["enter"]))

    def test_without_enter_it_goes_on_from_the_draft(self):
        s = self.session(line="half written ")
        kittysend.send(AT, "and more", False)
        self.assertEqual((s.line, s.keys), ("half written and more", []))

    def test_not_after_a_draft(self):
        s = self.refused("draft.*nothing was sent", line="half written")
        self.assertEqual((s.line, s.keys), ("half written", []))
        self.assertNotIsInstance(s.error, kittysend.Unsure)

    def test_not_into_a_question(self):
        s = self.refused("isn't showing.*nothing was sent", asks=True)
        self.assertEqual((s.pastes, s.keys), (0, []))

    def test_not_in_shell_mode(self):       # it would run there
        rule = f"{RULE}\n! \n{RULE}\n"
        self.assertEqual(claude_draft.parse(rule), "!")
        self.stub(claude_draft, "kitty", lambda at, what, *a, **k: rule)
        with self.assertRaisesRegex(ValueError, "draft"):
            kittysend.send(AT, "hello", True)

    def test_no_enter_when_the_words_didnt_come(self):
        self.assertEqual(self.refused("didn't show", takes=False).keys, [])

    def test_no_enter_after_the_users_own_words(self):
        # begun between the look and the paste: the line changes, but not to the message alone
        for frames in (["", "my own"], ["", "my own"] + ["my ownhello"] * 1000):
            s = self.session(frames=frames)
            s.line = "my own"
            with self.assertRaisesRegex(kittysend.Unsure, "other words"):
                kittysend.send(AT, "hello", True)
            self.assertEqual((s.keys, s.got), ([], []))

    def test_words_drawn_late_are_waited_for(self):
        # half drawn, then the line still empty: that isn't "sent", which the page was told once
        s = self.session(frames=["", None, "", None])
        kittysend.send(AT, "hello", True)
        self.assertEqual((s.got, s.keys), (["hello"], ["enter"]))

    def test_no_enter_on_a_question_that_came_after_the_words(self):
        s = self.session(frames=[""] + [None] * 1000)
        with self.assertRaisesRegex(kittysend.Unsure, "opened over"):
            kittysend.send(AT, "hello", True)
        self.assertEqual(s.keys, [])

    def test_a_completion_takes_a_second_enter(self):
        s = self.session(enters=["look at @src/file.py ", "send"])
        kittysend.send(AT, "look at @fil", True)
        self.assertEqual((s.got, s.keys), (["look at @src/file.py "], ["enter", "enter"]))

    def test_one_that_doesnt_answer_gets_no_second(self):
        # both would wait there, the second for whatever the first opens
        s = self.refused("Enter didn't send", enters=["nothing"])
        self.assertEqual((s.keys, s.error.entered), (["enter"], True))

    def test_the_users_next_words_after_it_went(self):
        s = self.session(enters=["and then"])
        kittysend.send(AT, "hello", True)
        self.assertEqual(s.keys, ["enter"])

    def test_sent_though_it_asks_at_once(self):
        s = self.session(enters=["ask"])
        kittysend.send(AT, "hello", True)
        self.assertEqual((s.got, s.keys), (["hello"], ["enter"]))

    def test_a_long_one(self):
        words = "word " * 300
        for shown in ("[Pasted text #1]", "[Pasted text #2 +3 lines]", "…" + "word word\n  " * 20):
            self.assertTrue(kittysend._holds(shown, words), shown)
        for shown in ("word", "…word", "…" + "word " * 20 + "and mine", "word " * 20):
            self.assertFalse(kittysend._holds(shown, words), shown)

    def test_the_users_own_paste_isnt_the_message(self):
        self.assertFalse(kittysend._holds("[Pasted text #1]", "hello"))

    def test_a_picture_alone(self):
        self.assertTrue(kittysend._holds("[Image #1]", "/home/a/b c.png"))
        self.assertFalse(kittysend._holds("[Image #1]", "look at b.png"))

    def test_letters_as_claude_code_makes_them(self):
        self.assertEqual(control.clean("\ufeffa\u0308a\u0308ni"), "ääni")


class Again(Fakes):
    """Send again after it stopped with the words gone from here: never typed twice"""

    def again(self, s, entered, seen=False):
        return kittysend.send(AT, "hello", True, kittysend.Unsure("x", entered, seen))

    def test_seen_there_and_gone_since(self):
        # a question opened over it, was answered, and the words sent with Enter at the computer
        s = self.session(frames=[""] + [None] * 1000)
        with self.assertRaises(kittysend.Unsure) as e:
            kittysend.send(AT, "hello", True)
        self.assertEqual((e.exception.entered, e.exception.seen), (False, True))
        s = self.session()
        with self.assertRaisesRegex(kittysend.Unsure, "may have gone") as e:
            self.again(s, False, seen=True)
        self.assertEqual((s.pastes, s.keys, e.exception.final), (0, [], True))

    def test_never_seen(self):
        s = self.session(takes=False)
        with self.assertRaises(kittysend.Unsure) as e:
            kittysend.send(AT, "hello", True)
        self.assertFalse(e.exception.seen)

    def test_the_users_paste_in_the_line(self):
        s = self.session(line="[Pasted text #1]")
        with self.assertRaisesRegex(ValueError, "draft"):
            self.again(s, False, seen=True)
        self.assertEqual(s.keys, [])

    def test_still_in_the_line(self):
        s = self.session(line="hello")
        self.again(s, False)
        self.assertEqual((s.pastes, s.got), (0, ["hello"]))

    def test_the_enter_worked_after_all(self):
        s = self.session()
        self.again(s, True)
        self.assertEqual((s.pastes, s.keys), (0, []))

    def test_the_paste_never_came(self):
        s = self.session()
        self.again(s, False)
        self.assertEqual((s.pastes, s.got), (1, ["hello"]))


class TypeText(Fakes):
    """control.type_text and stop: kitty's way where there is one, else the keyboard's, and never past a session gone"""

    def setUp(self):
        super().setUp()
        self.pasted, self.asked = [], []
        self.stub(control, "_paste", lambda *a: self.pasted.append(a))
        self.at = AT
        self.stub(claude_draft, "target", lambda addr, whose=None: (self.asked.append((addr, whose)), self.at)[1])

    def test_kitty(self):
        s = self.session()
        self.assertEqual(control.type_text("0xab", "hello\nthere\x1b[201~", True, 7), "taken")
        self.assertEqual((s.got, self.pasted, self.asked), (["hello there[201~"], [], [("0xab", 7)]))

    def test_another_terminal(self):
        self.at = None
        self.assertEqual(control.type_text("0xab", "hello", True), "typed")
        self.assertEqual(self.pasted, [("0xab", "hello", True)])

    def test_another_terminal_isnt_typed_into_twice(self):
        self.at = None
        with self.assertRaisesRegex(control.Unsure, "may have gone"):
            control.type_text("0xab", "hello", True, again=control.Unsure("x"))
        self.assertEqual(self.pasted, [])

    def test_the_window_in_front(self):
        self.assertEqual(control.type_text(None, "hello", False), "typed")
        self.assertEqual((self.pasted, self.asked), ([(None, "hello", False)], []))

    def test_no_session_there(self):
        # typed anyway, the words would run in the shell Claude Code left behind
        self.stub(claude_draft, "target", mock.Mock(side_effect=claude_draft.Gone("Its window is closed")))
        with self.assertRaisesRegex(ValueError, "closed: nothing was sent"):
            control.type_text("0xab", "rm it", True)
        self.assertEqual(self.pasted, [])

    def test_stop(self):
        s = self.session()
        control.stop("0xab", 7)
        self.assertEqual(s.keys, ["escape"])


if __name__ == "__main__":
    unittest.main()
