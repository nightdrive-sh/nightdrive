#!/usr/bin/env python3
"""A change that couldn't be logged (#4733): `.github/ci/check.py --test config/mcp/unlogged_test.py`. An argument's
lone surrogate (a file name's undecodable byte) is logged and read back as it was, a log that can't be written (a full
disk) leaves no .tmp beside it, and undo.offer then tells Claude the change can't be undone, as the change was made."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

import changes  # noqa: E402
import undo  # noqa: E402

ODD = "kuva-\udc80.png"   # os.fsdecode(b"kuva-\x80.png")


class Unlogged(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for p in (mock.patch.object(changes, "FILE", self.dir / "claude-changes.jsonl"),
                  mock.patch.dict(os.environ, {}, clear=False),
                  mock.patch.object(undo.run, "prepare", return_value=(["true"], None)),
                  mock.patch.object(undo.run, "undo_argv", return_value=["true"]),
                  mock.patch.object(undo.run, "timeout_of", return_value=5)):
            p.start()
            self.addCleanup(p.stop)
        os.environ.pop("NIGHTDRIVE_ASK_ID", None)

    def offer(self, arguments):
        tool = SimpleNamespace(name="files_rename", dir=HERE / "elsewhere", spec={"undo": ["true"], "notify": False},
                               area="files")
        answer = {"content": [], "structuredContent": {}}
        try:
            undo.offer(tool, arguments, answer)
        except Exception:  # noqa: BLE001  (registry.py logs it; what Claude reads is the answer)
            pass
        return " ".join(c["text"] for c in answer["content"])

    def test_a_lone_surrogate_is_logged(self):
        said = self.offer({"name": ODD})
        self.assertIn("you can undo it", said)
        self.assertEqual(changes.read()[-1]["arguments"], {"name": ODD})

    def test_a_log_that_cant_be_written_says_so(self):
        with mock.patch.object(changes.os, "replace", side_effect=OSError(28, "No space left on device")):
            said = self.offer({"name": "a.png"})
        self.assertIn("can't be undone", said)
        self.assertEqual([p.name for p in self.dir.iterdir()], [".claude-changes.lock"], "no log, no .tmp beside it")


if __name__ == "__main__":
    unittest.main()
