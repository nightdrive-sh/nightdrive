#!/usr/bin/env python3
"""The screensaver leaves the test screens alone (#4897), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/screensaver/saver_testwin_sandbox_test.py

SaverShell.qml opened its black overlay on every screen, testwin's headless ones too, so while the user was away every
picture a session took with `nightdrive testwin --shot` was black. With the saver up, a test window's picture must show
the window, and the saver must still be on the desk's screen.

It starts the screensaver and opens windows, so it runs only inside the sandbox's container, never on a desktop someone
uses: elsewhere (CI, check.py without a desktop, your own Hyprland) it skips itself.
"""

import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TESTWIN = os.path.join(HERE, "..", "hypr", "scripts", "testwin")
START = os.path.join(HERE, "start")
STOP = os.path.join(HERE, "stop")
IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
SAVER_MS = 3000          # for the saver's windows to map on every screen

WINDOW = """
import QtQuick
import Quickshell
FloatingWindow { implicitWidth: 400; implicitHeight: 300; color: "#2a7a4a"
    Text { anchors.centerIn: parent; text: "under the saver"; color: "white"; font.pixelSize: 32 } }"""


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=60)


def saver_screens():
    """The screens a mapped screensaver layer (nightdrive-clock) is on."""
    out = run("hyprctl", "-j", "layers").stdout
    try:
        layers = json.loads(out or "{}")
    except ValueError:
        return set()
    return {name for name, mon in layers.items()
            for level in (mon.get("levels") or {}).values() for l in level if l.get("namespace") == "nightdrive-clock"}


@unittest.skipUnless(IN_SANDBOX and shutil.which("qs") and shutil.which("grim"),
                     "starts the screensaver: only in the sandbox (nightdrive sandbox exec)")
class SaverAndTestScreen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        os.makedirs(os.path.join(self.tmp, "win"))
        with open(os.path.join(self.tmp, "win", "shell.qml"), "w") as f:
            f.write(WINDOW)

    def test_picture_under_the_saver(self):
        r = run(TESTWIN, "--keep", "--size", "400x300", "--", "qs", "-p", os.path.join(self.tmp, "win"))
        self.assertEqual(r.returncode, 0, r.stderr)
        name = r.stdout.split()[0]
        self.addCleanup(run, TESTWIN, "close", name)

        saver = subprocess.Popen([START, "clock"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(saver.wait, 10)
        self.addCleanup(run, STOP)
        time.sleep(SAVER_MS / 1000)

        on = saver_screens()
        self.assertTrue(on, "the screensaver didn't come up")
        self.assertFalse({s for s in on if s.startswith("HEADLESS-AGENT-")}, f"the saver is on a test screen: {on}")

        shot = run(TESTWIN, "shot", name, os.path.join(self.tmp, "shot.png"))
        self.assertEqual(shot.returncode, 0, shot.stderr)
        self.assertNotIn("all one colour", shot.stderr)


if __name__ == "__main__":
    unittest.main()
