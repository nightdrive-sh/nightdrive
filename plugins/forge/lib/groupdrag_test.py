#!/usr/bin/env python3
"""Forge's library with groups, in the window itself (#5455): a group is one row that opens to a list of its parts, a print
dragged onto a group's row goes in that group and one dragged onto the back arrow out of it, and Group… offers the beginning
the names share. Real presses and drags (QtTest) on the real LibraryView, Store and nightforge, offscreen, over a made-up
library: `.github/ci/check.py --test plugins/forge/lib/groupdrag_test.py`."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import groups  # noqa: E402
import library  # noqa: E402

FORGE = Path(__file__).resolve().parents[1]

RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
import "GroupName.js" as GroupName
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 900; implicitHeight: 700
        AppLook { id: look }
        property bool inSidebar: false
        property var opened: []
        function toList() {}
        function openPrint(id) { opened = opened.concat([id]) }
        Store { id: store }
        LibraryMarks { id: marks; store: store }
        QtObject { id: toast; property string text: ""; function show(t, o) { text = t } }
        QtObject { id: prompt; function ask(title, initial, then) { then(initial) } }
        GroupActions { id: groups; store: store; marks: marks; toast: toast; prompt: prompt }
        QtObject { id: actions; function choose() {} function printIt() {} function rename() {} function trash() {} function trashAll() {} }
        LibraryView {
            id: view
            anchors.fill: parent
            c: look; app: win; store: store; actions: actions; marks: marks; together: null; groups: groups
        }
        TestCase {
            id: tc; when: false; name: "groups"
            function settle(test) { for (let i = 0; i < 100 && !test(); i++) wait(100); return test() }
            function row(i) { view.list.positionViewAtIndex(i, ListView.Contain); wait(50); return view.list.itemAtIndex(i) }
            function index(id) { return store.shown.findIndex(p => p.id === id) }
            // From row a's middle to row b's (or to an item's), in steps, as a hand does
            function drag(a, to) {
                const from = row(a), end = to.mapToItem(from, to.width / 2, to.height / 2)
                mousePress(from, 120, from.height / 2)
                for (let s = 1; s <= 8; s++) { mouseMove(from, 120 + (end.x - 120) * s / 8, from.height / 2 + (end.y - from.height / 2) * s / 8); wait(20) }
                mouseRelease(from, end.x, end.y)
            }
            function go() {
                const out = {}
                out.loaded = settle(() => store.loaded && store.prints.length === 4)
                out.rows = store.shown.map(p => p.kind === "group" ? "group:" + p.name + ":" + p.parts.length : p.id)
                const g = store.shown.find(p => p.kind === "group")
                out.printed = g ? g.printed : -1
                out.seconds = g ? g.seconds : -1
                // A click opens it: only its parts, and the back arrow before its name
                mouseClick(row(index("group:Case")), 120, 30)
                out.opened = store.group
                out.inside = store.shown.map(p => p.id)
                mouseClick(view.back, 20, 10)
                out.back = store.group
                // A drag cut short (its row made anew) left the clip behind: the next drag carries only its own
                view.drag.over(store.find("clip"), Qt.point(0, 0))
                // The hook dragged onto the group's row
                drag(index("hook"), row(index("group:Case")))
                out.moved = settle(() => (store.find("hook") || {}).group === "Case")
                out.toast = toast.text
                out.clipStays = !(store.find("clip") || {}).group
                // In the group, the hook dragged onto the back arrow
                store.openGroup("Case"); wait(100)
                drag(index("hook"), view.back)
                out.out = settle(() => store.find("hook") && !store.find("hook").group)
                out.suggest = GroupName.suggest(["Alch Case 4x3 – kansi, oikea", "Alch Case 4x3 – pohja, vasen"])
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + " " + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class GroupsInTheWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["FORGE_LIBRARY"] = os.path.join(tmp, "Prints")
            made = {}
            for added, name in enumerate(["Hook", "Lid", "Base", "Clip"]):
                with library.new(name) as p:
                    p.data.update(added=added, model="a.stl", models=["a.stl"], material="pla", copies=1, max_copies=4,
                                  size=[10, 10, 10], settings={}, changes=[],
                                  slice={"seconds": 600 * (added + 1), "grams": 5, "layers": 50, "warnings": []})
                made[name] = p
            made["Lid"].started({"material": "pla"})
            made["Lid"].ended("done", 1200)
            groups.put([made["Lid"], made["Base"]], "Case")
            # The window's own files, with this shell in place of its own, and nightforge beside them as in the plugin
            app = Path(tmp) / "app"
            app.mkdir()
            for f in (FORGE / "app").iterdir():
                if f.name != "shell.qml":
                    (app / f.name).symlink_to(f)
            (app / "shell.qml").write_text(RUNNER)
            (Path(tmp) / "bin").mkdir()
            (Path(tmp) / "bin" / "nightforge").symlink_to(FORGE / "bin" / "nightforge")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", HOME=tmp)
            for k in [k for k in env if k.startswith("XDG_")]:
                del env[k]
            env["XDG_RUNTIME_DIR"] = tmp       # without one Quickshell takes the user's own, /run/user/UID
            try:
                run = subprocess.run(["qs", "-p", str(app / "shell.qml")], env=env, capture_output=True, text=True, timeout=90)
            finally:
                del os.environ["FORGE_LIBRARY"]
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Quickshell gave no result:\n" + log)
        cls.r = json.loads(found.group(1))
        if "error" in cls.r:
            raise AssertionError(cls.r["error"] + "\n" + log)

    def test_a_group_is_one_row(self):
        self.assertTrue(self.r["loaded"])
        # Where its latest added part is: Base (added 2) comes after Clip (3)
        self.assertEqual(self.r["rows"], ["clip", "group:Case:2", "hook"])
        self.assertEqual((self.r["printed"], self.r["seconds"]), (1, 1200 + 1800))

    def test_it_opens_to_its_parts(self):
        self.assertEqual(self.r["opened"], "Case")
        self.assertEqual(self.r["inside"], ["base", "lid"])
        self.assertEqual(self.r["back"], "")

    def test_a_drag_moves_a_print_in_and_out(self):
        self.assertTrue(self.r["moved"], self.r)
        self.assertEqual(self.r["toast"], "Moved Hook to Case")
        self.assertTrue(self.r["clipStays"])
        self.assertTrue(self.r["out"], self.r)

    def test_the_name_offered(self):
        self.assertEqual(self.r["suggest"], "Alch Case 4x3")


if __name__ == "__main__":
    unittest.main()
