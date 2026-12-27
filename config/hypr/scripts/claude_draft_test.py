"""claude_draft.py: the input line read from screens as kitty's get-text gave them for Claude Code 2.1 (#3811), and
which kitty window is the session's (#6090). Typing there: companion/lib/kittysend_test.py."""
import json, os, sys, unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import claude_draft   # noqa: E402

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


class Named(unittest.TestCase):
    """A session with a name has it in the box's top edge (#6090), as Claude Code 2.1.358 draws it"""
    TOP = "─" * 78 + " Xcom test ─"

    def test_its_line_is_read(self):
        for line, draft in (("❯" + NB, ""), ("❯" + NB + "half written", "half written")):
            self.assertEqual(claude_draft.parse("\n".join(["● Done.", "", self.TOP, line, "─" * 90, "  ⏵⏵"])), draft)

    def test_a_name_as_wide_as_the_window(self):
        top = " Nightdrive Project Manager #6090 a rather long name-glow… ─"
        self.assertEqual(claude_draft.parse("\n".join(["● Done.", top, "❯" + NB, "─" * 60])), "")

    def test_other_lines_with_dashes_are_no_edge(self):
        for top in ("── a heading", "- Xcom -", "Xcom"):
            self.assertIsNone(claude_draft.parse("\n".join([top, "❯ quoted", RULE])))


class Scrolled(unittest.TestCase):
    """More rows than the box has room for, as in a small tile: 2.1.358 says how many are out of sight above"""

    def test_what_shows_is_read(self):
        for top in ("─── ↑ 5 more " + "─" * 40, "─── ↑ 12 more " + "─" * 30 + " Xcom ─"):
            screen = "\n".join(["● Done.", top, "  and the last", "  words", "─" * 60, "  ⏵⏵"])
            self.assertEqual(claude_draft.parse(screen), "…and the last words")

    def test_the_cursor_above_the_end(self):
        self.assertEqual(claude_draft.parse("\n".join([RULE, "❯ first", "  second", "─── ↓ 5 more " + "─" * 40])), "first second")


class Styled(unittest.TestCase):
    """The screen comes with its styles, as Claude Code's suggestion in an empty line is told from a draft by being dim"""
    GREY = "\x1b[38;2;136;136;136m"

    def box(self, line):
        return "\n".join(["\x1b[m● Done.", self.GREY + RULE, "\x1b[m" + line, "\x1b[m" + self.GREY + RULE, "\x1b[m  ⏵⏵"])

    def test_a_suggestion_is_no_draft(self):
        self.assertEqual(claude_draft.parse(self.box(f'❯{NB}\x1b[2mTry "create a util logging.py that…"\x1b[22m')), "")
        self.assertEqual(claude_draft.parse(self.box(f"❯{NB}\x1b[7mT\x1b[27;2mry it\x1b[m")), "")

    def test_a_draft_is_one(self):
        self.assertEqual(claude_draft.parse(self.box(f"❯{NB}half written")), "half written")
        # a colour's own 2 (truecolor) isn't dim, nor is a dim ❯ while it works
        self.assertEqual(claude_draft.parse(self.box(f"❯{NB}\x1b[38;2;10;20;30m/review\x1b[39m now")), "/review now")
        self.assertEqual(claude_draft.parse(self.box(f"\x1b[2m❯{NB}\x1b[22mnext one")), "next one")


class Where(unittest.TestCase):
    """target(): the kitty window that is the session's own, and no other"""
    ENV = {"KITTY_LISTEN_ON": "unix:/run/user/1/kitty-42", "KITTY_WINDOW_ID": "3"}
    LS = [{"tabs": [{"windows": [{"id": 3, "pid": 50}, {"id": 4, "pid": 60}]}]}]

    def setUp(self):
        self.env, self.seen, self.tree = self.ENV, [], {42: [50, 60], 50: [51], 51: [52], 60: [61]}
        self.names = {51: "claude", 52: "claude"}      # 52: one that 51 started
        self.clients = [{"address": "0xab", "pid": 42}]
        parents = {kid: pid for pid, kids in self.tree.items() for kid in kids}

        def run(argv, **kw):
            self.seen.append((argv, kw.get("input")))
            out = self.clients if argv[0] == "hyprctl" else self.LS if "ls" in argv else None
            return mock.Mock(returncode=0, stdout=shot("❯ x") if out is None else json.dumps(out))

        def ancestors(pid):
            while pid:
                yield pid
                pid = parents.get(pid)
        for name, stub in (("_environ", lambda pid: self.env), ("_children", lambda: self.tree),
                           ("_comm", lambda pid: self.names.get(pid, "bash")), ("_ancestors", ancestors)):
            p = mock.patch.object(claude_draft, name, stub)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(claude_draft.subprocess, "run", run)
        p.start()
        self.addCleanup(p.stop)

    def test_its_own_window_on_its_own_socket(self):
        at = claude_draft.target("0xab")
        self.assertEqual(at, ("unix:/run/user/1/kitty-42", "3"))
        self.assertIn("❯ x", claude_draft.screen(at))
        self.assertEqual(self.seen[-1][0][:7], ["kitty", "@", "--to", at.sock, "get-text", "--match", "id:3"])
        self.assertEqual(claude_draft.draft("0xab"), "x")

    def test_another_terminal_has_none(self):
        self.env = {"TERM": "xterm-ghostty"}
        self.assertIsNone(claude_draft.target("0xab"))
        self.assertIsNone(claude_draft.draft("0xab"))

    def test_a_terminal_started_from_a_kitty_isnt_that_kitty(self):
        self.env = {**self.ENV, "KITTY_WINDOW_ID": "4"}        # passed on: window 4 runs another program
        self.assertIsNone(claude_draft.target("0xab"))

    def test_no_one_session_there(self):
        for change, words in ((lambda: self.names.update({61: "claude"}), "Several"),
                              (self.names.clear, "no longer runs"), (self.clients.clear, "closed")):
            change()
            with self.assertRaisesRegex(claude_draft.Gone, words):
                claude_draft.target("0xab")
            self.assertIsNone(claude_draft.draft("0xab"))

    def test_of_several_the_one_asked_for(self):
        self.names[61] = "claude"
        with mock.patch.object(claude_draft.os.path, "exists", lambda path: path != "/proc/70"):
            self.assertEqual(claude_draft.claude_pid("0xab", 61), 61)
            self.assertEqual(claude_draft.claude_pid("0xab", 51), 51)
            with self.assertRaisesRegex(claude_draft.Gone, "ended"):       # not the one left in the window
                claude_draft.claude_pid("0xab", 70)
        with mock.patch.object(claude_draft, "_session_id", {51: "a-1", 61: "b-2"}.get):
            self.assertEqual(claude_draft.claude_pid("0xab", "b-2"), 61)
            with self.assertRaisesRegex(claude_draft.Gone, "Several"):
                claude_draft.claude_pid("0xab", "c-3")

    def test_a_kitty_that_doesnt_answer_isnt_another_terminal(self):
        def slow(argv, **kw):
            if argv[0] == "hyprctl":
                return mock.Mock(stdout=json.dumps(self.clients))
            raise claude_draft.subprocess.TimeoutExpired(argv, 5)
        with mock.patch.object(claude_draft.subprocess, "run", slow):
            with self.assertRaisesRegex(claude_draft.Gone, "didn't answer"):
                claude_draft.target("0xab")
            self.assertIsNone(claude_draft.draft("0xab"))

    def test_scrolled_back(self):
        old = "an old line\n" * 40
        kitty = lambda at, what, flag, extent, *more: old if extent == "screen" else old + shot("❯ x") + "\n\n"  # noqa: E731
        with mock.patch.object(claude_draft, "kitty", kitty):
            self.assertEqual(claude_draft.line(claude_draft.Target("unix:/k", "1")), "x")

    def test_words_are_never_arguments(self):
        claude_draft.kitty(claude_draft.target("0xab"), "send-text", "--stdin", text="secret words")
        self.assertEqual(self.seen[-1][1], "secret words")
        self.assertNotIn("secret words", str(self.seen[-1][0]))


if __name__ == "__main__":
    unittest.main()
