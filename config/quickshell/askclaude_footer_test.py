#!/usr/bin/env python3
"""The keys at the foot of Ask Claude's card (#5488): `.github/ci/check.py --test config/quickshell/askclaude_footer_test.py`.

The card lists only what is at hand (AskClaudeKeys.js), and the panel shows it whether the field is out or folded away
under the conversation: review found that a folded field's card (the whole of a turn sent with Enter) showed only the
copy's key, so ⌃C never showed while Claude worked. AskClaudePanel runs in Quickshell offscreen with a stub session and
a stub AskClaudeReady (the real ones start processes); what its footer says comes back as JSON."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# What AskClaudePanel and its parts read of the session, and nothing that runs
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
    property string look: ""
    property bool dictated: false
    property bool unseen: false
    property real lastAt: 0
    property string script: "/bin/true"
    property string stateDir: ""
    property string filesDir: ""
    property string thinkingGlyph: "sparkles"
    property int freshAfter: 900
    property var saved: ({})
    property bool toastViewing: true
    property real barButtonX: -1
    property bool listening: false
    property var dictation: null
    property string draft: ""
    property bool undoable: false
    signal answered()
    signal piecesReturned(var files)
    signal notReady(string text)
    signal showRequested(string text, bool send)
    signal hideRequested()
    signal filesDropped(var paths)
    signal deleteBackRequested(bool word)
    function ask(t, d, f) { return true }
    function stale() { return false }
    function open(id) { return true }
    function openAnywhere(id) {}
    function stop() {}
    function reset() { entries = [] }
    function save(f) {}
    function detach(t) { return false }
    function inlineTarget(r) { return null }
}
"""

READY = """pragma Singleton
import QtQuick
import Quickshell
Singleton {
    property string missing: ""
    property bool working: false
    property string error: ""
    function check() {}
    function fix() { return false }
}
"""

PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"

SHELL = r'''
import QtQuick
import Quickshell
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 700
        AskClaudePanel { id: p; width: 600; maxHeight: 600 }
        readonly property var s: AskClaudeSession
        property var out: ({})
        function all(it, test, acc) {
            for (const k of it.children) { if (test(k)) acc.push(k); all(k, test, acc) }
            return acc
        }
        // KeyFooter: what it says, "" while it is hidden
        function footer() {
            const f = all(p, k => k.capTint !== undefined, [])[0]
            return f && f.visible ? f.text : ""
        }
        property var steps: [
            [50, () => { s.entries = [{ kind: "you", text: "first" }, { kind: "text", text: "An answer." }] }],
            [300, () => { out.answered = { folded: p.folded, footer: w.footer() } }],
            // Enter in the field: the turn starts and the field folds away under the card
            [10, () => { s.busy = true; p.field.begin("again"); p.send("again") }],
            [500, () => { out.working = { folded: p.folded, footer: w.footer() } }],
            [10, () => { s.busy = false }],
            [300, () => { out.done = { folded: p.folded, footer: w.footer() } }],
        ]
        property int at: 0
        Timer {
            running: true; interval: 300
            onTriggered: {
                if (w.at < w.steps.length) {
                    w.steps[w.at++][1]()
                    interval = w.at < w.steps.length ? w.steps[w.at][0] : 50
                    restart()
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
class AskClaudeFooter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            stubs = {"shell.qml": SHELL, "AskClaudeSession.qml": SESSION, "AskClaudeReady.qml": READY}
            for f in HERE.iterdir():
                if f.name not in stubs and f.name != "kit" and not f.name.endswith("_test.py"):
                    (app / f.name).symlink_to(f)
            (app / "kit").mkdir()
            for f in (HERE / "kit").iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "kit" / "AppImagePreview.qml").write_text(PREVIEW)
            for name, text in stubs.items():
                (app / name).write_text(text)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("AskClaudePanel didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_an_answer_lists_no_keys(self):
        self.assertEqual(self.r["answered"]["footer"], "")

    def test_stop_shows_while_claude_works_under_a_folded_field(self):
        w = self.r["working"]
        self.assertTrue(w["folded"], w)
        self.assertEqual(w["footer"], "Ctrl+C: stop")

    def test_stop_goes_once_answered(self):
        self.assertEqual(self.r["done"]["footer"], "")


if __name__ == "__main__":
    unittest.main()
