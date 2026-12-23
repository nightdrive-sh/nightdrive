#!/usr/bin/env python3
"""Ask (#3918, ask.py): run with `.github/ci/check.py --test plugins/tasks/lib/ask_test.py`. A question is a read-only
turn of the task's session (default permission mode, reads allowed, writes refused, the rules in its system prompt);
a task without a session gets one in its project's folder, no worktree, which Do task sets aside for the work in its
worktree, the answer carried over; a task with a session is asked in it; several tasks at once, the busy ones
skipped. Claude is work_test.py's fake."""

import json
import shutil
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import worktree_test  # noqa: E402
import work_test  # noqa: E402


def flag(argv, name):
    """The values after a flag, up to the next one"""
    i = argv.index(name) + 1
    out = []
    while i < len(argv) and not argv[i].startswith("--"):
        out.append(argv[i])
        i += 1
    return out


@unittest.skipUnless(shutil.which("git"), "needs git")
class Ask(unittest.TestCase):
    # Worktree's checkout and project, without its own tests
    setUp_, setUp, tearDown, tasks, fake_claude, calls, until, git, write, commit = (
        worktree_test.Worktree.__dict__.get(n) or getattr(worktree_test.Worktree, n) for n in (
            "setUp_", "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "git", "write", "commit"))

    def done(self, sid):
        self.until(lambda: self.tasks("runs", "--json").get(sid, {}).get("status"))

    def test_questions(self):
        rows = self.tasks("ask", "--json", "--questions")
        self.assertEqual([(q["key"], q["mode"]) for q in rows[:3]], [("plan", "plan"), ("relevant", "ask"), ("next", "ask")])
        self.assertIn("No question", self.tasks("ask", "--question", "nope", "1", ok=False).stderr)
        self.assertIn("Which question", self.tasks("ask", "1", ok=False).stderr)
        # Create plan is a row of the menu but not a question: tasks_ask doesn't start the work
        self.assertIn("tasks start --question plan", self.tasks("ask", "--question", "plan", "1", ok=False).stderr)
        self.assertIn("is a question", self.tasks("start", "--question", "relevant", "1", ok=False).stderr)

    def test_saved_before_modes(self):
        """A file of questions saved before rows had modes (#3930): each a question, Create plan first"""
        # A test's tasks folder (NIGHTDRIVE_TASKS_DIR) keeps its settings beside it, not in ~/.config (#3870)
        f = self.home / "tasks-config/ask.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps([{"key": "x", "title": "X?", "prompt": "X? #{n}", "glyph": "link"}]))
        got = self.tasks("ask", "--json", "--questions")
        self.assertEqual([(q["key"], q["mode"]) for q in got], [("plan", "plan"), ("x", "ask")])

    def test_plan_and_do_rows(self):
        """A row of the user's own in mode plan or do (#3980): started as Create plan or Do task, its prompt after
        Tasks' own, which keeps the task's number and title; Create plan's row is the button's plan"""
        rows = self.tasks("ask", "--json", "--questions")
        own = rows + [{"title": "Plan small", "prompt": "Keep #{n} to one session.", "mode": "plan"},
                      {"title": "Just fix it", "prompt": "Fix it, no questions.", "mode": "do"}]
        got = self.tasks("ask", "--json", "--set-questions", "-", stdin=json.dumps(own))["questions"]
        self.assertEqual([(q["key"], q["mode"], q["glyph"]) for q in got[-2:]],
                         [("plan-small", "plan", "lightbulb"), ("just-fix-it", "do", "play")])
        self.assertIn("a row's mode", self.tasks("ask", "--set-questions", "-", ok=False,
                                                 stdin=json.dumps([{"title": "x", "mode": "nope"}])).stderr)

        log = self.fake_claude()
        out = self.tasks("start", "--json", "--question", "plan-small", "1")
        a = self.calls(log, 1)[0]["argv"]
        self.assertEqual((out["kind"], flag(a, "--permission-mode")), ("plan", ["plan"]))
        self.assertTrue(a[-1].startswith("Plan task #1 with me: Redesign Tasks"))
        self.assertIn("Change nothing yet", a[-1])
        self.assertIn("Keep #1 to one session.", a[-1])
        self.done(out["session"])
        # A later do row in the same session: its prompt in place of "go on"
        out = self.tasks("start", "--json", "--question", "just-fix-it", "1")
        a = self.calls(log, 2)[1]["argv"]
        self.assertEqual((out["kind"], out["resumed"], a[-1]), ("do", True, "Fix it, no questions."))
        self.done(out["session"])

    def test_own_questions(self):
        """Settings' questions (#3930): saved in their order, a new one keyed by its title, asked as the defaults are;
        the defaults back once reset"""
        qs = self.tasks("ask", "--json", "--questions")
        own = [qs[0], {"title": "Who reviews it?", "prompt": "Who should review #{n}?"}, qs[1]]
        out = self.tasks("ask", "--json", "--set-questions", "-", stdin=json.dumps(own))
        self.assertTrue(out["custom"])
        got = self.tasks("ask", "--json", "--questions")
        self.assertEqual([(q["key"], q["title"]) for q in got],
                         [("plan", "Create plan"), ("who-reviews-it", "Who reviews it?"), ("relevant", "Still relevant?")])
        self.assertEqual(got[0]["glyph"], "lightbulb")
        self.assertIn("No question 'split'", self.tasks("ask", "--question", "split", "1", ok=False).stderr)

        log = self.fake_claude()
        out = self.tasks("ask", "--json", "--question", "who-reviews-it", "1")["asked"][0]
        self.assertIn("Who should review #1?", self.calls(log, 1)[0]["argv"][-1])
        self.done(out["session"])

        # A title is needed, and one question at least
        bad = self.tasks("ask", "--set-questions", "-", stdin=json.dumps([{"prompt": "x"}]), ok=False)
        self.assertIn("needs a title", bad.stderr)
        # Removing Create plan is the user's choice: then the menu has none, and the first row is a question
        self.tasks("ask", "--set-questions", "-", stdin=json.dumps(qs[1:2]))
        self.assertEqual([q["key"] for q in self.tasks("ask", "--json", "--questions")], ["relevant"])
        self.assertIn("at least one", self.tasks("ask", "--set-questions", "-", stdin="[]", ok=False).stderr)

        self.assertFalse(self.tasks("ask", "--json", "--reset-questions")["custom"])
        self.assertEqual(self.tasks("ask", "--json", "--questions"), qs)
        # The defaults saved as they are keep no file, so a later change to them reaches the user
        self.assertFalse(self.tasks("ask", "--json", "--set-questions", "-", stdin=json.dumps(qs))["custom"])

    def test_a_task_without_a_session_then_do_task(self):
        log = self.fake_claude()
        out = self.tasks("ask", "--json", "--question", "relevant", "1")["asked"][0]
        call = self.calls(log, 1)[0]
        a = call["argv"]
        # In the checkout itself, no worktree made for a question
        self.assertEqual((call["cwd"], out["resumed"]), (str(self.repo), False))
        self.assertFalse(self.wt.exists())
        self.assertEqual(flag(a, "--permission-mode"), ["default"])
        self.assertIn("Bash(git log:*)", flag(a, "--allowedTools"))
        self.assertIn("Edit", flag(a, "--disallowedTools"))
        self.assertIn("task #1", a[a.index("--append-system-prompt") + 1])
        self.assertTrue(a[-1].startswith("Task #1 of Nightdrive Tasks: Redesign Tasks"))
        self.assertIn("Still relevant?", a[-1])
        self.done(out["session"])

        # Do task: the Ask session set aside, the work in a new one in its worktree, told the answer
        work = self.tasks("start", "--json", "1")
        call = self.calls(log, 2)[1]
        self.assertNotEqual(work["session"], out["session"])
        self.assertEqual((call["cwd"], work["resumed"]), (str(self.wt), False))
        self.assertIn("Asked about this task before", call["argv"][-1])
        self.assertIn("worktree of your own", call["argv"][-1])
        self.done(work["session"])
        # Its thread has both: the question first
        said = [t["text"] for t in self.tasks("thread", "--json", "1")["thread"] if t["kind"] == "text"]
        self.assertEqual(said, ["ok", "ok"])

        # Asked again: in the work's session now, resumed in its worktree, and a reply after it stays read-only
        again = self.tasks("ask", "--json", "--question", "next", "1")["asked"][0]
        call = self.calls(log, 3)[2]
        self.assertEqual((again["session"], again["resumed"], call["cwd"]), (work["session"], True, str(self.wt)))
        self.assertEqual(call["argv"][-1], "Next step? What is the smallest next step, and can it start right away?")
        self.done(work["session"])
        self.tasks("say", "1", "Split it then")
        self.assertEqual(flag(self.calls(log, 4)[3]["argv"], "--permission-mode"), ["default"])

    def test_no_worktree_keeps_the_session(self):
        self.tasks("folder", "--worktree", "off", "Nightdrive")
        log = self.fake_claude()
        sid = self.tasks("ask", "--json", "--text", "Is this big?", "1")["asked"][0]["session"]
        self.assertTrue(self.calls(log, 1)[0]["argv"][-1].endswith("Is this big?"))
        self.done(sid)
        work = self.tasks("start", "--json", "1")
        self.assertEqual((work["session"], work["resumed"]), (sid, True))
        a = self.calls(log, 2)[1]["argv"]
        self.assertEqual(flag(a, "--permission-mode"), ["auto"])
        # Ask's rules (change nothing) aren't the work's, in this turn or later ones: not from a record either (#5078)
        self.done(sid)
        self.tasks("say", "1", "Go on")
        for call in self.calls(log, 3)[1:]:
            self.assertNotIn("--append-system-prompt", call["argv"])
            self.assertEqual(flag(call["argv"], "--system-prompt-snapshot"), ["off"])

    def test_several_the_busy_ones_skipped(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Second")
        self.tasks("add", "--list", "Nightdrive", "--", "Third")
        self.tasks("done", "3")
        log = self.fake_claude()
        work_test.turns_end(self.home, 0)
        self.tasks("start", "1")
        self.calls(log, 1)
        out = self.tasks("ask", "--json", "--question", "split", "1", "2", "3")
        self.assertEqual([r["number"] for r in out["asked"]], [2])
        self.assertEqual([(s["task"], "working" in s["why"] or "done" in s["why"]) for s in out["skipped"]],
                         [("1", True), ("3", True)])
        self.assertIn("is working", self.tasks("ask", "--question", "split", "1", ok=False).stderr)
        self.tasks("stop", "1")

    def test_from_another_session_says_who(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Second")
        log = self.fake_claude()
        self.env.update(NIGHTDRIVE_TASK="2", CLAUDECODE="1")     # a task's session asks
        self.tasks("ask", "--question", "blocks", "1")
        self.assertIn("[From the session of task #2 Second", self.calls(log, 1)[0]["argv"][-1])
        self.assertIn("own task", self.tasks("ask", "--question", "blocks", "2", ok=False).stderr)
        # The window's are the user's: no line before
        del self.env["NIGHTDRIVE_TASK"], self.env["CLAUDECODE"]
        self.env["NIGHTDRIVE_TASKS_BY"] = "user"
        self.until(lambda: not self.tasks("runs", "--json")[self.tasks("show", "--json", "1")["session"]]["running"])
        self.tasks("ask", "--question", "blocks", "1")
        self.assertTrue(self.calls(log, 2)[1]["argv"][-1].startswith("What blocks it?"))



if __name__ == "__main__":
    unittest.main()
