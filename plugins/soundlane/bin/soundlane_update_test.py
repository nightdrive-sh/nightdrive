#!/usr/bin/env python3
"""soundlane update (#5184): nightdrive update runs it, and it builds the engine again only when engine/'s git tree
isn't the one its stamp names. A fake cargo in a throwaway home records whether a build was started (and fails, so
nothing is installed). Also: the window and the engine name the same protocol version."""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent
SOUNDLANE = HERE / "soundlane"


def engine_tree():
    return subprocess.run(["git", "-C", str(PLUGIN), "rev-parse", "HEAD:./engine"],
                          capture_output=True, text=True).stdout.strip()


@unittest.skipUnless(engine_tree(), "not in a git checkout: no tree to compare")
class Update(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        fake = self.home / "fakebin"
        fake.mkdir()
        self.calls = self.home / "cargo-calls"
        (fake / "cargo").write_text(f"#!/bin/sh\necho \"$*\" >> '{self.calls}'\nexit 1\n")
        (fake / "cargo").chmod(0o755)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "SOUNDLANE_"))}
        self.env.update(HOME=str(self.home), PATH=f"{fake}:{os.environ['PATH']}")
        self.engine = self.home / ".local/bin/soundlane-engine"
        self.stamp = self.home / ".local/share/soundlane/engine.tree"

    def tearDown(self):
        self.tmp.cleanup()

    def install_engine(self, stamp):
        self.engine.parent.mkdir(parents=True)
        self.engine.write_text("#!/bin/sh\n")
        self.engine.chmod(0o755)
        if stamp is not None:
            self.stamp.parent.mkdir(parents=True)
            self.stamp.write_text(stamp + "\n")

    def update(self):
        return subprocess.run([str(SOUNDLANE), "update"], env=self.env, capture_output=True, text=True, timeout=30)

    def test_not_installed_builds_nothing(self):
        r = self.update()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.calls.exists())

    def test_same_tree_is_up_to_date(self):
        self.install_engine(engine_tree())
        r = self.update()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("up to date", r.stdout)
        self.assertFalse(self.calls.exists())

    def test_changed_tree_builds_again(self):
        self.install_engine("0" * 40)
        r = self.update()
        self.assertIn("build --release", self.calls.read_text())
        # The fake build fails: the failure is told (nightdrive update lists it) and the old stamp stays
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.stamp.read_text().strip(), "0" * 40)

    def test_engine_from_before_the_stamp_builds_again(self):
        self.install_engine(None)
        self.update()
        self.assertTrue(self.calls.exists())


class Protocol(unittest.TestCase):
    def test_window_and_engine_agree(self):
        rust = re.search(r"pub const PROTOCOL: u32 = (\d+);", (PLUGIN / "engine/src/serve.rs").read_text())
        qml = re.search(r"readonly property int protocol: (\d+)", (PLUGIN / "app/Engine.qml").read_text())
        self.assertTrue(rust and qml)
        self.assertEqual(rust.group(1), qml.group(1))


if __name__ == "__main__":
    unittest.main()
