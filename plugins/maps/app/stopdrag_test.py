#!/usr/bin/env python3
"""A route's place dragged in Maps' sidebar with the mouse (RoutePlaces.qml, #6006): it goes where it is let go, a click still
only picks, ✕ and a right click's menu remove, and a drag whose rows were made again under it moves nothing. Offscreen, on the real Route.qml with
no service to ask."""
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
        implicitWidth: 300; implicitHeight: 400
        color: look.bg
        AppLook { id: look }
        property var gone: []
        QtObject { id: lookup; property var command: ["false"]; function args(...a) { return a } }
        Route { id: route; lookup: lookup }
        Item {
            id: all
            width: 300; height: 400
            RoutePlaces { id: pane; width: 250; c: look; route: route; onRemoved: i => win.gone.push(i) }
        }
        TestCase {
            id: tc; when: false; name: "stopdrag"; parent: all
            property point last
            function to(x, y) { last = Qt.point(x, y); mouseMove(all, x, y, 10, Qt.LeftButton) }
            function mid(i) { return i * pane.step + 17 }
            function drag(i, y) {
                mousePress(all, 100, mid(i))
                for (let n = 1; n <= 8; n++) to(100, mid(i) + (y - mid(i)) * n / 8)
            }
            function release() { mouseRelease(all, last.x, last.y); wait(30) }
            readonly property string order: route.places.map(p => p ? p.name : "").join("")
            function set() {
                const p = (n, lat) => ({ id: "", name: n, kind: "Place", lat: lat, lng: 25 })
                route.picking = ""; route.open = true
                route.order([p("a", 60), p("b", 61), p("c", 62), p("d", 63)])
                wait(30)
            }
            function go() {
                const out = {}
                set(); drag(1, mid(2) + 5); out.held = [pane.lifted, pane.target]; release(); out.down = order
                set(); drag(3, mid(0)); release(); out.first = order
                set(); drag(0, 390); release(); out.last = order
                set(); drag(1, mid(3)); to(100, mid(1)); release(); out.back = order
                set(); mouseClick(all, 100, mid(2)); wait(30); out.click = [order, route.picking, route.slot]
                set(); drag(1, mid(3))
                route.stops = route.stops.map(s => Object.assign({}, s)); wait(30)
                out.again = [pane.lifted, pane.target]
                release(); out.remade = order
                drag(1, mid(2)); release(); out.after = order
                mouseMove(all, 60, mid(1)); wait(30); mouseClick(all, 250 - 17, mid(1)); wait(30)
                out.gone = win.gone.slice(); out.asked = route.picking      // nothing is removed here, as when that is refused
                // The menu of the second of two rows of one place: its own is removed. The first row is Choose another place
                route.order([route.places[0], route.places[1], route.places[0], route.places[2]]); wait(30)
                mouseClick(all, 100, mid(2), Qt.RightButton); wait(200)
                mouseMove(all, 150, mid(2) + 60); wait(30); mouseClick(all, 150, mid(2) + 60); wait(200)
                out.menu = win.gone.slice()
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 400; onTriggered: tc.go() }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class StopDrag(unittest.TestCase):
    def test_dragged(self):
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
        self.assertEqual(out["held"], [1, 2])
        self.assertEqual((out["down"], out["first"], out["last"], out["back"]), ("acbd", "dabc", "bcda", "abcd"))
        self.assertEqual(out["click"], ["abcd", "stop", 1], "a click asks for another in its place")
        self.assertEqual((out["again"], out["remade"], out["after"]), ([-1, -1], "abcd", "acbd"))
        self.assertEqual((out["gone"], out["asked"]), ([1], ""), "✕ isn't a click on its row too")
        self.assertEqual(out["menu"], [1, 2], "a right click's menu removes its own row")
        self.assertNotIn("TypeError", said)


if __name__ == "__main__":
    unittest.main()
