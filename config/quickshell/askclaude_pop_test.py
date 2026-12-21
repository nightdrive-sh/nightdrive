#!/usr/bin/env python3
"""Ask Claude's Pop in the conversation (#5487): `.github/ci/check.py --test config/quickshell/askclaude_pop_test.py`.

A request sent from Ask Claude shows at once (provisional) and rises in, its steps slide in and its answer comes a
line at a time (AskClaudeThread, AskClaudeRevealer); one read back doesn't. The review's cases (#5487):
- a request that never starts (busy goes before starting does) leaves nothing behind: the next one rises as its own;
- while a follow-up is on its way, the turn before keeps its request and robot;
- a step's slide goes on when its row is made anew (entries change within it), rather than snapping in.
The thread runs in Quickshell offscreen with a stub session (the real one starts processes); the numbers come back as
JSON."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# The session's shape as AskClaudeThread reads it, and nothing that runs
SESSION = """pragma Singleton
import QtQuick
import Quickshell
Singleton {
    property bool busy: false
    property bool starting: false
    property string pending: ""
    property var pendingFiles: []
    property string live: ""
    property var entries: []
    property bool pendingCard: false
    property var card: null
    property real turnAt: 0
    property var cards: []
    property string sessionId: ""
}
"""

# The big preview is a layer over the screen, which offscreen has none of
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 700
        AskClaudeThread { id: t; anchors.fill: parent; maxHeight: 700 }
        readonly property var s: t.session
        property var out: ({})
        function all(it, test, acc) {
            for (const k of it.children) { if (test(k)) acc.push(k); all(k, test, acc) }
            return acc
        }
        // The turns' tops drawn in the Repeater (not lastTop, which is the Flickable's own child)
        function tops() { return all(t, k => k.botY !== undefined && k.visible && k.parent && k.parent.modelData !== undefined, []) }
        function topOpacity(text) { const k = tops().find(x => x.text === text); return k ? k.opacity : -1 }
        function step(text) { return all(t, k => k.bornAt !== undefined && k.inMs !== undefined && k.visible && k.text === text, [])[0] }
        function reveal() { return t.revealer }
        property var steps: [
            // A conversation with one answer
            [50, () => { s.entries = [{ kind: "you", text: "first" }, { kind: "text", text: "An answer." }] }],
            // A request that fails to start: busy goes, then starting, before the rise
            [100, () => { s.pending = "never"; s.busy = true; s.starting = true }],
            [40, () => { s.busy = false }],
            [10, () => { s.starting = false }],
            [300, () => { out.failed = { expecting: t.expecting, provisional: t.provisional } }],
            // A follow-up: shown at once, the turn before keeping its request
            [10, () => { s.pending = "second"; s.busy = true; s.starting = true }],
            [300, () => { out.onItsWay = { expecting: t.expecting, provisional: t.provisional, before: w.topOpacity("first") } }],
            [10, () => { s.entries = s.entries.concat([{ kind: "you", text: "second" }]); s.starting = false }],
            [100, () => { out.arrived = { provisional: t.provisional, before: w.topOpacity("first"), own: w.topOpacity("second") } }],
            // A step, and its row made anew within its slide
            [10, () => { s.entries = s.entries.concat([{ kind: "step", id: "a", text: "Looked", state: "run" }]) }],
            [60, () => { s.entries = s.entries.map(e => e.id === "a" ? Object.assign({}, e, { text: "Looked twice" }) : e) }],
            [40, () => { const k = w.step("Looked twice"); out.slide = { opacity: k ? k.opacity : -1 } }],
            [500, () => { const k = w.step("Looked twice"); out.slid = { opacity: k ? k.opacity : -1 } }],
            // The answer, a line at a time (#5579)
            [10, () => { s.live = "- one\n- two\n- three\n- four\n- five\n- six\n- seven\n- eight\n" }],
            [150, () => { out.revealing = { shown: w.reveal().shown, active: w.reveal().active } }],
            [1200, () => { out.revealed = { shown: w.reveal().shown, active: w.reveal().active } }],
            [10, () => { const l = s.live; s.live = ""; s.entries = s.entries.concat([{ kind: "text", text: l }]); s.busy = false }],
            [100, () => { out.done = { expecting: t.expecting } }],
        ]
        property int at: 0
        Timer {
            id: tick
            running: true; interval: 200
            onTriggered: {
                if (w.at < w.steps.length) {
                    w.steps[w.at++][1]()
                    if (w.at < w.steps.length) { interval = w.steps[w.at][0]; restart() } else { interval = 50; restart() }
                    return
                }
                console.warn("RESULT " + JSON.stringify(w.out))
                Qt.quit()
            }
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AskClaudePop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            for f in HERE.iterdir():
                if f.name not in ("shell.qml", "AskClaudeSession.qml", "kit") and not f.name.endswith("_test.py"):
                    (app / f.name).symlink_to(f)
            (app / "kit").mkdir()
            for f in (HERE / "kit").iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "kit" / "AppImagePreview.qml").write_text(PREVIEW)
            (app / "AskClaudeSession.qml").write_text(SESSION)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("AskClaudeThread didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_a_request_that_never_started_leaves_nothing(self):
        self.assertEqual(self.r["failed"], {"expecting": False, "provisional": False})

    def test_a_follow_up_shows_at_once_and_keeps_the_turn_before(self):
        w = self.r["onItsWay"]
        self.assertEqual((w["expecting"], w["provisional"]), (True, True), w)
        self.assertEqual(w["before"], 1, "the first turn's request stays while the second is on its way")
        a = self.r["arrived"]
        self.assertEqual(a, {"provisional": False, "before": 1, "own": 0}, "the new one is lastTop's once its entry is there")

    def test_a_step_slides_on_when_its_row_is_made_anew(self):
        self.assertGreater(self.r["slide"]["opacity"], 0)
        self.assertLess(self.r["slide"]["opacity"], 1, "still sliding in, not snapped")
        self.assertEqual(self.r["slid"]["opacity"], 1)

    def test_the_answer_comes_line_by_line(self):
        self.assertTrue(self.r["revealing"]["active"])
        self.assertLess(self.r["revealing"]["shown"], 8)
        self.assertEqual(self.r["revealed"], {"shown": 8, "active": False})

    def test_done_when_it_ends(self):
        self.assertEqual(self.r["done"], {"expecting": False})


if __name__ == "__main__":
    unittest.main()
