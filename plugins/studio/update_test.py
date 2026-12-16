#!/usr/bin/env python3
"""nightstudio update (#5184): nightdrive update runs it, and it builds the engine again only when engine/'s git tree
isn't the one its stamp names. A fake cargo in a throwaway home records whether a build was started (and fails, so
nothing is installed). Also: the window and the engine name the same protocol version."""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

# At the plugin's top, not in bin/: link.sh links every file in a plugin's bin/ into ~/.local/bin (#5256)
PLUGIN = Path(__file__).resolve().parent
NIGHTSTUDIO = PLUGIN / "bin/nightstudio"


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
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "STUDIO_"))}
        self.env.update(HOME=str(self.home), PATH=f"{fake}:{os.environ['PATH']}")
        self.engine = self.home / ".local/bin/nightstudio-engine"
        self.stamp = self.home / ".local/share/nightdrive/studio/engine.tree"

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
        return subprocess.run([str(NIGHTSTUDIO), "update"], env=self.env, capture_output=True, text=True, timeout=30)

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


class Restart(unittest.TestCase):
    """A build that succeeds stops the open window's engine (its child), so Engine.qml starts the new one; a copy of the
    plugin in a git repo of its own, as the build writes into engine/target."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name).resolve()
        self.home = root / "home"
        plugin = root / "studio"
        (plugin / "bin").mkdir(parents=True)
        (plugin / "app/kit").mkdir(parents=True)
        (plugin / "engine").mkdir()
        (plugin / "share").mkdir()
        shutil.copy(NIGHTSTUDIO, plugin / "bin/nightstudio")
        shutil.copy((PLUGIN / "app/kit/app.sh").resolve(), plugin / "app/kit/app.sh")
        for f in ("nightstudio.desktop", "nightstudio.svg"):
            shutil.copy(PLUGIN / "share" / f, plugin / "share" / f)
        (plugin / "engine/Cargo.toml").write_text("[package]\n")
        git = ["git", "-C", str(plugin), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(git + ["init", "-q"], check=True)
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "x"], check=True)
        self.tree = subprocess.run(git + ["rev-parse", "HEAD:./engine"], capture_output=True, text=True).stdout.strip()
        self.studio = plugin / "bin/nightstudio"
        # The open window: a parent with the engine as its child, and another engine that isn't its child
        self.window = subprocess.Popen(["bash", "-c", "(exec -a 'nightstudio-engine serve' sleep 60) & wait"])
        self.other = subprocess.Popen(["bash", "-c", "exec -a 'nightstudio-engine serve' sleep 60"])
        fake = root / "fakebin"
        fake.mkdir()
        (fake / "cargo").write_text("#!/bin/sh\nmkdir -p target/release && printf '#!/bin/sh\\n' > target/release/nightstudio-engine"
                                    " && chmod +x target/release/nightstudio-engine\n")
        (fake / "qs").write_text(f"#!/bin/sh\necho '  Process ID: {self.window.pid}'\n")
        for f in fake.iterdir():
            f.chmod(0o755)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "STUDIO_"))}
        self.env.update(HOME=str(self.home), PATH=f"{fake}:{os.environ['PATH']}")
        engine = self.home / ".local/bin/nightstudio-engine"
        engine.parent.mkdir(parents=True)
        engine.write_text("#!/bin/sh\n")
        engine.chmod(0o755)

    def tearDown(self):
        for p in (self.window, self.other):
            p.kill()
            p.wait()
        self.tmp.cleanup()

    def test_build_restarts_the_window_engine_only(self):
        r = subprocess.run([str(self.studio), "update"], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("now uses the new engine", r.stdout)
        self.assertEqual((self.home / ".local/share/nightdrive/studio/engine.tree").read_text().strip(), self.tree)
        self.assertEqual(self.window.wait(timeout=10), 0)   # its engine gone, the parent's wait returns
        self.assertIsNone(self.other.poll())


class Protocol(unittest.TestCase):
    def test_window_and_engine_agree(self):
        rust = re.search(r"pub const PROTOCOL: u32 = (\d+);", (PLUGIN / "engine/src/serve.rs").read_text())
        qml = re.search(r"readonly property int protocol: (\d+)", (PLUGIN / "app/Engine.qml").read_text())
        self.assertTrue(rust and qml)
        self.assertEqual(rust.group(1), qml.group(1))


if __name__ == "__main__":
    unittest.main()
