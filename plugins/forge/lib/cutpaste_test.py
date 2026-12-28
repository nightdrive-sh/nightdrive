#!/usr/bin/env python3
"""x, v and c in Forge's library (#5531; app/WindowKeys.qml, GroupActions.qml): prints marked with s (or the picked one)
are cut with x and moved with v into the group whose list is open, or out of their group in the library; ⌘X ⌘V do the
same, Esc lets a cut go, and c says a print isn't copied. The keys are given to WindowKeys.pressed() over the real
Store, LibraryMarks, GroupActions and nightforge, offscreen, on a made-up library with one group:
`.github/ci/check.py --test plugins/forge/lib/cutpaste_test.py`."""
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
            function press(t, ctrl) {
                const k = { s: Qt.Key_S, x: Qt.Key_X, v: Qt.Key_V, c: Qt.Key_C, esc: Qt.Key_Escape }[t]
                const e = { key: k, text: t === "esc" || ctrl ? "" : t, isAutoRepeat: false, accepted: false,
                            modifiers: ctrl ? Qt.ControlModifier : Qt.NoModifier }
                keys.pressed(e)
                return e.accepted
            }
            function id(name) { return (store.prints.find(p => p.name === name) || {}).id }
            function groupOf(name) { return (store.find(id(name)) || {}).group || "" }
            function pickName(name) { store.picked = id(name); wait(50) }
            function go() {
                const out = {}
                out.loaded = settle(() => store.loaded && store.prints.length === 4 && groupOf("Case lid") === "Case")
                // Two loose prints marked with s, cut with x, faded, and moved into Case with v in its list
                pickName("Hook"); press("s")
                pickName("Clip"); press("s")
                out.marked = marks.count
                out.cutAccepted = press("x")
                out.cut = groups.cut.length
                out.marksAfterCut = marks.count
                out.hookCut = groups.isCut(store.find(id("Hook")))
                out.cutToast = toast.text
                store.openGroup("Case"); wait(100)
                out.pasteAccepted = press("v")
                out.intoGroup = settle(() => groupOf("Hook") === "Case" && groupOf("Clip") === "Case")
                out.cutAfter = groups.cut.length
                out.pasteToast = toast.text
                // One picked in the group's list, cut with ⌘X and moved out with ⌘V in the library
                pickName("Hook"); press("x", true)
                store.closeGroup(); wait(100)
                press("v", true)
                out.outOfGroup = settle(() => groupOf("Hook") === "" && groupOf("Clip") === "Case")
                // v with nothing cut, Esc letting a cut go, and c
                press("v"); out.nothing = toast.text
                pickName("Hook"); press("x"); out.escAccepted = press("esc"); out.uncut = groups.cut.length
                press("c"); out.copy = win.said[win.said.length - 1] || ""
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + " " + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class CutPaste(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["FORGE_LIBRARY"] = os.path.join(tmp, "Prints")
            for added, name in enumerate(["Hook", "Case lid", "Case base", "Clip"]):
                with library.new(name) as p:
                    if name.startswith("Case"):
                        p.data["group"] = "Case"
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

    def test_marked_cut_and_pasted_into_a_group(self):
        self.assertTrue(self.r["loaded"], self.r)
        self.assertEqual(self.r["marked"], 2)
        self.assertTrue(self.r["cutAccepted"])
        self.assertEqual(self.r["cut"], 2)
        self.assertEqual(self.r["marksAfterCut"], 0)
        self.assertTrue(self.r["hookCut"])
        self.assertIn("Cut 2 prints", self.r["cutToast"])
        self.assertTrue(self.r["pasteAccepted"])
        self.assertTrue(self.r["intoGroup"], self.r)
        self.assertEqual(self.r["cutAfter"], 0)
        self.assertEqual(self.r["pasteToast"], "Moved 2 prints to Case")

    def test_one_cut_out_of_its_group(self):
        self.assertTrue(self.r["outOfGroup"], self.r)

    def test_nothing_cut_esc_and_copy(self):
        self.assertIn("Nothing cut", self.r["nothing"])
        self.assertTrue(self.r["escAccepted"])
        self.assertEqual(self.r["uncut"], 0)
        self.assertIn("isn't copied", self.r["copy"])


if __name__ == "__main__":
    unittest.main()
