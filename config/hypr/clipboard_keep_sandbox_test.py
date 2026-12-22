#!/usr/bin/env python3
"""What was copied in kitty stays when its window closes (scripts/clipboard-keep, #5680), in the sandbox only:

    nightdrive sandbox exec python3 nightdrive/config/hypr/clipboard_keep_sandbox_test.py

⌘⇧O (the last command's output) and ⌘C in a real kitty, its window closed, then wl-paste; the same with a Qt app's
copy, and wl-copy --clear still empties the clipboard. Elsewhere (CI, your own desktop) it skips itself, as it uses the
clipboard.
"""

import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

IN_SANDBOX = os.path.exists("/run/.containerenv") and bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"))
KEEP = Path(__file__).resolve().parent / "scripts/clipboard-keep"
SOCK = "unix:/tmp/clipboard-keep-test.sock"
QT = """
import QtQuick
import Quickshell
FloatingWindow {
    implicitWidth: 300; implicitHeight: 200; title: "clip-probe-5680"
    TextInput { id: t; text: "from Qt"; focus: true; anchors.fill: parent }
    Timer { interval: 1500; running: true; onTriggered: { t.selectAll(); t.copy() } }
}
"""


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=20)


def clipboard():
    p = run("timeout", "3", "wl-paste", "--no-newline")
    return p.stdout if p.returncode == 0 else ""


def until(test, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.2)
    return False


def window(field, value):
    return any(c.get(field) == value for c in json.loads(run("hyprctl", "-j", "clients").stdout or "[]"))


@unittest.skipUnless(IN_SANDBOX, "needs the sandbox's Hyprland (nightdrive sandbox exec)")
class KeepInHyprland(unittest.TestCase):
    def setUp(self):
        # The session's own, else (the sandbox came up before this file) one for the test: a second one exits at once
        keeper = subprocess.Popen([str(KEEP)])
        self.addCleanup(keeper.wait)
        self.addCleanup(keeper.kill)
        run("wl-copy", "--clear")
        time.sleep(0.5)

    def kitty(self):
        p = subprocess.Popen(["kitty", "-o", "allow_remote_control=yes", "--listen-on", SOCK, "bash"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertTrue(until(lambda: run("kitten", "@", "--to", SOCK, "ls").returncode == 0), "kitty didn't start")
        time.sleep(1)
        run("kitten", "@", "--to", SOCK, "send-text", "echo kept-5680\\r")
        time.sleep(1)
        return p

    def shortcut(self, mods, key):
        run("hyprctl", "dispatch",
            'hl.dsp.send_shortcut({ mods = "%s", key = "%s", window = "class:kitty" })' % (mods, key))

    def close(self, which, program):
        run("hyprctl", "dispatch", 'hl.dsp.window.close({ window = "%s" })' % which)
        program.wait(10)
        time.sleep(0.5)

    def test_kitty_last_output(self):
        p = self.kitty()
        self.shortcut("SUPER SHIFT", "O")
        self.assertTrue(until(lambda: clipboard() == "kept-5680"), "⌘⇧O didn't copy")
        self.close("class:kitty", p)
        self.assertEqual(clipboard(), "kept-5680")

    def test_kitty_copy(self):
        p = self.kitty()
        # ⌘C as Hyprland sends it, on a selection: kitty has no key for one, so the mouse's stands in
        run("kitten", "@", "--to", SOCK, "action", "mouse_select_command_output")
        self.shortcut("CTRL", "Insert")
        if not until(lambda: "kept-5680" in clipboard(), 3):
            self.skipTest("nothing could be selected in kitty")
        self.close("class:kitty", p)
        self.assertIn("kept-5680", clipboard())

    def test_qt_app(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "shell.qml").write_text(QT)
            p = subprocess.Popen(["qs", "-p", d], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.addCleanup(p.wait)
            self.addCleanup(p.kill)
            self.assertTrue(until(lambda: window("title", "clip-probe-5680")))
            run("hyprctl", "dispatch", 'hl.dsp.focus({ window = "title:clip-probe-5680" })')
            self.assertTrue(until(lambda: clipboard() == "from Qt"), "the Qt app didn't copy")
            p.terminate()
            p.wait(10)
            time.sleep(0.5)
            self.assertEqual(clipboard(), "from Qt")

    def test_cleared_on_purpose(self):
        p = self.kitty()
        self.shortcut("SUPER SHIFT", "O")
        self.assertTrue(until(lambda: clipboard() == "kept-5680"))
        run("wl-copy", "--clear")
        time.sleep(1)
        self.assertEqual(clipboard(), "")
        p.kill()


if __name__ == "__main__":
    unittest.main()
