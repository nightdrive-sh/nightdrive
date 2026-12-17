#!/usr/bin/env python3
"""claude-write's settings from the launcher (#4755): an instruction starting with # is refused (the file reads such a
line as a comment, so it would leave In use and show under Examples), and changes made at once all stay (each read,
changed and wrote the whole file through one fixed .tmp: 20 at once kept one)."""

import json
import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "claude-write"


class ClaudeWrite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.env = {"HOME": str(self.home), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}

    def tearDown(self):
        self.tmp.cleanup()

    def run_cw(self, *args):
        return subprocess.run([str(SCRIPT), *args], env=self.env, capture_output=True, text=True, timeout=30)

    def instructions(self):
        return json.loads(self.run_cw("instructions").stdout)

    def test_hash_instruction_refused(self):
        run = self.run_cw("add", "#1 rule: be brief")
        self.assertEqual(run.returncode, 2)
        self.assertIn("can't start with #", run.stderr)
        self.assertNotIn("1 rule: be brief", self.instructions()["examples"])

    def test_plain_instruction_added(self):
        self.assertEqual(self.run_cw("add", "Rule 1: be brief").returncode, 0)
        self.assertIn("Rule 1: be brief", self.instructions()["on"])

    def test_parallel_blocks_all_kept(self):
        classes = [f"app{i}" for i in range(20)]
        with ThreadPoolExecutor(20) as pool:
            runs = list(pool.map(lambda c: self.run_cw("block", c), classes))
        self.assertEqual([r.returncode for r in runs], [0] * 20, [r.stderr for r in runs if r.returncode])
        settings = json.loads((self.home / ".local/state/nightdrive/claude-write.json").read_text())
        self.assertEqual(sorted(settings["blocked"]), sorted(classes))

    def test_parallel_settings_and_blocks(self):
        jobs = [("set", "model", "opus"), ("set", "terminals", "true")] + [("block", f"b{i}") for i in range(8)]
        with ThreadPoolExecutor(len(jobs)) as pool:
            runs = list(pool.map(lambda j: self.run_cw(*j), jobs))
        self.assertEqual([r.returncode for r in runs], [0] * len(jobs))
        settings = json.loads((self.home / ".local/state/nightdrive/claude-write.json").read_text())
        self.assertEqual((settings["model"], settings["terminals"]), ("opus", True))
        self.assertEqual(len(settings["blocked"]), 8)
        left = [p.name for p in (self.home / ".local/state/nightdrive").iterdir()]
        self.assertEqual(sorted(left), ["claude-write.json", "claude-write.json.lock"])   # no temp file left behind

    def test_parallel_instructions_all_kept(self):
        lines = [f"Rule {i}" for i in range(10)]
        with ThreadPoolExecutor(10) as pool:
            list(pool.map(lambda t: self.run_cw("add", t), lines))
        self.assertEqual(sorted(set(self.instructions()["on"]) & set(lines)), sorted(lines))


if __name__ == "__main__":
    unittest.main()
