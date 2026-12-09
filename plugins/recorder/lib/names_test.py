#!/usr/bin/env python3
"""`recorder`'s own command (bin/recorder) with names that look like options (#4786): a recording named -x goes to
the trash and comes back with Undo (files restore got -x.wav as an option), and one named --wait is a name after
"--", not --wait (it was transcribed in the foreground). The trash is a throwaway home's; nothing reaches the desktop."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECORDER = HERE.parent / "bin/recorder"
sys.path.insert(0, str(HERE))
import wav  # noqa: E402


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class OptionLikeNames(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.rec = root / "Recordings"
        self.rec.mkdir()
        (root / "run").mkdir()
        self.env = dict(os.environ, HOME=str(root), XDG_CONFIG_HOME=str(root / "config"),
                        XDG_DATA_HOME=str(root / "data"), XDG_STATE_HOME=str(root / "state"),
                        XDG_RUNTIME_DIR=str(root / "run"), RECORDINGS_DIR=str(self.rec),
                        RECORDER_VOXTYPE_DIR=str(root / "none"))

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, name):
        (self.rec / f"{name}.wav").write_bytes(wav.header(48000, 1, 16, 9600) + b"\0\0" * 4800)

    def recorder(self, *args):
        return subprocess.run([str(RECORDER), *args], capture_output=True, text=True, env=self.env, timeout=30)

    def test_trash_and_undo_a_name_with_a_dash(self):
        self.make("-x")
        done = self.recorder("trash", "--json", "--", "-x")
        self.assertEqual(done.returncode, 0, done.stderr)
        names = json.loads(done.stdout)["names"]
        self.assertEqual(names, ["-x.wav"])
        self.assertFalse((self.rec / "-x.wav").exists())
        done = self.recorder("restore", "--json", "--", *names)   # the window's Undo
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"restored": ["-x.wav"]})
        self.assertTrue((self.rec / "-x.wav").exists())
        self.recorder("trash", "-x")
        done = self.recorder("restore", "-x.wav")                 # by hand, without "--"
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "Restored 1."), done.stderr)
        self.assertTrue((self.rec / "-x.wav").exists())

    def test_a_recording_named_wait_isnt_the_flag(self):
        self.make("--wait")
        # No model here: start says what to install, where a foreground run (--wait) would fail without a word of it
        done = self.recorder("transcribe", "--json", "--", "--wait")
        self.assertEqual(done.returncode, 1)
        self.assertRegex(done.stderr, "Dictation|needs the")
        done = self.recorder("transcribe", "--cancel", "--json", "--", "--wait")
        self.assertIn("--wait isn't being transcribed", done.stderr)

    def test_rename_to_an_option_word_is_refused(self):
        self.make("a")
        done = self.recorder("rename", "--json", "--", "a", "--json")
        self.assertEqual((done.returncode, done.stderr.strip()), (1, "A recording's name can't begin with --."))


if __name__ == "__main__":
    unittest.main()
