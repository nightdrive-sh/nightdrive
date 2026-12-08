#!/usr/bin/env python3
"""The kit's AppField keeps its Return (#4599): `.github/ci/check.py --test config/quickshell/kit/fieldenter_test.py`.

Qt's TextInput leaves Return unaccepted after its accepted signal. A panel that closed on it was then out of the way, and
the same press went on to the window's keys: in Tasks, a due's time saved with ⏎ also started the task's session. Here a
real key (QtTest's) goes to a field whose panel closes as DuePopup does, moved from the window's content item back
under the window's keys, in Quickshell offscreen."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUICKSHELL = HERE.parent

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 400; implicitHeight: 300
        property var log: ({ accepted: 0, finished: 0, window: 0 })
        property bool shown: true
        AppLook { id: look }
        Item {
            id: keyRoot
            anchors.fill: parent
            focus: true
            Keys.onPressed: e => { if (!w.shown && (e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) w.log.window++ }
            Item {
                id: home
                Item {
                    parent: w.shown ? keyRoot.parent : home
                    visible: w.shown
                    AppField {
                        id: field
                        c: look
                        width: 100
                        onAccepted: { w.log.accepted++; field.input.focus = false; w.shown = false; keyRoot.forceActiveFocus() }
                    }
                    Connections { target: field.input; function onEditingFinished() { w.log.finished++ } }
                }
            }
        }
        TestEvent { id: keys }
        function press(key) { keys.keyClick(key, Qt.NoModifier, -1) }
        function finish() { console.warn("RESULT " + JSON.stringify(w.log)); Qt.quit() }
        Timer {
            running: true; interval: 300
            onTriggered: {
                field.input.forceActiveFocus()
                w.log.focused = field.input.activeFocus
                w.press(Qt.Key_Return)
                w.log.first = w.log.window
                w.press(Qt.Key_Return)          // the next one is the window's
                w.log.second = w.log.window
                w.shown = true
                field.input.forceActiveFocus()
                w.press(Qt.Key_Enter)           // the keypad's
                w.log.keypad = w.log.window
                w.finish()
            }
        }
        Timer { running: true; interval: 15000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class FieldEnter(unittest.TestCase):
    def test_return_stays_in_the_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "kit").symlink_to(HERE)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found or found.group(1) == "{}":
            raise AssertionError("AppField didn't run:\n" + log)
        out = json.loads(found.group(1))
        self.assertTrue(out["focused"], out)
        self.assertEqual(out["first"], 0, "the Return that closed the panel went on to the window")
        self.assertEqual(out["second"], 1, "the next Return is the window's")
        self.assertEqual(out["keypad"], 1, "the keypad's Enter went on to the window")
        self.assertEqual(out["accepted"], 2)
        # Calendar's editor tidies its days and times on it; leaving the field may send it once more
        self.assertGreaterEqual(out["finished"], 2)


if __name__ == "__main__":
    unittest.main()
