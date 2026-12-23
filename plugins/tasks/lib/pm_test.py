#!/usr/bin/env python3
"""A project's own project manager (#3886, pm.py): run with `.github/ci/check.py --test plugins/tasks/lib/pm_test.py`.
Its turns have the PM's rules as their system prompt and what the user wrote as the message, in the project's folder,
named "NAME PM"; later ones resume it; it shows in the sessions bar as its project's; Do task asks a task to report to it once it exists; a
report says who wrote, and the PM's own messages say they are its. Claude Code and the terminals are fakes
(work_test.py's, handoff_test.py's)."""

import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import work_test  # noqa: E402


class Pm(unittest.TestCase):
    # The other tests' helpers, their classes not bound to a name here: unittest would run their tests again
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def test_none_until_started(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Redesign Tasks")
        self.assertEqual(self.tasks("pm", "--json", "show", "Nightdrive")["session"], "")
        self.assertIn("no project manager", self.tasks("pm", "message", "Nightdrive", "Hi", ok=False).stderr)
        self.assertEqual(self.tasks("pm", "asks", "Nightdrive").strip(), "first Nightdrive")
        # No folder: it says so, and no session is kept for it
        self.assertIn("no folder", self.tasks("pm", "start", "Nightdrive", ok=False).stderr)
        self.assertEqual(self.tasks("pm", "--json", "show", "Nightdrive")["session"], "")

    def test_turns_and_the_sessions_bar(self):
        project = self.project()
        log = self.fakes()
        out = self.tasks("pm", "--json", "start", "Nightdrive", "Let's", "plan")
        self.assertFalse(out["resumed"])
        first = self.calls(log, 1)[0]
        a = first["argv"]
        lid = self.tasks("pm", "--json", "show", "Nightdrive")["id"]
        self.assertEqual((first["cwd"], first["task"], first["pm"]), (str(project), None, lid))
        self.assertEqual(a[a.index("-n") + 1], "Nightdrive PM")
        # Its rules as the system prompt, so the conversation begins with what the user wrote
        self.assertTrue(a[a.index("--append-system-prompt") + 1].startswith("You are the project manager of Nightdrive"))
        self.assertEqual(a[-1], "Let's plan")
        sid = out["session"]
        self.ended(sid, 1)
        shown = self.tasks("pm", "--json", "show", "Nightdrive")
        self.assertEqual((shown["session"], shown["name"], shown["last"]), (sid, "Nightdrive PM", "ok"))
        self.assertEqual([l["role"] for l in shown["thread"]], ["assistant"])
        # The user's next line resumes it
        self.assertFalse(self.tasks("pm", "--json", "say", "Nightdrive", "Next")["queued"])
        a = self.calls(log, 2)[1]["argv"]
        self.assertEqual((a[a.index("--resume") + 1], a[-1]), (sid, "Next"))
        self.assertIn("--append-system-prompt", a)          # on every turn: nothing of it is kept
        self.ended(sid, 2)
        # Written while the pane showed a session it no longer has: a turn, not typed in that one's terminal (#5776)
        self.assertFalse(self.tasks("pm", "--json", "--address", "0x1", "--session", "gone", "say", "Nightdrive", "Third")["typed"])
        self.assertEqual(self.calls(log, 3)[2]["argv"][-1], "Third")
        self.ended(sid, 3)
        # In the sessions bar as its project's: no task, the project's name
        rows = self.tasks("runs", "--sessions", "--json")
        self.assertEqual([(r["task"], r["project"], r["name"], r["id"]) for r in rows],
                         [(0, "Nightdrive", "Nightdrive PM", sid)])

    def test_reports_both_ways(self):
        self.project()
        log = self.fakes()
        # Do task asks for a report only once the project has a PM
        task_sid = self.tasks("start", "--json", "1")["session"]
        self.assertNotIn("tasks_pm_message", self.calls(log, 1)[0]["argv"][-1])
        self.ended(task_sid, 1)
        pm_sid = self.tasks("pm", "--json", "start", "Nightdrive")["session"]
        self.calls(log, 2)
        self.ended(pm_sid, 1)
        self.tasks("add", "--list", "Nightdrive", "--", "Second")
        self.tasks("start", "2")
        self.assertIn("report to it with tasks_pm_message Nightdrive", self.calls(log, 3)[2]["argv"][-1])
        # Task #1's report, with who wrote it
        self.env["NIGHTDRIVE_TASK"] = "1"
        self.assertEqual(self.tasks("pm", "--json", "message", "Nightdrive", "Done: abc123")["delivered"], "turn")
        a = self.calls(log, 4)[3]["argv"]
        self.assertEqual((a[a.index("--resume") + 1], a[-1]), (pm_sid, "[From the session of task #1 Redesign Tasks: "
                         "answer it with tasks_message 1.]\n\nDone: abc123"))
        self.ended(pm_sid, 2)
        # The sessions bar (#3981): the report didn't make task #1 the PM's opener (the PM leads, it isn't under the
        # task), and each task's session names its PM, also #1's, which nobody opened (Do task)
        bar = self.tasks("runs", "--sessions", "--pms", "--json")
        rows = {r["id"]: r for r in bar["rows"]}
        self.assertEqual((rows[pm_sid]["openerName"], rows[pm_sid]["pmName"]), ("", ""))
        self.assertEqual((rows[task_sid]["openerName"], rows[task_sid]["pmName"]), ("", "Nightdrive PM"))
        self.assertEqual((bar["pms"][task_sid], bar["pms"]["#1"], bar["pms"]["#2"]), ("Nightdrive PM",) * 3)
        self.assertNotIn(pm_sid, bar["pms"])
        self.assertEqual(self.tasks("runs", "--sessions", "--json"), bar["rows"])
        # The PM's own message to a task says it is the PM's; not to itself
        del self.env["NIGHTDRIVE_TASK"]
        self.env["NIGHTDRIVE_PM"] = self.tasks("pm", "--json", "show", "Nightdrive")["id"]
        self.assertIn("itself", self.tasks("pm", "message", "Nightdrive", "Hi", ok=False).stderr)
        self.ended(task_sid, 1)
        self.tasks("message", "1", "Next, please")
        a = self.calls(log, 5)[4]["argv"]
        self.assertEqual(a[-1], "[From Nightdrive's project manager: answer it with tasks_pm_message Nightdrive.]"
                                "\n\nNext, please")

    def test_a_new_session_and_back(self):
        """#3940: New session ends the one it has, kept among the earlier ones; the next line starts another, whose
        system prompt says where the project stands and where the last one's transcript is; back takes one up again"""
        self.project()
        self.tasks("edit", "--waiting", "Pick a colour", "1")
        log = self.fakes()
        old = self.tasks("pm", "--json", "start", "Nightdrive", "Plan it")["session"]
        self.ended(old, 1)
        work_test.turns_end(self.home, 1)
        self.tasks("pm", "say", "Nightdrive", "More")
        self.assertIn("Stop it first", self.tasks("pm", "new", "Nightdrive", ok=False).stderr)
        work_test.turns_end(self.home, 9)
        self.ended(old, 2)
        self.assertEqual(self.tasks("pm", "--json", "new", "Nightdrive")["session"], old)
        shown = self.tasks("pm", "--json", "show", "Nightdrive")
        self.assertEqual((shown["session"], shown["earlier"]), ("", 1))
        self.assertEqual([(r["session"], r["last"]) for r in self.tasks("pm", "--json", "earlier", "Nightdrive")["sessions"]],
                         [(old, "ok")])
        # The next line starts a new session: what the user wrote is its message, where things stand its system prompt
        new = self.tasks("pm", "--json", "say", "Nightdrive", "Hello")["session"]
        self.assertNotEqual(new, old)
        a = self.calls(log, 3)[2]["argv"]
        self.assertNotIn("--resume", a)
        self.assertEqual(a[-1], "Hello")
        system = a[a.index("--append-system-prompt") + 1]
        self.assertTrue(system.startswith("You are the project manager of Nightdrive"))
        self.assertIn("Waiting for the user:\n- #1 Redesign Tasks: Pick a colour", system)
        self.assertIn(f"/{old}.jsonl", system)
        self.ended(new, 1)
        # The same on its next turn, which gives it whole again
        self.tasks("pm", "say", "Nightdrive", "Next")
        a = self.calls(log, 4)[3]["argv"]
        self.assertEqual(a[a.index("--append-system-prompt") + 1], system)
        self.ended(new, 2)
        # Back to the old one: the new one goes among the earlier ones
        self.assertIn("isn't an earlier session", self.tasks("pm", "back", "Nightdrive", new, ok=False).stderr)
        self.tasks("pm", "back", "Nightdrive", old)
        self.assertEqual(self.tasks("pm", "--json", "show", "Nightdrive")["session"], old)
        self.assertEqual([r["session"] for r in self.tasks("pm", "--json", "earlier", "Nightdrive")["sessions"]], [new])

    def test_end_session(self):
        """#4041: End session leaves the project without a PM (its pane shows Start) and its tile leaves the sessions
        bar; a running turn ends with it only with --stop; Earlier sessions keeps it"""
        self.project()
        log = self.fakes()
        sid = self.tasks("pm", "--json", "start", "Nightdrive", "Plan it")["session"]
        self.ended(sid, 1)
        self.env["FAKE_SLEEP"] = "30"
        self.tasks("pm", "say", "Nightdrive", "More")
        self.calls(log, 2)
        self.assertIn("--stop", self.tasks("pm", "end", "Nightdrive", ok=False).stderr)
        self.assertEqual(self.tasks("pm", "--json", "show", "Nightdrive")["session"], sid)
        out = self.tasks("pm", "--json", "--stop", "end", "Nightdrive")
        self.assertEqual((out["session"], out["stopped"]), (sid, True))
        shown = self.tasks("pm", "--json", "show", "Nightdrive")
        self.assertEqual((shown["session"], shown["earlier"]), ("", 1))
        self.assertEqual(self.tasks("runs", "--sessions", "--json"), [])
        self.assertIn("no project manager", self.tasks("pm", "end", "Nightdrive", ok=False).stderr)
        self.tasks("pm", "back", "Nightdrive", sid)
        self.assertEqual(self.tasks("pm", "--json", "show", "Nightdrive")["session"], sid)

    def test_rules_name_only_tools_a_host_has(self):
        """#4622: a PM on another computer gets the same rules, and has no `tasks` command there, only
        remote_calls.TOOLS"""
        import pm
        import remote
        import remote_calls
        rules = pm.PROMPT.format(name="App", quoted="App")
        self.assertNotIn("`tasks ", rules)
        named = set(re.findall(r"\btasks_[a-z_]+", rules))
        self.assertIn("tasks_run", named)
        self.assertEqual(named - set(remote_calls.TOOLS), set())
        self.assertEqual(remote.remote_spec({"dir": "h:/srv/app", "system": rules})["system"], rules)


if __name__ == "__main__":
    unittest.main()
