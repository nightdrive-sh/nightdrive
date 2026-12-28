#!/usr/bin/env python3
"""Waiting for other tasks (#4369, waits_for.py): `.github/ci/check.py --test plugins/tasks/lib/waits_for_test.py`.
Claude's done with --waits-for keeps the task ready but waiting: the row's waits_for lists the open ones; the user's
Done of the last one it waits for clears the field and makes it Ready again from that moment; edit sets and clears it;
bad numbers change nothing. The window's side (Status.js: "Waiting for #N", out of Needs you) runs in node when there."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# -I leaves the test's own folder off the path: windowjs runs Status.js under Node
sys.path.insert(0, str(HERE))
import windowjs  # noqa: E402


class WaitsFor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_")) and k != "CLAUDECODE"}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv, **env):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env={**self.env, **env}, timeout=30)

    def ok(self, *argv, **env):
        p = self.run_cli(argv[0], "--json", *argv[1:], **env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def row(self, n):
        return next(t for t in self.ok("list", "--view", "all")["tasks"] if t["number"] == n)

    def test_claudes_done_waits_until_the_others_are_done(self):
        a, b, c = (self.ok("add", x)["number"] for x in ("Needed", "Also needed", "Waits"))
        r = self.ok("done", str(c), "--waits-for", f"{a},#{b}", NIGHTDRIVE_MCP="1")
        self.assertEqual((r["ready"], r["waits_for"]), (True, [a, b]))
        self.assertIn(f"waiting for #{a}, #{b}", r["outcome"])
        before = self.row(c)["ready_at"]
        self.ok("done", str(a))
        self.assertEqual(self.row(c)["waits_for"], [b], "the one done drops out")
        time.sleep(1.1)
        self.ok("done", str(b))
        after = self.row(c)
        self.assertEqual((after["waits_for"], after["ready"], after["done"]), ([], True, False))
        self.assertGreater(after["ready_at"], before, "Ready again from the last one's Done")
        self.assertNotIn("WAITS-FOR", self.find_file(c).read_text(), "the field goes once it is let go")

    def test_a_task_done_elsewhere_holds_nothing(self):
        a, c = (self.ok("add", x)["number"] for x in ("Needed", "Waits"))
        self.ok("done", str(c), "--waits-for", str(a), NIGHTDRIVE_MCP="1")
        # Done on another computer: its file says so, no Done ran here
        f = self.find_file(a)
        f.write_text(f.read_text().replace("STATUS:NEEDS-ACTION", "STATUS:COMPLETED"))
        self.assertTrue(self.row(a)["done"])
        self.assertEqual(self.row(c)["waits_for"], [])

    def test_edit_sets_and_clears(self):
        a, c = (self.ok("add", x)["number"] for x in ("Needed", "Waits"))
        self.assertEqual(self.ok("edit", str(c), "--waits-for", str(a))["waits_for"], [a])
        self.assertEqual(self.ok("edit", str(c), "--waits-for")["waits_for"], [])
        # Claude's done again without it clears it too: its latest word counts
        self.ok("done", str(c), "--waits-for", str(a), NIGHTDRIVE_MCP="1")
        self.assertEqual(self.ok("done", str(c), NIGHTDRIVE_MCP="1")["waits_for"], [])

    def test_bad_numbers_change_nothing(self):
        c = self.ok("add", "Waits")["number"]
        for bad in ("999", str(c), "abc"):
            p = self.run_cli("done", "--json", str(c), "--waits-for", bad, NIGHTDRIVE_MCP="1")
            self.assertNotEqual(p.returncode, 0, bad)
        self.assertEqual(self.row(c)["ready"], False)
        p = self.run_cli("done", str(self.ok("add", "x")["number"]), "--waits-for", str(c))
        self.assertNotEqual(p.returncode, 0, "the user's Done takes no --waits-for")

    def find_file(self, n):
        for f in (self.home / "tasks").rglob("*.ics"):
            if f"X-NIGHTDRIVE-NUMBER:{n}\r\n" in f.read_text() or f"X-NIGHTDRIVE-NUMBER:{n}\n" in f.read_text():
                return f
        raise AssertionError(f"no file for #{n}")

    @unittest.skipUnless(shutil.which("node"), "node runs Status.js")
    def test_window_state(self):
        src = windowjs.script("Status.js")
        js = src + """
const t = { id: "a", ready: true, done: false, waits_for: [12, 13], session: "" };
const st = state(t, [], {}, {});
const free = state(Object.assign({}, t, { waits_for: [] }), [], {}, {});
console.log(JSON.stringify([st.kind, stateLabel(st, st.kind), needsYou(t, st, "2026-12-03T10:00"),
                            free.kind, needsYou(t, free, "2026-12-03T10:00")]));
"""
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), ["waits", "Waiting for #12, #13", False, "ready", True])


if __name__ == "__main__":
    unittest.main()
