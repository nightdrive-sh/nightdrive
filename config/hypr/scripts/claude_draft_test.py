"""claude_draft.py: the input line read from screens as kitty's get-text gave them for Claude Code 2.1 (#3811), and
Companion's send refusing to press Enter after a draft."""
import os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "../../companion/lib"))
import claude_draft   # noqa: E402
import control        # noqa: E402

RULE = "─" * 60
NB = " "   # Claude Code puts a no-break space after ❯


def shot(*box, above=("● Done.", ""), below=("  ⏵⏵ auto mode on (shift+tab to cycle)",)):
    return "\n".join([*above, "  ✻ 88% of your weekly limit", RULE, *box, RULE, *below]) + "\n"


class Parse(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(claude_draft.parse(shot("❯" + NB)), "")

    def test_a_draft_on_one_line_or_more(self):
        self.assertEqual(claude_draft.parse(shot("❯" + NB + "half written thought")), "half written thought")
        self.assertEqual(claude_draft.parse(shot("❯ half written thought", "  second line")),
                         "half written thought second line")

    def test_the_last_box_counts(self):
        # the transcript above quotes an earlier input box; the real one at the bottom is empty
        old = (RULE, "❯ an old prompt", RULE, "")
        self.assertEqual(claude_draft.parse(shot("❯ ", above=old)), "")

    def test_a_labelled_bottom_edge(self):
        text = "\n".join([RULE, "❯ hi", RULE + " ▪▪▪ " + "─" * 3, ""])
        self.assertEqual(claude_draft.parse(text), "hi")

    def test_no_box_is_unknown(self):
        dialog = "Do you want to proceed?\n❯ 1. Yes\n  2. No\n\nEsc to cancel\n"
        self.assertIsNone(claude_draft.parse(dialog))
        self.assertIsNone(claude_draft.parse(""))
        self.assertIsNone(claude_draft.parse(RULE + "\n❯ cut off at the bottom\n"))


class Screen(unittest.TestCase):
    def test_not_kitty_is_unknown(self):
        with mock.patch.object(claude_draft, "_environ", lambda pid: {"TERM": "xterm-ghostty"}):
            self.assertIsNone(claude_draft.screen(1))

    def test_its_own_window_on_its_own_socket(self):
        env = {"KITTY_LISTEN_ON": "unix:/run/user/1/kitty-42", "KITTY_WINDOW_ID": "3"}
        seen = []

        def run(argv, **kw):
            seen.append(argv)
            return mock.Mock(returncode=0, stdout=shot("❯ x"))
        with mock.patch.object(claude_draft, "_environ", lambda pid: env), \
             mock.patch.object(claude_draft.subprocess, "run", run):
            self.assertIn("❯ x", claude_draft.screen(1))
        self.assertEqual(seen[0][:6], ["kitty", "@", "--to", "unix:/run/user/1/kitty-42", "get-text", "--match"])
        self.assertEqual(seen[0][6], "id:3")


class CompanionSend(unittest.TestCase):
    def setUp(self):
        self.pasted = []
        p = mock.patch.object(control, "_paste", lambda a, t, s: self.pasted.append((a, t, s)))
        p.start()
        self.addCleanup(p.stop)

    def test_enter_not_after_a_draft(self):
        with mock.patch.object(claude_draft, "draft", lambda addr: "half written"):
            with self.assertRaisesRegex(ValueError, "draft"):
                control.type_text("0xab", "hello", True)
            control.type_text("0xab", "and more", False)   # without Enter it goes on from the draft
        with mock.patch.object(claude_draft, "draft", lambda addr: None):
            control.type_text("0xab", "hello", True)       # can't be read: as before
        self.assertEqual(self.pasted, [("0xab", "and more", False), ("0xab", "hello", True)])


if __name__ == "__main__":
    unittest.main()
