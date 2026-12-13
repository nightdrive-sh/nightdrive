"""netdrive.mounted / netdrive.failed (#3772): a failure is told once until the drive mounts again, a plain stop never,
and the reason is the status line unless it only said Mounting."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drive_signal as ds  # noqa: E402


class Signals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "sent")
        cmd = os.path.join(self.tmp, "signals")
        with open(cmd, "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s\\n" "$*" >> {self.log}\n')
        os.chmod(cmd, 0o755)
        self.env = mock.patch.dict(os.environ, {"NIGHTDRIVE_SIGNALS": cmd, "XDG_RUNTIME_DIR": self.tmp})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp)

    def sent(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [(ln.split()[1], json.loads(ln.split("--json ", 1)[1].rsplit(" --src", 1)[0]))
                    for ln in f.read().splitlines()]

    def test_plain_stop_tells_nothing(self):
        self.assertFalse(ds.stopped("Files", env={"SERVICE_RESULT": "success"}))
        self.assertFalse(ds.stopped("Files", env={}))
        self.assertEqual(self.sent(), [])

    def test_failure_once_until_mounted(self):
        fail = {"SERVICE_RESULT": "exit-code", "EXIT_CODE": "exited", "EXIT_STATUS": "1"}
        self.assertTrue(ds.stopped("Files", env=fail, status_text="Files can't be reached: no route"))
        self.assertFalse(ds.stopped("Files", env=fail, status_text="Mounting"), "the restart's failure again")
        ds.mounted("Files", "/home/u/Network/Files")
        self.assertTrue(ds.stopped("Files", env=fail, status_text="Mounting"))
        self.assertEqual(self.sent(), [
            ("netdrive.failed", {"name": "Files", "reason": "Files can't be reached: no route"}),
            ("netdrive.mounted", {"name": "Files", "path": "/home/u/Network/Files"}),
            ("netdrive.failed", {"name": "Files", "reason": "rclone stopped (exit-code: exited 1)"}),
        ])

    def test_reason(self):
        self.assertEqual(ds.reason("", "signal", "killed", "KILL"), "rclone stopped (signal: killed KILL)")
        self.assertEqual(ds.reason("[18:53] vfs cache: objects 0 (was 0) in use 0", "signal", "killed", "KILL"),
                         "rclone stopped (signal: killed KILL)", "rclone's numbers are no reason")
        self.assertEqual(ds.reason("Waiting for nas to answer", "timeout", "", ""), "rclone stopped (timeout)")


if __name__ == "__main__":
    unittest.main()
