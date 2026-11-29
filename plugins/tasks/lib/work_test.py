#!/usr/bin/env python3
"""TasksNew's data (tasksnew/PLAN.md): `python3 plugins/tasks/lib/work_test.py`. A task gets a number and is found by
it, goes inside another, the Dashboard's tasks come in with their numbers once, a project has a folder, and Do task
starts the session it records, in that folder, with the task's number in its name."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Work(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"))

    def tearDown(self):
        self.tmp.cleanup()

    def tasks(self, *argv, ok=True, stdin=None):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                           env=self.env, timeout=30, input=stdin)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
            return json.loads(p.stdout) if "--json" in argv else p.stdout
        return p

    def test_numbers_and_parent(self):
        a = self.tasks("add", "--json", "--list", "Nightdrive", "--", "Redesign Tasks")
        b = self.tasks("add", "--json", "--parent", "#1", "--", "Thick rows")
        self.assertEqual((a["number"], b["number"]), (1, 2))
        self.assertEqual(b["parent"], a["id"])
        self.assertEqual(b["list"], "Nightdrive")          # inside a task: in its list
        shown = self.tasks("show", "--json", "1")
        self.assertEqual([t["number"] for t in shown["tasks"]], [2])
        self.tasks("edit", "--json", "--parent", "", "2")
        self.assertEqual(self.tasks("show", "--json", "#1")["tasks"], [])
        self.assertIn("No task #9", self.tasks("show", "9", ok=False).stderr)
        self.assertIn("inside itself", self.tasks("edit", "--parent", "1", "1", ok=False).stderr)

    def test_note_file(self):
        self.tasks("add", "--", "Plan me")
        self.tasks("edit", "--note-file", "-", "1", stdin="# Plan\n\n- [ ] one\n")
        self.assertEqual(self.tasks("show", "--json", "1")["note"], "# Plan\n\n- [ ] one")

    def test_dashboard_import(self):
        f = self.home / "dash.json"
        f.write_text(json.dumps({"tasks": [
            {"id": 3174, "title": "Companion roadmap", "status": "open", "deadline": "2026-12-03"},
            {"id": 3183, "title": "Shell 1", "status": "open", "parent": 3174},
            {"id": 3183, "description": "Step one of [#3174](task:3174).",
             "items": [{"text": "Repo", "done": True}, {"text": "TestFlight", "done": False}]},
            {"id": 12, "title": "Old", "status": "done", "completed_at": "2026-10-01T08:00:00.000000Z"}]}))
        out = self.tasks("import-dashboard", "--json", str(f))
        self.assertEqual((out["added"], out["list"]), (3, "Dashboard"))
        shell = self.tasks("show", "--json", "3183")
        self.assertEqual(shell["note"], "Step one of #3174.\n\n- [x] Repo\n- [ ] TestFlight")
        self.assertEqual(self.tasks("show", "--json", "3174")["tasks"][0]["number"], 3183)
        self.assertTrue(self.tasks("show", "--json", "12")["done"])
        self.assertEqual(self.tasks("show", "--json", "3174")["due"], "2026-12-03")
        self.assertEqual(self.tasks("import-dashboard", "--json", str(f))["added"], 0)   # again: nothing twice
        self.assertEqual(self.tasks("add", "--json", "--", "New")["number"], 3184)       # new ones carry on above

    def test_start_records_the_session(self):
        self.tasks("add", "--list", "Nightdrive", "--", "Redesign Tasks")
        self.assertIn("no folder", self.tasks("start", "1", ok=False).stderr)
        project = self.home / "dotfiles"
        project.mkdir()
        self.tasks("folder", "Nightdrive", str(project))
        # terminal-or-claude replaced by one that writes down how it was called
        fake = self.home / "terminal"
        log = self.home / "argv.json"
        fake.write_text(f"#!{sys.executable}\nimport json, sys\njson.dump(sys.argv[1:], open({str(log)!r}, 'w'))\n")
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        code = ("import sys, runpy, pathlib; sys.path.insert(0, %r); import work; work.TERMINAL = pathlib.Path(%r); "
                "sys.argv = ['cli.py'] + sys.argv[1:]; import cli; cli.main(sys.argv[1:])") % (str(HERE), str(fake))
        p = subprocess.run([sys.executable, "-c", code, "start", "--json", "--plan", "1"], capture_output=True,
                           text=True, env=self.env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        for _ in range(50):
            if log.exists():
                break
            __import__("time").sleep(0.1)
        argv = json.loads(log.read_text())
        self.assertEqual(argv[argv.index("--dir") + 1], str(project))
        self.assertEqual(argv[argv.index("--name") + 1], "#1 Redesign Tasks")
        self.assertEqual(argv[argv.index("--session-id") + 1], out["session"])
        self.assertIn("--plan", argv)
        self.assertIn("Plan task #1", argv[-1])
        self.assertEqual(self.tasks("show", "--json", "1")["session"], out["session"])

    def test_thread_from_the_transcript(self):
        self.tasks("add", "--", "Talk")
        sid = "0b0b0b0b-1111-2222-3333-444444444444"
        ics = next((self.home / "tasks").glob("*/*.ics"))
        ics.write_text(ics.read_text().replace("END:VTODO", f"X-NIGHTDRIVE-SESSION:{sid}\r\nEND:VTODO"))
        folder = self.home / ".claude/projects/-home-x"
        folder.mkdir(parents=True)
        lines = [{"type": "user", "message": {"content": "Do task #1"}},
                 {"type": "assistant", "message": {"content": [{"type": "text", "text": "Done it.\n✅ Talked"}]}}]
        (folder / f"{sid}.jsonl").write_text("\n".join(json.dumps(l) for l in lines) + "\n")
        thread = self.tasks("thread", "--json", "1")["thread"]
        self.assertEqual([t["role"] for t in thread], ["user", "assistant"])
        self.assertEqual(self.tasks("show", "--json", "1")["last"], "✅ Talked")


if __name__ == "__main__":
    unittest.main()
