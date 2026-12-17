#!/usr/bin/env python3
"""A session a terminal shows, or one Claude is kept in for a command in the background (#4708): run with
`.github/ci/check.py --test plugins/tasks/lib/held_session_test.py`. With work_test's fake Claude:
- a terminal shows the session: `tasks start` refuses and `tasks say` types into it (a fake typing, never the
  desktop's), no second Claude beside it;
- Claude held for its server and the account switched (a limit): the held one ends and a new one runs on the other
  account, as the reply says; an Ask turn is refused rather than ending the server for a question;
- the user's Done ends the held Claude and its command, which would run on in a removed worktree."""

import json
import os
import stat
import sys
import time
import unittest

from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import work_test  # noqa: E402


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:    # a zombie, not reaped by its parent yet, has ended all the same
        return Path(f"/proc/{pid}/stat").read_text().split(") ", 1)[1][0] != "Z"
    except (OSError, IndexError):
        return True


class Held(unittest.TestCase):
    setUp_, tearDown_, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def setUp(self):
        self.setUp_()
        self.sid = ""
        self.env["NIGHTDRIVE_TASKS_BY"] = "user"

    def tearDown(self):
        if self.sid and self.tasks("runs", "--json").get(self.sid, {}).get("background"):
            self.tasks("stop", "1")
        self.tearDown_()

    def held(self):
        return self.until(lambda: (r := self.tasks("runs", "--json").get(self.sid)) and r["background"]
                          and not r["running"] and r)

    def script(self, name, body):
        f = self.home / name
        f.write_text(f"#!{sys.executable}\n{body}")
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
        return f

    def test_a_terminal_takes_what_is_written(self):
        self.project()
        log = self.fakes()
        self.sid = self.tasks("start", "--json", "1")["session"]
        self.ended(self.sid, 1)
        row = {"id": self.sid, "address": "0xabc", "name": "#1 Redesign Tasks", "status": "idle"}
        self.fakes(live=[row])
        typed = self.home / "typed.json"
        self.env["NIGHTDRIVE_TASKS_TYPE"] = str(self.script(
            "type", f"import json, sys\nopen({str(typed)!r}, 'w').write(json.dumps(sys.argv[1:]))\n"))
        self.assertIn("open in a terminal", self.tasks("start", "1", ok=False).stderr)
        out = self.tasks("say", "--json", "1", "Is it done?")
        self.assertTrue(out["typed"])
        self.assertEqual(json.loads(typed.read_text()), ["0xabc", "Is it done?"])
        time.sleep(0.5)
        self.assertEqual(len(self.calls(log, 1)), 1, "a second Claude was started beside the terminal")

    def test_another_account_ends_the_held_claude(self):
        self.project()
        log = self.fakes()
        feature = self.home / ".claude-feature"
        (self.home / ".claude/projects").mkdir(parents=True)
        feature.mkdir()
        (feature / "projects").symlink_to(self.home / ".claude/projects")     # shared: it finds the conversation
        listed = json.dumps([{"name": "default", "dir": str(self.home / ".claude"), "default": True},
                             {"name": "feature", "dir": str(feature), "default": False}])
        self.env["NIGHTDRIVE_CLAUDE_ACCOUNTS"] = str(self.script("accounts", f"print({listed!r})\n"))
        self.env["FAKE_BACKGROUND"] = "60"
        self.sid = self.tasks("start", "--json", "1")["session"]
        self.held()
        first = self.calls(log, 1)[0]
        self.assertIsNone(first["conf"])
        # A question doesn't end the user's server
        self.assertIn("Stop it first", self.tasks("ask", "--text", "Why?", "1", ok=False).stderr)
        self.assertTrue(alive(first["pid"]))
        out = self.tasks("start", "--json", "--account", "feature", "1")
        self.assertEqual(out["account"], "feature")
        second = self.calls(log, 2)[1]
        self.assertEqual(second["conf"], str(feature))
        self.assertIn("--resume", second["argv"])
        self.assertNotEqual(second["pid"], first["pid"])
        self.until(lambda: not alive(first["pid"]))

    def test_done_ends_the_held_claude(self):
        self.project()
        log = self.fakes()
        self.env["FAKE_BACKGROUND"] = "60"
        self.sid = self.tasks("start", "--json", "1")["session"]
        self.held()
        pid = self.calls(log, 1)[0]["pid"]
        # Nor a terminal beside it: a second Claude in the conversation
        self.assertIn("Stop it first", self.tasks("terminal", "1", ok=False).stderr)
        self.tasks("done", "--anyway", "1")
        self.until(lambda: not alive(pid))
        r = self.tasks("runs", "--json")[self.sid]
        self.assertEqual((r["background"], r["running"]), ([], False))


if __name__ == "__main__":
    unittest.main()
