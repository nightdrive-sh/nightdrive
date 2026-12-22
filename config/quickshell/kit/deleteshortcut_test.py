#!/usr/bin/env python3
"""⌥⌫ and ⌘⌫ in a field of an app whose window has a ⌘⌫ Shortcut (#5091):
`.github/ci/check.py --test config/quickshell/kit/deleteshortcut_test.py`.

⌥⌫ comes as Ctrl+Backspace (plugins/keyd) or as Alt+Backspace, ⌘⌫ as Meta+Backspace. Home's Shortcut took
the first for ⌘⌫, so a word's delete emptied Claude's field. Here Home's own Shortcut, read from its shell.qml, and the
kit's (AppKeys, for the apps on it: Garage, #5698) get real keys (QtTest's) with a one-line field, an area and Claude's
field focused, in Quickshell offscreen: a word goes, or the line's start, and the window's delete runs only outside them."""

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
PLUGINS = HERE.parents[2] / "plugins"

# The full-screen preview needs a layer surface, which offscreen has none of
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"

# What each app's Shortcut names: the item with the window's keys, and what it deletes with
STUBS = {
    "home": "Item { id: keys; focus: true }\nQtObject { id: edits; function remove() { win.removed++ } }",
    "kit": "Item { id: keys; focus: true }",
}

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 500; implicitHeight: 500
        property int removed: 0
        property bool asking: false
        property bool covered: false
        property var out: ({})
        AppLook { id: look }
        %STUBS%
        %SHORTCUT%
        AppField { id: line; c: look; width: 300 }
        AppTextArea { id: area; c: look; y: 60; width: 300; height: 80 }
        ClaudeThread { id: claude; c: look; y: 160; width: 400; height: 300 }
        TestEvent { id: events }
        // The text field inside a kit part
        function input(o) {
            if (TextKeys.typing(o)) return o
            for (const k of o.children || []) { const f = input(k); if (f) return f }
            return null
        }
        function press(mod) { events.keyClick(Qt.Key_Backspace, mod, -1) }
        Timer {
            running: true; interval: 400
            onTriggered: {
                const mods = { ctrl: Qt.ControlModifier, alt: Qt.AltModifier, meta: Qt.MetaModifier }
                for (const [name, part] of [["line", line], ["area", area], ["claude", claude]]) {
                    const f = win.input(part)
                    for (const m in mods) {
                        f.forceActiveFocus()
                        f.text = "one two three"
                        f.cursorPosition = 7                // after "two"
                        win.removed = 0
                        win.press(mods[m])
                        win.out[name + " " + m] = [f.activeFocus, f.text, win.removed]
                    }
                }
                keys.forceActiveFocus()
                win.removed = 0
                win.press(Qt.MetaModifier)
                win.out.outside = win.removed
                console.warn("RESULT " + JSON.stringify(win.out)); Qt.quit()
            }
        }
        Timer { running: true; interval: 15000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
    }
}
'''


KIT = 'AppKeys { app: "kit"; c: look; list: keys; does: ({ "delete": () => win.removed++ }) }'


def shortcut(app):
    """The app's own Shortcut on ⌘⌫, as its shell.qml has it; the kit's AppKeys has its own"""
    if app == "kit":
        return KIT
    text = (PLUGINS / app / "app/shell.qml").read_text()
    found = [b for b in re.findall(r"^        Shortcut \{\n.*?^        \}\n", text, re.M | re.S) if '"Meta+Backspace"' in b]
    if len(found) != 1:
        raise AssertionError(f"{app}: one Shortcut on Meta+Backspace expected, {len(found)} found")
    return found[0]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class DeleteShortcut(unittest.TestCase):
    def run_app(self, app):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "kit").mkdir()
            for f in HERE.iterdir():
                if f.name != "AppImagePreview.qml":
                    (d / "kit" / f.name).symlink_to(f)
            (d / "kit" / "AppImagePreview.qml").write_text(PREVIEW)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml", "ClipCopy.qml"):
                (d / name).symlink_to(QUICKSHELL / name)
            (d / "shell.qml").write_text(SHELL.replace("%STUBS%", STUBS[app]).replace("%SHORTCUT%", shortcut(app)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(d)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found or found.group(1) == "{}":
            raise AssertionError(f"{app}'s fields didn't run:\n{log}")
        return json.loads(found.group(1))

    def test_keys(self):
        for app in STUBS:
            out = self.run_app(app)
            for field in ("line", "area", "claude"):
                for key, left in (("ctrl", "one  three"), ("alt", "one  three"), ("meta", " three")):
                    with self.subTest(app=app, field=field, key=key):
                        self.assertEqual(out[f"{field} {key}"], [True, left, 0])
            with self.subTest(app=app, field=None):
                self.assertEqual(out["outside"], 1, "⌘⌫ outside a field is the window's")


if __name__ == "__main__":
    unittest.main()
