#!/usr/bin/env python3
"""A run's last end (#3989, runs.last_end): read from the events file's end backwards, a block at a time, so `tasks
runs --json` (every 2 s while Tasks shows) no longer parses megabytes. The end found must be the last one, also when it
lies blocks back or straddles a block's start, and none in a turn still running its first. Each case runs in a child
with a throwaway home, as runs reads its folder on import."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class LastEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"))
        self.runs = self.home / "state/nightdrive/tasks/runs"
        self.runs.mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, events):
        (self.runs / "s1.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")

    def ask(self, expr, block=None):
        code = f"""
import json, sys
sys.path.insert(0, {str(HERE)!r})
import runs
{f'runs.BLOCK = {block}' if block else ''}
print(json.dumps({expr}))
"""
        out = subprocess.run([sys.executable, "-I", "-c", code], env=self.env, check=True, capture_output=True, text=True)
        return json.loads(out.stdout)

    def turn(self, n, size=200):
        """A turn's events: its start, Claude's lines (a word in them names the end, as a message may) and its end"""
        return [{"type": "nightdrive_turn", "at": n},
                *({"type": "assistant", "text": f"nightdrive_end {'x' * size}"} for _ in range(5)),
                {"type": "nightdrive_end", "status": "done", "message": f"turn {n}", "at": n}]

    def test_none(self):
        self.assertEqual(self.ask("runs.last_end('s1')"), {})
        self.write([{"type": "nightdrive_turn", "at": 1}, {"type": "assistant", "text": "hi"}])
        self.assertEqual(self.ask("runs.last_end('s1')"), {})

    def test_last_of_several(self):
        self.write(self.turn(1) + self.turn(2) + self.turn(3))
        for block in (None, 7, 64, 300):                # one read, and lines cut at every place
            self.assertEqual(self.ask("runs.last_end('s1')", block)["message"], "turn 3", block)

    def test_end_blocks_back(self):
        # A third turn runs: its many lines stand after the second's end
        events = self.turn(1) + self.turn(2) + [{"type": "nightdrive_turn", "at": 3}]
        events += [{"type": "assistant", "text": "y" * 500} for _ in range(50)]
        self.write(events)
        self.assertEqual(self.ask("runs.last_end('s1')", 256)["message"], "turn 2")

    def test_ended_since_and_state(self):
        self.write(self.turn(5) + self.turn(9))
        self.assertTrue(self.ask("runs.ended_since('s1', 9)"))
        self.assertFalse(self.ask("runs.ended_since('s1', 10)"))
        st = self.ask("runs.state('s1')")
        self.assertEqual((st["status"], st["message"], st["at"]), ("done", "turn 9", 9))

    def test_broken_line(self):
        # A half-written last line (a turn ending as it is read) is passed over
        self.write(self.turn(1))
        with open(self.runs / "s1.jsonl", "a", encoding="utf-8") as f:
            f.write('{"type": "nightdrive_end", "sta')
        self.assertEqual(self.ask("runs.last_end('s1')")["message"], "turn 1")


if __name__ == "__main__":
    unittest.main()
