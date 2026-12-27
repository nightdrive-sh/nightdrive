#!/usr/bin/env python3
"""A favourite dragged in Maps' sidebar with the mouse (MapsSidebar.qml, SideRows.qml, #6065): it goes where it is let go, never over
Home and Work nor out of a folded list, the rest of a long list comes at the edge, and a drag whose rows were made again under it moves
nothing. Offscreen, on the real sidebar and Favourites.qml's own move, whose command doesn't answer here."""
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
        implicitWidth: 300; implicitHeight: 600
        color: look.bg
        AppLook { id: look }
        property var clicks: []
        QtObject {
            id: lookup
            property var place: null
            property var recents: []
            property var command: ["false"]
            function args(...a) { return a }
            function same(a, b) { return a.name === b.name }
        }
        Route { id: route; lookup: lookup }
        Favourites { id: favourites; lookup: lookup }
        QtObject { id: services; property bool on: false; property var list: []; property var places: []; property var listed: [] }
        QtObject { id: none }
        SideRows { id: rows; favourites: favourites; lookup: lookup; route: route; trips: QtObject { property var list: [] } }
        Item {
            id: all
            width: 300; height: 600
            MapsSidebar {
                id: side
                width: 240; height: 600
                c: look; favourites: favourites; route: route; chargers: none; services: services; traffic: none; routeRows: none; rows: rows
                onPicked: i => win.clicks.push(i)
            }
        }
        TestCase {
            id: tc; when: false; name: "favdrag"; parent: all
            property point last
            function row(name, item) {
                for (const i of (item || side).children) {
                    if (i.label === name && i.visible) return i
                    const r = row(name, i)
                    if (r) return r
                }
                return null
            }
            function mid(name) { return row(name).mapToItem(all, 0, 18).y }
            function to(y) { last = Qt.point(100, y); mouseMove(all, 100, y, 10, Qt.LeftButton) }
            function drag(name, y) {
                const from = mid(name)
                mousePress(all, 100, from)
                for (let n = 1; n <= 8; n++) to(from + (y - from) * n / 8)
            }
            function release() { mouseRelease(all, last.x, last.y); wait(30) }
            readonly property string order: favourites.list.map(f => f.name).join("")
            function set(names) {
                favourites.list = [{ key: "h", name: "Home", which: "home", lat: 1, lng: 1 }]
                    .concat(names.split("").map((n, i) => ({ key: n, name: n, which: "", saved: true, lat: 60, lng: i })))
                favourites.seen = true
                rows.saved.open = false; lookup.place = null
                wait(40)
            }
            function go() {
                const out = {}, long = "abcdefghijklmnopqrstuvwxyz"
                set("abcd"); drag("b", mid("c") + 5); out.held = [side.lifted, side.target]; release(); out.down = order
                set("abcd"); drag("d", mid("a")); release(); out.first = order
                set("abcd"); drag("c", 30); release(); out.top = order
                set("abcd"); drag("b", mid("d")); to(mid("b") - side.pulled); release(); out.back = order
                set("abcd"); mouseClick(all, 100, mid("c")); wait(30); out.click = [order, win.clicks.slice()]
                set("abcd"); drag("Home", mid("c")); out.home = side.lifted; release(); out.stays = order
                set("abcd"); drag("a", mid("d"))
                favourites.list = favourites.list.map(f => Object.assign({}, f)); wait(30)
                out.again = [side.lifted, side.target]; release(); out.remade = order
                // Folded: Home, Work and a to h show
                set(long); drag("a", 590); release(); out.folded = order.slice(0, 13)
                set(long); lookup.place = favourites.list[21]; wait(40)          // u, the last of those that show
                drag("a", 590); release(); out.past = order.slice(0, 13)
                set(long); lookup.place = favourites.list[21]; wait(40)
                drag("u", mid("b")); release(); out.up = order.slice(0, 13)
                // Open, and longer than the window: held at its foot the rest comes
                set(long); rows.saved.open = true; wait(40)
                drag("a", 595); tryVerify(() => side.target === 27, 8000); release(); out.end = order
                // Services take the sidebar in the middle of one
                set("abcd"); drag("a", mid("d")); services.on = true; wait(30); release(); services.on = false; wait(30)
                out.taken = [order, side.lifted, side.lifting === null]
                // By the keys it slides: on its way at first, and there in the end
                set("abcd"); lookup.place = favourites.list[1]; wait(40)
                const was = mid("a"); rows.step(1); wait(20)
                const early = mid("a"); wait(400)
                out.slid = [order, was <= early && early < mid("a"), Math.round(mid("a") - was) === side.rowStep]
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 400; onTriggered: tc.go() }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class FavouriteDrag(unittest.TestCase):
    def test_dragged(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            shutil.copytree(HERE, app, symlinks=False, ignore=shutil.ignore_patterns("web", "*_test.py"))
            (app / "shell.qml").write_text(RUNNER)
            (Path(tmp) / "lib").mkdir()
            (Path(tmp) / "lib/favourites.py").write_text("import time\ntime.sleep(60)\n")        # never answers: the list stays as it was moved here
            env = {k: v for k, v in os.environ.items() if k not in ("WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE")}
            env.update(HOME=tmp, XDG_RUNTIME_DIR=tmp, XDG_STATE_HOME=tmp, XDG_DATA_HOME=tmp, XDG_CONFIG_HOME=tmp, QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
            r = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        said = r.stdout + r.stderr
        m = re.search(r"RESULT (\{.*\})", said)
        self.assertTrue(m, said[-3000:])
        out = json.loads(m[1])
        self.assertEqual(out["held"], [3, 4])
        self.assertEqual((out["down"], out["first"], out["top"], out["back"]), ("Homeacbd", "Homedabc", "Homecabd", "Homeabcd"))
        self.assertEqual(out["click"], ["Homeabcd", [4]])
        self.assertEqual((out["home"], out["stays"]), (-1, "Homeabcd"))
        self.assertEqual((out["again"], out["remade"]), ([-1, -1], "Homeabcd"))
        self.assertEqual((out["folded"], out["past"]), ("Homebcdefghai",) * 2, "never out of what shows")
        self.assertEqual(out["up"], "Homeaubcdefgh")
        self.assertEqual(out["end"], "Homebcdefghijklmnopqrstuvwxyza")
        self.assertEqual(out["taken"], ["Homeabcd", -1, True])
        self.assertEqual(out["slid"], ["Homebacd", True, True])
        self.assertNotIn("TypeError", said)


if __name__ == "__main__":
    unittest.main()
