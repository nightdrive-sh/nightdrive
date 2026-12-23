#!/usr/bin/env python3
"""The desktop's dialogs on DialogWindow.qml (#5781) answer to their keys and to a click outside the card:
`.github/ci/check.py --test config/quickshell/dialogs_test.py`.

PowerDialog, CodeDialog and SharePicker run in Quickshell offscreen, in a home whose power command only writes down what it was
asked, and real keys and clicks (QtTest's) go to them. A held Enter mustn't shut down (#4760)."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARTS = ("DialogHead.qml", "DialogTile.qml", "Theme.qml", "Icons.qml", "AppIcon.qml", "WebappClass.js", "kit")

SCREENS = """pragma Singleton
import Quickshell
Singleton { readonly property var shown: [{ name: "eDP-1" }] }
"""

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
ShellRoot {
    id: root
    property var out: ({})
    property int at: 0
    PowerDialog { id: power }
    CodeDialog { id: code }
    SharePicker { id: share }
    TestEvent { id: ev }
    function key(k) { ev.keyClick(k, Qt.NoModifier, -1) }
    function click(w, x, y) { ev.mouseClick(w.contentItem, x, y, Qt.LeftButton, Qt.NoModifier, -1) }
    function offer() {
        share.reply = Quickshell.env("HOME") + "/fifo"
        share.windows = share.parseWindows("7[HC>]kitty[HT>]One[HE>]0[HA>]8[HC>]foo[HT>]Two[HE>]0[HA>]")
        share.windowsShown = false; share.index = 0; share.present()
    }

    // One after another, each once the window before it is up or gone
    readonly property var steps: [
        () => power.show(),
        () => { out.power_first = power.index; key(Qt.Key_Left); key(Qt.Key_Left); out.power_left = power.index
                key(Qt.Key_Tab); out.power_tab = power.index; key(Qt.Key_Escape); out.power_escape = power.open },
        () => power.show(),
        () => { click(power, power.width / 2, power.height / 2 + power.cardHeight / 2 - 4); out.power_on_card = power.open
                click(power, 3, 3); out.power_outside = power.open },
        () => power.show(),
        () => { const held = { key: Qt.Key_Return, isAutoRepeat: true, accepted: false }
                power.key(held); out.power_held = power.open && held.accepted
                key(Qt.Key_Right); key(Qt.Key_Return); out.power_enter = power.open },
        () => code.show("smartphone", "AirPlay", "1234", "Type it"),
        () => { key(Qt.Key_A); out.code_other = code.open; key(Qt.Key_Return); out.code_enter = code.open },
        () => offer(),
        () => { key(Qt.Key_Right); key(Qt.Key_Return); out.share_list = share.windowsShown
                key(Qt.Key_Backspace); out.share_back = share.open && !share.windowsShown && share.index === 1 },
        () => { key(Qt.Key_Escape); out.share_escape = share.open }
    ]
    Timer {
        running: true; repeat: true; interval: 150
        onTriggered: {
            if (root.at >= root.steps.length) { console.warn("RESULT " + JSON.stringify(root.out)); Qt.quit(); return }
            try { root.steps[root.at++]() } catch (e) { root.out.error = String(e) + " at step " + root.at }
        }
    }
}
'''


def as_floating(qml):
    """Offscreen has no layer shell: the same window as a FloatingWindow, without the layer-shell lines"""
    if qml.count("\nPanelWindow {") != 1:
        raise AssertionError("DialogWindow.qml is no longer a PanelWindow: update as_floating()")
    qml = qml.replace("\nPanelWindow {", "\nFloatingWindow {\n    implicitWidth: 1200; implicitHeight: 800")
    return "\n".join(line for line in qml.splitlines()
                     if not line.lstrip().startswith(("WlrLayershell.", "exclusionMode:", "anchors { top: true;")))


def without_layer(qml):
    return "\n".join(line for line in qml.splitlines() if not line.lstrip().startswith("WlrLayershell."))


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Dialogs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app, scripts = Path(tmp) / "app", Path(tmp) / ".config/hypr/scripts"
            app.mkdir()
            scripts.mkdir(parents=True)
            asked = Path(tmp) / "asked"
            (scripts / "power").write_text(f'#!/bin/sh\necho "$*" >> "{asked}"\n')
            (scripts / "power").chmod(0o755)
            (app / "DialogWindow.qml").write_text(as_floating((HERE / "DialogWindow.qml").read_text()))
            for name in ("PowerDialog.qml", "CodeDialog.qml", "SharePicker.qml"):
                (app / name).write_text(without_layer((HERE / name).read_text()))
            for name in PARTS:
                (app / name).symlink_to(HERE / name)
            (app / "MainScreen.qml").write_text(SCREENS)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, HOME=tmp, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            log = run.stdout + run.stderr
            cls.asked = asked.read_text() if asked.exists() else ""
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("the dialogs didn't run:\n" + log)
        cls.out = json.loads(found.group(1))
        if "error" in cls.out:
            raise AssertionError(cls.out["error"] + "\n" + log)

    def test_the_keys_move_and_close(self):
        self.assertEqual([self.out[k] for k in ("power_first", "power_left", "power_tab")], [4, 2, 3])
        self.assertFalse(self.out["power_escape"], "Esc left the power dialog open")

    def test_a_click_closes_it_only_outside_the_card(self):
        self.assertTrue(self.out["power_on_card"], "a click on the card closed it")
        self.assertFalse(self.out["power_outside"], "a click outside the card left it open")

    def test_enter_does_what_is_picked_but_a_held_one_nothing(self):
        self.assertTrue(self.out["power_held"], "a held Enter acted")
        self.assertFalse(self.out["power_enter"])
        self.assertEqual(self.asked, "lock --by button\n")     # from Shut down on, round to the first

    def test_the_code_closes_with_enter_only(self):
        self.assertTrue(self.out["code_other"])
        self.assertFalse(self.out["code_enter"])

    def test_share_goes_to_the_windows_and_back(self):
        self.assertTrue(self.out["share_list"])
        self.assertTrue(self.out["share_back"])
        self.assertFalse(self.out["share_escape"])


if __name__ == "__main__":
    unittest.main()
