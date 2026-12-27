#!/usr/bin/env python3
"""The records of the changes under way (jobs.py, #6172): `.github/ci/check.py --test plugins/files/lib/jobs_test.py`.
What a window reads there leaves none; one nobody reads leaves its result, taken once; one whose process is gone is told
as cut short; a stop reaches only the process that wrote the record. The windows' side is app/ops_test.py's."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cli  # noqa: E402
import jobs  # noqa: E402


class Jobs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        before = os.environ.get("XDG_STATE_HOME")
        os.environ["XDG_STATE_HOME"] = str(self.dir / "state")
        self.addCleanup(lambda: os.environ.pop("XDG_STATE_HOME") if before is None else os.environ.update(XDG_STATE_HOME=before))
        self.into = self.dir / "into"
        self.into.mkdir()
        (self.dir / "a.txt").write_text("a")

    def records(self):
        return list(jobs.folder().glob("*")) if jobs.folder().exists() else []

    def record(self, **more):
        rec = {"id": f"1-{os.getpid()}", "pid": os.getpid(), "start": jobs._start(os.getpid()), "boot": jobs._boot(), "by": 1,
               "began": time.time() - 10, "verb": "copy", "label": "Copying", "about": {"to": str(self.into)},
               "done": 0, "total": 0, "name": "", **more}
        self.assertTrue(jobs._write(jobs.folder() / (rec["id"] + ".json"), rec))
        return rec

    def test_read_leaves_nothing_unread_its_result(self):
        cmd = [sys.executable, "-I", str(HERE / "cli.py"), "copy", "--into", str(self.into), "--", str(self.dir / "a.txt")]
        subprocess.run(cmd, check=True, capture_output=True, timeout=30)
        self.assertEqual(self.records(), [])
        r, w = os.pipe()
        os.close(r)
        subprocess.run(cmd, stdout=w, stderr=subprocess.DEVNULL, timeout=30)
        os.close(w)
        running, over = jobs.look()
        self.assertEqual((running, len(over)), ([], 1))
        self.assertEqual(over[0]["result"]["undo"], ["trash", "--", str(self.into / "a (2).txt")])
        self.assertEqual(over[0]["about"], {"from": str(self.dir), "to": str(self.into)})
        self.assertEqual(jobs.look(), ([], []))        # told once
        self.assertEqual(self.records(), [])

    def test_its_process_gone_is_cut_short(self):
        for gone in ({"boot": "another"}, {"start": "1"}):
            self.record(**gone)
            running, over = jobs.look()
            self.assertEqual(running, [])
            self.assertEqual(over[0]["why"], "Copying to into was cut short: not all of it is there")
        self.record()
        self.assertEqual([len(x) for x in jobs.look()], [1, 0])

    def helper(self, patch, *args):
        """cli.py with something of it changed, its first line read and then nobody reading; what it notified of"""
        notes = self.dir / "notes"
        code = f"""
import json, subprocess, sys, time
sys.path.insert(0, {str(HERE)!r})
import cli, fsops, jobs
jobs.Job.claimed.__defaults__ = (0.2,)
cli.subprocess.run = lambda cmd, **k: open({str(notes)!r}, "a").write(json.dumps(cmd[6:]) + chr(10))
{patch}
sys.exit(cli.main(sys.argv[1:]))
"""
        with subprocess.Popen([sys.executable, "-c", code, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            first = p.stdout.readline()
            p.stdout.close(); p.stderr.close()
            p.wait(20)
        self.assertIn(b"progress", first)
        return json.loads(notes.read_text()) if notes.exists() else None

    COPY = """
def copy(paths, into, report):
    report(1, 9, "x")
    time.sleep(1.5)
    %s
fsops.copy = copy
"""

    def test_an_error_nobody_foresaw_keeps_its_reason(self):
        said = self.helper(self.COPY % "raise ValueError('odd')", "copy", "--into", str(self.into), str(self.dir / "a.txt"))
        self.assertEqual(said, ["Not copied whole", "ValueError: odd"])
        self.assertEqual([r["why"] for r in jobs.look()[1]], ["ValueError: odd"])

    def test_an_end_that_cant_be_written_is_not_cut_short(self):
        patch = self.COPY % "return {'made': ['/x']}" + """
write = jobs._write
jobs._write = lambda path, rec: "ended" not in rec and write(path, rec)
"""
        said = self.helper(patch, "copy", "--into", str(self.into), str(self.dir / "a.txt"))
        self.assertEqual(said[0], "Copying is over")
        self.assertEqual(self.records(), [])

    def test_killed_with_its_window_there_is_told_by_that_one(self):
        code = f"""
import os, signal, sys, time
sys.path.insert(0, {str(HERE)!r})
import cli, fsops
def copy(*a):
    time.sleep(1.5)
    os.kill(os.getpid(), signal.SIGKILL)
fsops.copy = copy
sys.exit(cli.main(sys.argv[1:]))
"""
        r = subprocess.run([sys.executable, "-c", code, "copy", "--into", str(self.into), str(self.dir / "a.txt")], timeout=20)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.records(), [])

    def test_failures_last_and_old_ends_forgotten(self):
        now = time.time()
        self.record(id="1-1", ended=now, result=None, why="No")
        self.record(id="2-1", ended=now, result={}, why="")
        self.record(id="3-1", ended=now - jobs.KEEP - 1, result={}, why="")
        self.assertEqual([r["id"] for r in jobs.look()[1]], ["2-1", "1-1"])

    def test_stop_only_the_one_that_wrote_it(self):
        with subprocess.Popen(["sleep", "30"]) as p:
            self.addCleanup(p.kill)
            rec = self.record(pid=p.pid, start="1")    # its number is another process's now
            self.assertEqual(jobs.stop(rec["id"]), {"stopped": False})
            self.assertEqual(jobs.stop("../" + rec["id"]), {"stopped": False})
            self.assertIsNone(p.poll())
            self.record(pid=p.pid, start=jobs._start(p.pid))
            self.assertEqual(jobs.stop(rec["id"]), {"stopped": True})
            self.assertEqual(p.wait(5), -15)

    def test_follow_tells_and_ends(self):
        self.record()
        self.record(id="2-1", ended=time.time(), result={"made": ["k\udce4"]}, why="")
        p = subprocess.Popen([sys.executable, "-I", str(HERE / "cli.py"), "jobs"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.assertEqual(json.loads(p.stdout.readline())["jobs"][0]["id"], f"1-{os.getpid()}")
        self.assertEqual(json.loads(p.stdout.readline())["ended"][0]["result"], {"made": ["k\udce4"]})
        (jobs.folder() / f"1-{os.getpid()}.json").unlink()
        self.assertEqual(json.loads(p.stdout.readline()), {"jobs": []})
        self.assertEqual(p.wait(10), 0)

    def test_what_each_command_is_of(self):
        def of(*args):
            return jobs.about(cli.parser().parse_args(args))
        self.assertEqual(of("copy", "--into", "/x", "/a/1", "/b/2"), {"from": "", "to": "/x"})
        self.assertEqual(of("compress", "--into", "/x", "--name", "n", "/a/1"), {"from": "/a", "what": "n", "at": "/x"})
        self.assertEqual(of("extract", "/a/b.zip"), {"what": "b.zip", "at": "/a"})
        self.assertEqual(of("extract-members", "/a/b.zip", "--into", "/x", "m"), {"to": "/x", "from": "/a/b.zip"})
        self.assertEqual(of("version-restore", "s", "/a/f"), {"what": "f", "at": "/a"})
        self.assertEqual(of("offer-accept", "i", "all"), {"what": "pictures", "count": "pictures"})
        self.assertEqual(of("move-back", "--", "/x/1", "/a/1", "/x/2", "/a/2"), {"from": "/x", "to": "/a"})
        self.assertEqual(of("move-back", "--", "/x/1", "/a/1", "/x/2", "/b/2"), {"from": "/x", "to": "", "what": "2 items"})
        self.assertEqual(of("move-back", "--", "/x/1"), {"from": "/x", "to": "", "what": "1 items"})     # refused then, in words
        self.assertEqual(set(jobs.LABELS), set(cli.FAILED))


if __name__ == "__main__":
    unittest.main()
