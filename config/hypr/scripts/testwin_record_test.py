#!/usr/bin/env python3
"""testwin's videos (testwin_record.py, #5763): the file is there only once it is whole, one recording a window, the end of
one that failed. wf-recorder is a stub; a real one was made of a window on the test screen."""
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
import testwin_record as tr  # noqa: E402

RECORDER = r'''#!/bin/bash
echo "$*" >> "$STUB_LOG"
for path; do :; done
trap 'printf "\0\0\0\14ftypisom" > "$path"; [[ -n $STUB_FULL ]] || printf "\0\0\0\10moov" >> "$path"; exit 0' INT
[[ -n $STUB_BROKEN ]] && { echo "no such output" >&2; exit 1; }
: > "$path"
echo "Output #0, mp4, to '$path':" >&2
while :; do sleep 0.02; done
'''
WINDOW = "TESTWIN-1"


class Record(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        stub = os.path.join(self.tmp, "wf-recorder")
        with open(stub, "w") as f:
            f.write(RECORDER)
        os.chmod(stub, os.stat(stub).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.tmp, "log")
        self.out = os.path.join(self.tmp, "out", "demo.mp4")
        env = {"PATH": self.tmp + ":" + os.environ["PATH"], "STUB_LOG": self.log}
        for patch in (mock.patch.dict(os.environ, env), mock.patch.object(tr, "DIR", self.tmp)):
            patch.start()
            self.addCleanup(patch.stop)

    def start(self, path=None):
        tr.start(WINDOW, (-40000, -39000, 720, 480), 1.0, path or self.out)
        self.addCleanup(self.end)

    def end(self):
        try:
            tr.stop(WINDOW)
        except tr.RecordFailed:
            pass

    def test_the_file_comes_once_it_is_whole(self):
        self.start()
        self.assertFalse(os.path.exists(self.out))
        with self.assertRaisesRegex(tr.RecordFailed, "already"):
            tr.start(WINDOW, (0, 0, 10, 10), 1.0, self.out)
        self.assertEqual(tr.stop(WINDOW), (self.out, 0))
        self.assertEqual(os.listdir(os.path.dirname(self.out)), ["demo.mp4"])
        with open(self.log) as f:
            args = f.read()
        self.assertIn("-g -40000,-39000 720x480 ", args)
        self.assertIn("1/30", args)
        with self.assertRaisesRegex(tr.RecordFailed, tr.NONE):
            tr.stop(WINDOW)

    def test_one_that_ended_by_itself_is_kept(self):
        with mock.patch.object(tr, "LIMIT_S", 0.5):
            self.start()
        pid, part, _ = tr.current(WINDOW)
        os.waitpid(pid, 0)
        self.assertFalse(tr.running(pid, part))
        self.assertEqual(tr.stop(WINDOW)[0], self.out)

    def test_failures_leave_no_file(self):
        with self.assertRaisesRegex(tr.RecordFailed, "MP4"):
            self.start(os.path.join(self.tmp, "demo.gif"))
        with mock.patch.dict(os.environ, STUB_BROKEN="1"), self.assertRaisesRegex(tr.RecordFailed, "no such output"):
            self.start()
        with mock.patch.dict(os.environ, STUB_FULL="1"):
            self.start()
        with self.assertRaisesRegex(tr.RecordFailed, "no end"):
            tr.stop(WINDOW)
        self.assertEqual(os.listdir(os.path.dirname(self.out)), [])

    def test_a_folder_in_its_place(self):
        os.makedirs(self.out)
        with self.assertRaisesRegex(tr.RecordFailed, "folder"):
            self.start()
        os.rmdir(self.out)
        self.start()
        os.makedirs(self.out)
        with self.assertRaisesRegex(tr.RecordFailed, "stays at"):
            tr.stop(WINDOW)

    def test_a_pid_that_is_anothers_now_is_left_alone(self):
        other = subprocess.Popen(["sleep", "30"])
        self.addCleanup(lambda: (other.kill(), other.wait()))
        self.assertFalse(tr.running(other.pid, "/x/.TESTWIN-1-demo.mp4"))


if __name__ == "__main__":
    unittest.main()
