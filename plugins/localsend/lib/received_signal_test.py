"""localsend.received (#3772): what it says for one file and for several, and that it goes through `signals emit`."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import received_signal as rs  # noqa: E402


class Received(unittest.TestCase):
    def test_one_file(self):
        self.assertEqual(rs.data("iPhone", [{"path": "/d/IMG_1.heic", "size": 300}], "/d"),
                         {"name": "IMG_1.heic", "from": "iPhone", "size": 300, "count": 1, "path": "/d/IMG_1.heic"})

    def test_several(self):
        d = rs.data("iPhone", [{"path": "/d/a", "size": 1}, {"path": "/d/b", "size": 2}], "/d")
        self.assertEqual((d["name"], d["size"], d["count"], d["path"]), ("2 files", 3, 2, "/d"))

    def test_sent(self):
        tmp = tempfile.mkdtemp()
        try:
            log, cmd = os.path.join(tmp, "sent"), os.path.join(tmp, "signals")
            with open(cmd, "w") as f:
                f.write(f'#!/bin/sh\nprintf "%s\\n" "$*" >> {log}\n')
            os.chmod(cmd, 0o755)
            with mock.patch.dict(os.environ, {"NIGHTDRIVE_SIGNALS": cmd}):
                self.assertFalse(rs.told("iPhone", [], "/d"))
                self.assertTrue(rs.told("iPhone", [{"path": "/d/a", "size": 1}], "/d"))
            with open(log) as f:
                [line] = f.read().splitlines()
            self.assertTrue(line.startswith("emit localsend.received --json "))
            self.assertEqual(json.loads(line.split("--json ", 1)[1].rsplit(" --src", 1)[0])["from"], "iPhone")
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
