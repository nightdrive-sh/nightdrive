#!/usr/bin/env python3
"""What sessions track on a task (#3878, track.py): run with `.github/ci/check.py --test plugins/tasks/lib/track_test.py`.
Why a task waits is set, shown in the rows and cleared (by hand, and by done); the note is added to without being
rewritten, a release's checkbox lines staying one list; --since gives the tasks done since then; --note-chars cuts
the notes; show gives a task whole with its waiting inner tasks."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Track(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(home / "tasks"), XDG_STATE_HOME=str(home / "state"),
                        XDG_CONFIG_HOME=str(home / "config"), NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env=self.env, timeout=30)

    def ok(self, *argv):
        p = self.run_cli(argv[0], "--json", *argv[1:])
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def refused(self, *argv):
        p = self.run_cli(*argv)
        self.assertEqual(p.returncode, 1, p.stdout)
        return p.stderr

    def test_waiting(self):
        t = self.ok("add", "--list", "Work", "--waiting", "  the commit   waits ", "Ship it")
        self.assertEqual(t["waiting"], "the commit waits")
        self.assertEqual(self.ok("edit", "--waiting", "", str(t["number"]))["waiting"], "")
        self.ok("edit", "--waiting", "a test on the Mac", str(t["number"]))
        self.assertEqual(self.ok("list")["tasks"][0]["waiting"], "a test on the Mac")
        # The user's Done on a task that waits asks first (#4303): --anyway is their yes
        self.assertEqual(self.ok("done", "--anyway", str(t["number"]))["waiting"], "", "a task done waits for nothing")
        self.assertIn("255", self.refused("edit", "--waiting", "x" * 256, str(t["number"])))

    def test_waiting_at(self):
        """When it began to wait (#4083: Needs you's order): new words keep it, clearing drops it"""
        t = self.ok("add", "--list", "Work", "--waiting", "the commit waits", "Ship it")
        at = t["waiting_at"]
        self.assertRegex(at, r"^\d{8}T\d{6}Z$")
        self.assertEqual(self.ok("edit", "--waiting", "a test on the Mac", str(t["number"]))["waiting_at"], at)
        self.assertEqual(self.ok("edit", "--waiting", "", str(t["number"]))["waiting_at"], "")
        self.assertEqual(self.ok("add", "--list", "Work", "Not waiting")["waiting_at"], "")

    def test_waiting_at_of_an_old_task(self):
        """One set waiting before the stamp was kept has its last change for the best guess"""
        sys.path.insert(0, str(HERE))
        import ics
        import track
        t = ics.Task.new("Old")
        t.set(track.WAITING, "your yes")
        t.set("LAST-MODIFIED", "20261130T080000Z")
        self.assertEqual(track.waiting_at(t), "20261130T080000Z")
        track.set_waiting(t, "", by=0)
        self.assertEqual((track.waiting_at(t), t.get(track.WAITING_AT)), ("", ""))

    def test_waiting_by(self):
        """A waiting set from another task's session names that task (#3904); its own session's, or none, doesn't"""
        own = self.ok("add", "Run")
        other = self.ok("add", "Ship it")
        self.env["NIGHTDRIVE_TASK"] = str(own["number"])
        t = self.ok("edit", "--waiting", "the commit waits", str(other["number"]))
        self.assertEqual(t["waiting_by"], own["number"])
        rows = {r["number"]: r for r in self.ok("list")["tasks"]}
        self.assertEqual(rows[other["number"]]["waiting_by"], own["number"])
        self.assertEqual(self.ok("edit", "--waiting", "your yes", str(own["number"]))["waiting_by"], 0, "its own")
        self.assertEqual(self.ok("edit", "--waiting", "", str(other["number"]))["waiting_by"], 0, "cleared with it")
        self.ok("edit", "--waiting", "the commit waits", str(other["number"]))
        self.assertEqual(self.ok("done", "--anyway", str(other["number"]))["waiting_by"], 0, "done waits for nothing")
        added = self.ok("add", "--waiting", "a test", "Inner")
        self.assertEqual(added["waiting_by"], own["number"])
        del self.env["NIGHTDRIVE_TASK"]
        self.assertEqual(self.ok("edit", "--waiting", "a test", added["id"])["waiting_by"], 0, "no session's task")

    def test_waiting_undo(self):
        t = self.ok("add", "Ship it")
        sid = self.ok("edit", "--waiting", "your yes", t["id"])["undo"]
        self.ok("restore", sid)
        self.assertEqual(self.ok("list")["tasks"][0]["waiting"], "")

    def test_note_append(self):
        t = self.ok("add", "--note", "Release lines:", "Release 1.0")
        n = str(t["number"])
        self.ok("edit", "--note-append", "- [ ] One (#2 abc)", n)
        self.ok("edit", "--note-append", "- [ ] Two (#3 def)", n)
        note = self.ok("edit", "--note-append", "Decided: short lines.", n)["note"]
        self.assertEqual(note, "Release lines:\n\n- [ ] One (#2 abc)\n- [ ] Two (#3 def)\n\nDecided: short lines.")
        empty = self.ok("add", "Empty")
        self.assertEqual(self.ok("edit", "--note-append", "First", empty["id"])["note"], "First")
        self.assertIn("Nothing to add", self.refused("edit", "--note-append", "  ", n))
        self.assertIn("not both", self.refused("edit", "--note", "x", "--note-append", "y", n))

    def test_since_and_note_chars(self):
        a = self.ok("add", "--note", "a long note about it", "A")
        self.ok("add", "B")
        self.ok("done", a["id"])
        done = self.ok("list", "--since", "2000-01-01", "--note-chars", "6")["tasks"]
        self.assertEqual([r["title"] for r in done], ["A"])
        self.assertEqual(done[0]["note"], "a long…")
        self.assertEqual(self.ok("list", "--since", "2999-01-01")["tasks"], [])
        self.assertIn("Since when", self.refused("list", "--since", "yesterday"))

    def test_show_whole(self):
        up = self.ok("add", "--note", "the plan", "Project")
        self.ok("add", "--parent", str(up["number"]), "--waiting", "pick a colour", "Inner")
        whole = self.ok("show", "#%d" % up["number"])
        self.assertEqual(whole["note"], "the plan")
        self.assertEqual([(r["title"], r["waiting"]) for r in whole["tasks"]], [("Inner", "pick a colour")])


if __name__ == "__main__":
    unittest.main()
