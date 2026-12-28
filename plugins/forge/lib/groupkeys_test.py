#!/usr/bin/env python3
"""⌘G and ⌘⇧G in Forge's library (#5462; app/WindowKeys.qml): ⌘G gives the marked prints, or the picked one, to Group…
with their shared beginning offered; ⌘⇧G takes a group's row apart, and takes prints in a group out of it. The keys are
given to WindowKeys.pressed() over the real Store, LibraryMarks, GroupActions and nightforge, offscreen, on a made-up
library: `.github/ci/check.py --test plugins/forge/lib/groupkeys_test.py`."""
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
ShellRoot {
    Item {
        id: win
        property bool templateOpen: false
        property string view: "library"
        property bool pageOpen: false
        property bool inSidebar: false
        property var views: [{ id: "library" }]
        property var said: []
        function say(t) { said = said.concat([t]) }
        Store { id: store }
        LibraryMarks { id: marks; store: store }
        QtObject { id: toast; property string text: ""; function show(t, o) { text = t } }
        // Group…'s field: the title and name it offers kept, and taken as offered
        QtObject {
            id: prompt
            property var asked: []
            function ask(title, initial, then) { asked = asked.concat([title + " | " + initial]); then(initial) }
        }
        GroupActions { id: groups; store: store; marks: marks; toast: toast; prompt: prompt }
        QtObject { id: look; property var pointedRow: null; function moved(e) {} function stepFrom(view, i, d) { return i + d } }
        WindowKeys {
            id: keys
            c: look; list: win; win: win; store: store; draft: null; actions: null; toast: toast; printMarks: marks; library: null; history: null
            page: null; templates: null; templatePage: null; designs: null; groups: groups
        }
        TestCase {
            id: tc; when: false; name: "groupkeys"
            function settle(test) { for (let i = 0; i < 100 && !test(); i++) wait(100); return test() }
            function key(shift) {
                const e = { key: Qt.Key_G, text: shift ? "G" : "g", isAutoRepeat: false, accepted: false,
                            modifiers: Qt.ControlModifier | (shift ? Qt.ShiftModifier : 0) }
                keys.pressed(e)
                return e.accepted
            }
            function id(name) { return (store.prints.find(p => p.name === name) || {}).id }
            function pick(i) { store.picked = i; wait(50) }
            function go() {
                const out = {}
                out.loaded = settle(() => store.loaded && store.prints.length === 4)
                // Lid and base marked: ⌘G groups them, their shared beginning offered
                marks.only([id("Case lid"), id("Case base")])
                out.marked = marks.count
                out.accepted = key(false)
                out.grouped = settle(() => (store.find(id("Case lid")) || {}).group === "Case" && (store.find(id("Case base")) || {}).group === "Case")
                out.asked = prompt.asked.slice()
                out.picked = store.picked
                // ⌘G on a group's row says so and asks nothing
                const n = prompt.asked.length
                key(false)
                out.askedAgain = prompt.asked.length !== n
                // ⌘G with one print picked and none marked
                pick(id("Hook")); key(false)
                out.one = settle(() => (store.find(id("Hook")) || {}).group === "Hook")
                // ⌘⇧G on the group's row: taken apart, its prints stay
                pick("group:Case"); key(true)
                out.ungrouped = settle(() => store.find(id("Case lid")) && !store.find(id("Case lid")).group && !store.find(id("Case base")).group)
                out.toast = toast.text
                // ⌘⇧G on a print in a group (in its list): out of it
                store.openGroup("Hook"); wait(100); pick(id("Hook")); key(true)
                out.takenOut = settle(() => store.find(id("Hook")) && !store.find(id("Hook")).group)
                // ⌘⇧G on a print in no group
                store.closeGroup(); wait(100); pick(id("Clip")); key(true)
                out.said = win.said
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + " " + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class GroupKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["FORGE_LIBRARY"] = os.path.join(tmp, "Prints")
            for added, name in enumerate(["Hook", "Case lid", "Case base", "Clip"]):
                with library.new(name) as p:
                    p.data.update(added=added, model="a.stl", models=["a.stl"], material="pla", copies=1, max_copies=4,
                                  size=[10, 10, 10], settings={}, changes=[],
                                  slice={"seconds": 600, "grams": 5, "layers": 50, "warnings": []})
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

    def test_cmd_g_groups_the_marked(self):
        self.assertTrue(self.r["loaded"])
        self.assertEqual(self.r["marked"], 2)
        self.assertTrue(self.r["accepted"])
        self.assertTrue(self.r["grouped"], self.r)
        self.assertEqual(self.r["asked"], ["A group for 2 prints | Case"])
        self.assertEqual(self.r["picked"], "group:Case")

    def test_cmd_g_on_a_group_asks_nothing(self):
        self.assertFalse(self.r["askedAgain"])
        self.assertIn("is a group already", self.r["said"][0])

    def test_cmd_g_with_one_picked(self):
        self.assertTrue(self.r["one"], self.r)

    def test_cmd_shift_g_ungroups(self):
        self.assertTrue(self.r["ungrouped"], self.r)
        self.assertEqual(self.r["toast"], "Case is taken apart: its prints stay")
        self.assertTrue(self.r["takenOut"], self.r)
        self.assertEqual(self.r["said"][-1], "Clip is in no group")


if __name__ == "__main__":
    unittest.main()
