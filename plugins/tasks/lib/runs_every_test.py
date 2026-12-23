#!/usr/bin/env python3
"""runs.every() (#5782): one look at the folder, state() only for a session with something live, and the others' last
end kept on disk (run_ends.py). Its answer must be what state() of each session says, whatever the kept ends hold: a
run cut off mid-turn, one on another computer (whose mirror a poll revives), one written to, one whose events changed.
Each case runs in a child with a throwaway home, as runs reads its folder on import."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TURN = {"type": "nightdrive_turn", "at": 5}


def end(at, status="done", message=""):
    return {"type": "nightdrive_end", "status": status, "message": message, "at": at}


class Every(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"))
        self.runs = self.home / "state/nightdrive/tasks/runs"
        self.runs.mkdir(parents=True)
        self.kept = self.runs.parent / "run-ends.json"

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, sid, *events, **files):
        """A session's files: its events, and more by ending (ask_json: SID.ask.json)"""
        (self.runs / f"{sid}.json").write_text("{}")
        (self.runs / f"{sid}.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))
        for k, text in files.items():
            (self.runs / f"{sid}.{k.replace('_', '.')}").write_text(text)

    def every(self):
        """(every()'s answer, the sessions it asked state() of, the mirrors it revived); the answer checked against
        state() of each"""
        code = f"""
import json, sys
sys.path.insert(0, {str(HERE)!r})
import remote, runs
revived, asked, state = [], [], runs.state
remote.revive = revived.append
runs.state = lambda sid: asked.append(sid) or state(sid)
got = runs.every()
told = list(revived)
print(json.dumps([got, sorted(asked), told, {{sid: state(sid) for sid in got}}]))
"""
        p = subprocess.run([sys.executable, "-I", "-c", code], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        got, asked, revived, want = json.loads(p.stdout)
        self.assertEqual(got, want)
        return got, asked, revived

    def test_no_folder(self):
        self.runs.rmdir()
        self.assertEqual(self.every(), ({}, [], []))

    def test_ended_are_kept(self):
        self.session("s1", TURN, end(9, "error", "Älä"))
        self.session("s2", TURN, end(7))
        (self.runs / "s3.jsonl").write_text(json.dumps(end(1)) + "\n")      # no SID.json: not a session of ours
        for _ in range(2):          # read, then from the kept ends
            got, asked, _ = self.every()
            self.assertEqual(sorted(got), ["s1", "s2"])
            self.assertEqual((got["s1"]["status"], got["s1"]["message"], got["s1"]["at"]), ("error", "Älä", 9))
            self.assertEqual(asked, [])
        self.assertEqual(sorted(json.loads(self.kept.read_text())), ["s1", "s2"])
        self.assertEqual(self.kept.stat().st_mode & 0o777, 0o600)

    def test_new_events_are_read(self):
        self.session("s1", TURN, end(6))
        self.every()
        with open(self.runs / "s1.jsonl", "a") as f:
            f.write(json.dumps(TURN) + "\n" + json.dumps(end(8, "cancelled")) + "\n")
        self.assertEqual(self.every()[0]["s1"]["status"], "cancelled")

    def test_cut_off(self):
        # Its turn.py went without a word (a power cut), with its pid file left or not, after a kept end of a turn before
        for files in ({}, {"pid": "999999999"}):
            self.session("s1", TURN, end(6))
            self.every()
            self.session("s1", TURN, end(6), {**TURN, "at": 7}, **files)
            for _ in range(2):
                got, asked, _ = self.every()
                self.assertEqual((got["s1"]["status"], got["s1"]["message"], got["s1"]["at"]),
                                 ("error", "Interrupted", 7))
                self.assertEqual(asked, ["s1"])
        self.assertEqual(json.loads(self.kept.read_text()), {})

    def test_remote(self):
        # Its mirror ended mid-turn: each poll must reach pid_of, which revives it, and it isn't "Interrupted"
        self.session("s1", TURN, end(6), {**TURN, "at": 7}, pid="999999999", remote="host:/x")
        self.session("s2", TURN, end(6), remote="host:/x")
        for _ in range(2):
            got, asked, revived = self.every()
            self.assertEqual([got[s]["status"] for s in ("s1", "s2")], ["done", "done"])
            self.assertEqual(asked, ["s1", "s2"])
            self.assertIn("s1", revived)

    def test_live_files(self):
        # Kept as ended first, then a message waits, a turn asks, Claude is held
        for name, files in (("queue", {"queue": '"more"\n'}), ("ask", {"ask_json": "{}"}),
                            ("hold", {"hold": '{"pid": 999999999, "tasks": []}'})):
            self.session(name, TURN, end(6))
            self.every()
            self.session(name, TURN, end(6), **files)
            got, asked, _ = self.every()
            self.assertIn(name, asked)
            self.assertEqual(got[name]["queued"], 1 if name == "queue" else 0)

    def test_running(self):
        # A process that is turn.py for this session, by its command line (pid_check)
        script = self.home / "turn.py"
        script.write_text("import time\ntime.sleep(60)\n")
        self.session("s1", TURN, end(6))
        self.every()
        p = subprocess.Popen([sys.executable, str(script), "s1"])
        try:
            self.session("s1", TURN, end(6), {**TURN, "at": 7}, pid=str(p.pid))
            got = self.every()[0]["s1"]
            self.assertTrue(got["running"])
            self.assertGreater(got["started"], 0)
        finally:
            p.kill()
            p.wait()

    def test_broken_cache(self):
        self.session("s1", TURN, end(6))
        for text in ("", "[]", '{"s1": 3}', '{"s1": [1, 2, 3, "error", "", 0]}'):
            self.kept.write_text(text)
            self.assertEqual(self.every()[0]["s1"]["status"], "done")

    def test_gone_session_leaves_the_cache(self):
        self.session("s1", TURN, end(6))
        self.session("s2", TURN, end(6))
        self.every()
        for f in self.runs.glob("s2.*"):
            f.unlink()
        self.assertEqual(list(self.every()[0]), ["s1"])
        self.assertEqual(list(json.loads(self.kept.read_text())), ["s1"])


if __name__ == "__main__":
    unittest.main()
