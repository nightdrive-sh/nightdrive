#!/usr/bin/env python3
"""Studio's demo song (#5352): the synthwave song a new user's Studio opens with, made in the engine's code
(engine/src/demo.rs). Its own Rust tests (demo_test.rs: sections frame the whole song, one to two minutes, notes inside
the song and in A minor, every kind of instrument, each section heard and never clipped) run here when cargo is there.

    .github/ci/check.py --test plugins/studio/demo_song_test.py
"""
import shutil
import subprocess
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
CARGO = shutil.which("cargo")


@unittest.skipUnless(CARGO, "needs cargo")
class DemoSong(unittest.TestCase):
    def test_the_demo_song(self):
        p = subprocess.run([CARGO, "test", "--release", "--quiet", "--", "demo_test::"],
                           cwd=HERE / "engine", capture_output=True, text=True, timeout=600)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
