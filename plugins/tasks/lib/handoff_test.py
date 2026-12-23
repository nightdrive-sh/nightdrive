#!/usr/bin/env python3
"""One session handing work to another through Tasks (#3868, handoff.py): run with `.github/ci/check.py --test
plugins/tasks/lib/handoff_test.py`. tasks_run starts a run inside Tasks on Opus at medium with its first message,
keeps its folder, model and effort for the turns after, goes on with an ended session, and opens it in a terminal
when asked; tasks_message says who wrote, waits while a turn runs and resumes an ended one; neither touches the
caller's own task, a running turn or a terminal waiting for an answer; a question with choices gets its answers
back in its input; Access's key is the project.
Claude Code, the terminal and the list of terminal sessions are fakes (work_test.py's Claude)."""

import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import work_test  # noqa: E402
sys.path.insert(0, str(HERE.parents[2] / "config/companion/lib"))
import transcript  # noqa: E402  (the thread, as work.thread reads it)


class Handoff(unittest.TestCase):
    # work_test's helpers, its class not bound to a name here: unittest would run its tests a second time
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))

    def fakes(self, live=None):
        """Claude, a terminal that writes down its argv, and claude-sessions printing live (the terminals' sessions)"""
        self.env["NIGHTDRIVE_TASKS_NO_SIGNALS"] = "1"
        log = self.fake_claude()
        for name, body in (("terminal", f"import json, sys\nopen({str(self.home / 'terminal.json')!r}, 'w').write(json.dumps(sys.argv[1:]))\n"),
                           ("live", f"print({json.dumps(json.dumps(live or []))})\n")):
            f = self.home / name
            f.write_text(f"#!{sys.executable}\n{body}")
            f.chmod(f.stat().st_mode | stat.S_IEXEC)
        self.env["NIGHTDRIVE_TASKS_TERMINAL"] = str(self.home / "terminal")
        self.env["NIGHTDRIVE_TASKS_LIVE"] = str(self.home / "live")
        return log

    def ended(self, sid, turns):
        return self.until(lambda: (r := self.tasks("runs", "--json").get(sid)) and not r["running"]
                          and sum(1 for e in self.events(sid) if e.get("type") == "nightdrive_end") >= turns)

    def events(self, sid):
        f = Path(self.env["XDG_STATE_HOME"]) / f"nightdrive/tasks/runs/{sid}.jsonl"
        return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []

    def test_run_message_and_its_settings(self):
        self.project()
        log = self.fakes()
        worktree = self.home / "dotfiles-new"
        worktree.mkdir()
        out = self.tasks("run", "--json", "--message", "Build the tools first.", "--dir", str(worktree), "1")
        self.assertEqual((out["model"], out["effort"], out["dir"], out["resumed"]), ("opus", "medium", str(worktree), False))
        first = self.calls(log, 1)[0]
        a = first["argv"]
        self.assertEqual(first["cwd"], str(worktree))
        self.assertEqual((a[a.index("--model") + 1], a[a.index("--effort") + 1]), ("opus", "medium"))
        self.assertEqual(a[a.index("--permission-mode") + 1], "auto")
        self.assertTrue(a[-1].startswith("Task #1 of Nightdrive Tasks: Redesign Tasks"))
        self.assertTrue(a[-1].endswith("\n\nBuild the tools first."))
        sid = out["session"]
        self.ended(sid, 1)

        # A message from task #2's session resumes it, in the worktree, on the same model
        self.tasks("add", "--list", "Nightdrive", "--", "Project")
        self.env["NIGHTDRIVE_TASK"] = "2"
        self.assertEqual(self.tasks("message", "--json", "1", "Done?")["delivered"], "turn")
        second = self.calls(log, 2)[1]
        a = second["argv"]
        self.assertEqual((second["cwd"], a[a.index("--resume") + 1], a[a.index("--model") + 1]), (str(worktree), sid, "opus"))
        self.assertEqual(a[-1], "[From the session of task #2 Project: answer it with tasks_message 2.]\n\nDone?")
        self.ended(sid, 2)
        # The sessions bar groups the run beside the session that opened it
        self.assertEqual(self.tasks("runs", "--sessions", "--json")[0]["openerName"], "#2 Project")
        # and keeps it there after the user answers from the window
        del self.env["NIGHTDRIVE_TASK"]
        self.tasks("say", "1", "Thanks")
        self.calls(log, 3)
        self.ended(sid, 3)
        self.assertEqual(self.tasks("runs", "--sessions", "--json")[0]["openerName"], "#2 Project")
        self.env["NIGHTDRIVE_TASK"] = "2"

        # tasks_run again goes on with it, with what was given now; a folder can't move a conversation
        self.assertIn("works in", self.tasks("run", "--dir", str(self.home), "1", ok=False).stderr)
        self.assertTrue(self.tasks("run", "--json", "--effort", "high", "1")["resumed"])
        a = self.calls(log, 4)[3]["argv"]
        self.assertEqual((a[a.index("--effort") + 1], a[-1]), ("high", "Go on with task #1."))
        # Not one's own task
        self.assertIn("own task", self.tasks("run", "2", ok=False).stderr)
        self.assertIn("own task", self.tasks("message", "2", "Hi", ok=False).stderr)

    def test_while_a_turn_runs(self):
        self.project()
        log = self.fakes()
        work_test.turns_end(self.home, 0)
        sid = self.tasks("run", "--json", "1")["session"]
        self.calls(log, 1)
        self.assertIn("tasks_message", self.tasks("run", "1", ok=False).stderr)
        # From a named Claude Code session: the test's process is cli.py's parent
        sessions = self.home / ".claude/sessions"
        sessions.mkdir(parents=True)
        (sessions / f"{os.getpid()}.json").write_text(json.dumps({"pid": os.getpid(), "name": "Test PM"}))
        # Given to the running turn at once, read in at its next step (#4308): no turn of its own
        self.until(lambda: (r := self.tasks("runs", "--json")[sid]) and r["running"])
        self.assertEqual(self.tasks("message", "--json", "1", "Also this")["delivered"], "sent")
        absorbed = log.with_name("absorbed.jsonl")
        self.until(absorbed.exists)
        self.assertEqual(json.loads(absorbed.read_text()),
                         '[From the Claude session "Test PM": answer it with SendMessage to "Test PM".]\n\nAlso this')
        work_test.turns_end(self.home, 1)
        self.ended(sid, 1)
        self.assertEqual(len(self.calls(log, 1)), 1)

    def test_terminal(self):
        self.project()
        self.tasks("add", "--list", "Nightdrive", "--", "Second")
        self.assertIn("no session", self.tasks("message", "2", "Hi", ok=False).stderr)
        self.fakes()
        out = self.tasks("run", "--json", "--terminal", "--plan", "--message", "Look first.", "2")
        done = self.home / "terminal.json"     # the terminal starts apart from the command
        argv = json.loads(self.until(lambda: done.exists() and done.read_text()))
        self.assertEqual(argv[argv.index("--session-id") + 1], out["session"])
        for flag in ("--background", "--plan"):
            self.assertIn(flag, argv)
        self.assertEqual((argv[argv.index("--model") + 1], argv[argv.index("--task") + 1]), ("opus", "2"))
        self.assertTrue(argv[-1].endswith("Look first."))
        # While a terminal shows it: tasks_run refuses, tasks_message won't type into one waiting for an answer
        row = {"id": out["session"], "address": "0xabc", "name": "#2 Second", "status": "waiting"}
        self.fakes(live=[row])
        self.assertIn("open in a terminal", self.tasks("run", "2", ok=False).stderr)
        self.assertIn("waits for the user's answer", self.tasks("message", "2", "Hi", ok=False).stderr)

    def test_a_question_with_choices(self):
        # AskUserQuestion comes to permit.py as Allow or Deny would; its answers go back in its input
        self.project()
        log = self.fakes()
        work_test.turns_end(self.home, 0)                  # a question only lives while its turn runs (stopped at the end)
        # The queue itself (#4508): a running turn would take what is written within its POLL (#4308) and race
        # permit.py for it, so "written before the question" below got one message or both, about 1 run in 3
        self.env["NIGHTDRIVE_TASKS_QUEUE_ONLY"] = "1"
        sid = self.tasks("run", "--json", "1")["session"]
        self.calls(log, 1)
        runs = Path(self.env["XDG_STATE_HOME"]) / "nightdrive/tasks/runs"
        mcp = subprocess.Popen([sys.executable, str(HERE / "permit.py"), sid], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, text=True, env={**self.env, "NIGHTDRIVE_RUNS": str(runs)})
        asked = {"questions": [{"question": "A or B?", "options": [{"label": "A"}, {"label": "B"}]},
                               {"question": "Colour?", "options": [{"label": "Red"}, {"label": "Blue"}]}]}
        def rpc(mid, method, params):
            mcp.stdin.write(json.dumps({"jsonrpc": "2.0", "id": mid, "method": method, "params": params}) + "\n")
            mcp.stdin.flush()

        def ask(mid, wait=True):
            rpc(mid, "tools/call", {"name": "ask", "arguments": {"tool_name": "AskUserQuestion", "input": asked}})
            if wait:
                self.until(lambda: self.tasks("runs", "--json")[sid]["ask"])
        rpc(1, "initialize", {"protocolVersion": "2025-06-18"})
        mcp.stdout.readline()
        ask(2)
        self.assertEqual(self.tasks("runs", "--sessions", "--json")[0]["waitingFor"], "input needed")
        self.assertIn("give the answer", self.tasks("permit", "1", "allow", ok=False).stderr)
        self.assertIn("one answer each", self.tasks("permit", "--answer", "B", "1", "allow", ok=False).stderr)
        self.tasks("permit", "--answer", "B", "--answer", "Blue", "1", "allow")
        verdict = json.loads(json.loads(mcp.stdout.readline())["result"]["content"][0]["text"])
        self.assertEqual(verdict["updatedInput"], dict(asked, answers={"A or B?": "B", "Colour?": "Blue"}))

        # Written in the message field in place of the two choices (#3929): not each question's answer, but your
        # words, which Claude reads, and the thread shows as yours: the texts of its lines, as those words may hold
        # other sessions' messages, each a line of its own (#3993)
        def thread_lines(v):
            return [line["text"] for line in transcript._answered({}, {"is_error": True, "content": v["message"]})]
        ask(3)
        self.assertIn("go with deny", self.tasks("permit", "--say", ".", "1", "allow", ok=False).stderr)
        self.tasks("permit", "--say=-. wake up", "1", "deny")
        verdict = json.loads(json.loads(mcp.stdout.readline())["result"]["content"][0]["text"])
        self.assertEqual((verdict["behavior"], "updatedInput" in verdict), ("deny", False))
        self.assertIn("\n\n-. wake up\n\n", verdict["message"])
        self.assertEqual(thread_lines(verdict), ["-. wake up"])

        # Written while the turn worked, before the question: Claude gets it with the question, not after the turn
        self.tasks("say", "1", "List them first")
        self.tasks("say", "1", "then I pick")
        ask(4, wait=False)
        verdict = json.loads(json.loads(mcp.stdout.readline())["result"]["content"][0]["text"])
        self.assertEqual(verdict["behavior"], "deny")
        self.assertEqual(thread_lines(verdict), ["List them first\n\nthen I pick"])
        self.assertEqual(self.tasks("runs", "--json")[sid]["queued"], 0)       # taken: the next turn won't repeat it
        self.assertIsNone(self.tasks("runs", "--json")[sid]["ask"])            # and no card was shown
        mcp.stdin.close()
        mcp.stdout.close()
        mcp.wait(timeout=10)
        self.tasks("stop", "1")

    def test_access_key_is_the_project(self):
        self.tasks("add", "--list", "Cold Start '74", "--", "Level")
        self.assertEqual(self.tasks("asks", "1").strip(), "first Cold Start '74")


if __name__ == "__main__":
    unittest.main()
