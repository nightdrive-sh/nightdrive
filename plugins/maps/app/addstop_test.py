#!/usr/bin/env python3
"""Add stop's menu on a route in Maps (AddStop.qml, #6075): what is in it and what a pick of each does; and a click on the button of a row
that opens (RouteFold.qml), which doesn't open it too; and what the red battery's tip says (NeedsCharge.qml). Offscreen, with the mouse."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 300; implicitHeight: 500
        color: look.bg
        AppLook { id: look }
        property var did: []
        QtObject { id: way; property bool returnable: true }
        QtObject {
            id: ideas
            property bool busy: false
            property bool ready: true
            property var kinds: [{ id: "charge", label: "Charge", glyph: "zap", key: "⇧E" }, { id: "food", label: "Food", glyph: "utensils", key: "⇧F" }]
            function press(k) { win.did.push(k.id) }
        }
        Item {
            id: all
            width: 300; height: 500
            AddStop { id: add; c: look; route: way; ideas: ideas; onAddAsked: win.did.push("place"); onReturnAsked: win.did.push("back") }
            RouteFold {
                id: fold
                y: 400; width: 280; c: look; name: "Charging"; sub: "3 stops, 56 min"; glyph: "ev-charger"
                onTurned: win.did.push("turned")
                AppButton { id: button; c: look; strong: true; label: "Add stops"; onClicked: win.did.push("stops") }
            }
            NeedsCharge { id: red; x: 200; y: 300; c: look; there: true; out: 334000 }
        }
        TestCase {
            id: tc; when: false; name: "addstop"; parent: all
            function menu() { for (const i of add.children) if (i.shownItems !== undefined) return i; return null }
            function click(item, x, y) { mouseMove(item, x, y); wait(30); mouseClick(item, x, y); wait(60) }
            function pick(n) {
                click(add, 20, 14)
                const texts = menu().shownItems.map(i => i.text)
                for (let i = 0; i < n; i++) keyClick(Qt.Key_Down)
                keyClick(Qt.Key_Return); wait(400)
                return texts
            }
            function go() {
                const out = {}
                out.all = pick(0); pick(1); pick(2); pick(3)
                way.returnable = false; ideas.ready = false
                out.few = pick(0)
                out.menu = win.did.slice(); win.did = []
                click(fold, 60, 20); click(button, 20, 10)
                out.fold = win.did
                mouseMove(red, 8, 8); wait(800)
                for (const i of red.children) if (i.shown) out.tip = i.text
                red.there = false; red.out = null; mouseMove(all, 5, 200); wait(50); mouseMove(red, 8, 8); wait(800)
                for (const i of red.children) if (i.shown) out.less = i.text
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 400; onTriggered: tc.go() }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AddStop(unittest.TestCase):
    def test_its_menu_and_a_rows_button(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            shutil.copytree(HERE, app, symlinks=False, ignore=shutil.ignore_patterns("web", "*_test.py"))
            (app / "shell.qml").write_text(RUNNER)
            env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")}
            env.update(HOME=tmp, XDG_RUNTIME_DIR=tmp, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
            r = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        said = r.stdout + r.stderr
        m = re.search(r"RESULT (\{.*\})", said)
        self.assertTrue(m, said[-3000:])
        out = json.loads(m[1])
        self.assertEqual(out["all"], ["A place…", "Charging on the way", "Food on the way", "Return to start"])
        self.assertEqual(out["few"], ["A place…"], "no way found, and it ends where it starts")
        self.assertEqual(out["menu"], ["place", "charge", "food", "back", "place"])
        self.assertEqual(out["fold"], ["turned", "stops"], "its button doesn't open the row too")
        self.assertEqual((out.get("tip"), out.get("less")), ("Requires charging to get here\nThis charge lasts about 330 km", "Requires charging"))
        self.assertNotIn("TypeError", said)


if __name__ == "__main__":
    unittest.main()
