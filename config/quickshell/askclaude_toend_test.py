#!/usr/bin/env python3
"""Ask Claude's round ↓ (#4953): `.github/ci/check.py --test config/quickshell/askclaude_toend_test.py`.

AskClaudeThread keeps its own Flickable and follow state (it stops at the answer's first line, #3704), so it has the
kit's ClaudeToEnd with that state: hidden while the view follows, shown once you scroll back, and a click glides back
to where the view follows and hides it again. The thread runs in Quickshell offscreen with a stub session (the real
one starts processes), and the numbers come back as JSON."""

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
    property string live: ""
    property var entries: []
    property bool pendingCard: false
    property var card: null
    property string thinkingGlyph: ""
    property real turnAt: 0
}
"""

# The big preview is a layer over the screen, which offscreen has none of
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"

SHELL = r'''
import QtQuick
import QtTest
import Quickshell
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 400
        AskClaudeThread { id: t; anchors.fill: parent }
        TestEvent { id: events }
        property var view: null
        property var toEnd: null
        property var out: ({})
        function find(it) {
            for (const k of it.children) {
                if (!toEnd && k.shown !== undefined && k.follow !== undefined) toEnd = k
                if (!view && k.pinned !== undefined && k.glideToEnd !== undefined) view = k
                find(k)
            }
        }
        function words(n) { let s = ""; for (let i = 0; i < n; i++) s += "word" + i % 13 + (i % 9 === 8 ? ".\n\n" : " "); return s }
        function state() { return { shown: toEnd.shown, opacity: toEnd.opacity, pinned: view.pinned, y: Math.round(view.contentY), target: Math.round(view.target()) } }
        property var steps: [
            () => {
                find(t)
                const es = []
                for (let i = 0; i < 6; i++)
                    es.push({ kind: "you", text: "question " + i }, { kind: "text", text: words(i === 5 ? 20 : 120) })
                t.session.entries = es
            },
            () => { out.start = state() },
            () => { t.session.entries = t.session.entries.concat([{ kind: "you", text: "first" }, { kind: "text", text: words(10) }]) },
            () => { out.firstGrown = state() },
            () => { view.contentY = 0 },
            () => { out.up = state() },
            () => events.mouseClick(toEnd, toEnd.width / 2, toEnd.height / 2, Qt.LeftButton, Qt.NoModifier, -1),
            () => { out.gliding = state() },
            () => {},
            () => { out.clicked = state() },
            () => { t.session.entries = t.session.entries.concat([{ kind: "you", text: "more" }, { kind: "text", text: words(10) }]) },
            () => { out.grown = state() },
        ]
        property int at: 0
        Timer {
            running: true; repeat: true; interval: 400
            onTriggered: {
                if (w.at < w.steps.length) { w.steps[w.at++](); return }
                console.warn("RESULT " + JSON.stringify(w.out))
                running = false
                Qt.quit()
            }
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class AskClaudeToEnd(unittest.TestCase):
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

    def test_hidden_while_following(self):
        s = self.r["start"]
        self.assertTrue(s["pinned"], s)
        self.assertFalse(s["shown"], s)
        self.assertGreater(s["target"], 0, "the conversation is longer than the view")

    def test_a_request_and_its_answer_at_once_stay_followed(self):
        # The Flickable rounds contentY as the content grows: that alone mustn't unpin it and show the ↓
        s = self.r["firstGrown"]
        self.assertEqual((s["pinned"], s["shown"], s["y"]), (True, False, s["target"]), s)

    def test_shown_when_reading_back(self):
        s = self.r["up"]
        self.assertEqual((s["pinned"], s["shown"], s["y"]), (False, True, 0), s)

    def test_a_click_glides_back_and_follows(self):
        g = self.r["gliding"]
        self.assertFalse(g["shown"], "the button fades as the glide starts")
        c = self.r["clicked"]
        self.assertEqual((c["pinned"], c["shown"], c["opacity"]), (True, False, 0), c)
        self.assertEqual(c["y"], c["target"], c)
        n = self.r["grown"]
        self.assertEqual((n["pinned"], n["y"]), (True, n["target"]), "it follows what comes next")
        self.assertGreater(n["target"], c["target"])


if __name__ == "__main__":
    unittest.main()
