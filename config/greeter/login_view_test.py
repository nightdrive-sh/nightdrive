#!/usr/bin/env python3
"""The login screen's intro (#6256): `.github/ci/check.py --test config/greeter/login_view_test.py`.

LoginView.qml itself runs in Quickshell (offscreen), with a made-up pw-play that writes down what it was to play. Right
after the boot splash asked the disk's password the logo is whole and the prompt there from the first, with the startup
sound alone; otherwise the logo types itself in and the prompt comes after it."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "quickshell/kit"))   # -I leaves the script's folder out
from waituntil import until  # noqa: E402

SHELL = """
import QtQuick
import Quickshell
ShellRoot {
    id: root
    property var logo: null
    property var label: null
    property string last: ""
    function find(it) {
        for (const k of it.children) {
            if (k.pixelSize !== undefined && k.keepsCursor !== undefined) logo = k
            if (k.text && k.text.endsWith("PASSWORD?")) label = k
            find(k)
        }
    }
    function look() {
        const s = JSON.stringify({ letters: logo.shown, prompt: view.promptShown, asks: label.text })
        if (s !== last) { last = s; console.info("STATE" + s) }
    }
    FloatingWindow {
        implicitWidth: 700; implicitHeight: 500
        LoginView {
            id: view
            anchors.fill: parent
            Component.onCompleted: { root.find(view); root.look() }
            SETTINGS
        }
    }
    Timer { running: true; repeat: true; interval: 20; onTriggered: root.look() }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Intro(unittest.TestCase):
    def start(self, settings=""):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Path(tmp.name)
        for f in ("LoginView.qml", "NightdriveLogo.qml", "FingerIcon.qml", "startup-sound.sh", "background.jpg"):
            shutil.copy(HERE / f, self.app)
        (self.app / "shell.qml").write_text(SHELL.replace("SETTINGS", settings))
        tools = self.app / "bin"
        tools.mkdir()
        for name, body in (("wpctl", "echo '  * node.name = \"audio_effect.x\"'"),
                           ("pw-play", f'echo "${{@: -1}}" >> "{self.app}/played"')):
            (tools / name).write_text(f"#!/bin/bash\n{body}\n")
            (tools / name).chmod(0o755)
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", PATH=f"{tools}:{os.environ['PATH']}")
        env.pop("WAYLAND_DISPLAY", None)
        self.log = open(self.app / "log", "w+")
        self.addCleanup(self.log.close)
        self.qs = subprocess.Popen(["qs", "-p", str(self.app)], env=env, stdout=self.log, stderr=subprocess.STDOUT)
        self.addCleanup(self.qs.wait)
        self.addCleanup(self.qs.terminate)

    def said(self):
        return (self.app / "log").read_text()

    def states(self):
        return [json.loads(x.split("STATE", 1)[1]) for x in self.said().split("\n")[:-1] if "STATE{" in x]

    def played(self):
        try:
            return [os.path.basename(x) for x in (self.app / "played").read_text().split()]
        except FileNotFoundError:
            return []

    def until(self, check, what):
        def alive():
            if self.qs.poll() is not None:
                raise AssertionError("qs ended:\n" + self.said())
        return until(check, what, alive=alive, said=self.said)

    def test_after_the_disks_password(self):
        self.start('logoReady: true; prompt: "USER PASSWORD?"')
        self.until(lambda: self.played() == ["startup.wav"], "the startup sound")
        self.assertEqual(self.states(), [{"letters": 10, "prompt": True, "asks": "USER PASSWORD?"}])

    def test_the_whole_intro(self):
        self.start()
        self.until(lambda: self.played() == ["startup.wav", "prompt.wav"], "both sounds")
        states = self.until(lambda: self.states()[-1]["prompt"] and self.states(), "the prompt")
        self.assertEqual(states[0], {"letters": 0, "prompt": False, "asks": "PASSWORD?"})
        self.assertFalse([s for s in states if s["prompt"] and s["letters"] < 10])


if __name__ == "__main__":
    unittest.main()
