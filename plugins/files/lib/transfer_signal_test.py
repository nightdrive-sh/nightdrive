"""files.transfer.done (#3772): only a long copy or move is told, with what was done; through cli.py too."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cli  # noqa: E402
import transfer_signal as ts  # noqa: E402


class Data(unittest.TestCase):
    def test_copy_done(self):
        self.assertEqual(ts.data("copy", "/nas", {"made": ["/nas/a", "/nas/b"]}),
                         {"op": "copy", "to": "/nas", "count": 2, "ok": True})

    def test_move_stopped(self):
        d = ts.data("move", "/nas", {"moved": [["/nas/a", "/home/a"]], "stopped": True})
        self.assertEqual((d["count"], d["ok"]), (1, False))

    def test_failed(self):
        self.assertEqual(ts.data("copy", "/nas", {}, failed=True)["ok"], False)


class Told(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "sent")
        cmd = os.path.join(self.tmp, "signals")
        with open(cmd, "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s\\n" "$*" >> {self.log}\n')
        os.chmod(cmd, 0o755)
        self.env = mock.patch.dict(os.environ, {"NIGHTDRIVE_SIGNALS": cmd})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp)

    def sent(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return f.read().splitlines()

    def test_short_one_isnt_told(self):
        self.assertFalse(ts.told("copy", "/x", 100.0, {"made": []}, now=lambda: 101.0))
        self.assertEqual(self.sent(), [])

    def test_long_one_is(self):
        self.assertTrue(ts.told("copy", "/x", 100.0, {"made": ["/x/a"]}, now=lambda: 100.0 + ts.LONG_S))
        [line] = self.sent()
        self.assertTrue(line.startswith("emit files.transfer.done --json "))
        payload = line.split("--json ", 1)[1].rsplit(" --src", 1)[0]
        self.assertEqual(json.loads(payload), {"op": "copy", "to": "/x", "count": 1, "ok": True})

    def test_cli_copy_sends_when_long(self):
        src, dst = os.path.join(self.tmp, "a.txt"), os.path.join(self.tmp, "into")
        os.mkdir(dst)
        with open(src, "w") as f:
            f.write("x")
        with mock.patch.object(ts, "LONG_S", 0.0), mock.patch("sys.stdout"):
            self.assertEqual(cli.main(["copy", "--into", dst, "--", src]), 0)
        [line] = self.sent()
        self.assertIn('"count": 1', line)
        self.assertIn('"op": "copy"', line)

    def test_cli_failed_move_is_told(self):
        with mock.patch.object(ts, "LONG_S", 0.0), mock.patch("sys.stderr"):
            self.assertEqual(cli.main(["move", "--into", self.tmp, "--", os.path.join(self.tmp, "gone")]), 1)
        [line] = self.sent()
        self.assertIn('"ok": false', line)


if __name__ == "__main__":
    unittest.main()
