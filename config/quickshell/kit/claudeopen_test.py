#!/usr/bin/env python3
"""A conversation opened shows its lines, or the turning mark while it can't (#5060): `.github/ci/check.py --test
config/quickshell/kit/claudeopen_test.py`.

A long conversation opened after a short one left Tasks' Claude pane empty, with no mark and no words, until a scroll:
its replies (Tasks' MessageText, a Column) are made 0 px high and grow by thousands of px together, and the view then
had its rows but none made, at the place it took for its start, which a positionViewAtBeginning there didn't refill.
ClaudeThread runs in Quickshell offscreen with such a reply, and the numbers come back as JSON. Also: the mark while the
first read hasn't come, none once the rows are drawn, and the empty pane's words for a thread with nothing in it."""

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

WORDS = "the window reads the thread again and shows what it has said so far while the turn runs on".split()


def words(n, k=0):
    return " ".join(WORDS[(i * 7 + k) % len(WORDS)] + (".\n\n" if i % 23 == 22 else "") for i in range(n))


# A short conversation, and a long one as a task's run has: its long first prompt, steps and replies, and a last
# reply longer than the pane that ends in the done line
SHORT = [{"role": "user", "kind": "text", "text": "Hi"}, {"role": "assistant", "kind": "text", "text": words(40)}]
LONG = [{"role": "user", "kind": "text", "text": words(900)}]
for k in range(10):
    LONG += [{"role": "assistant", "kind": "tool", "text": "Bash: ls"},
             {"role": "assistant", "kind": "text", "text": words(20 + k * 3, k)}]
LONG += [{"role": "assistant", "kind": "tool", "text": "Bash: ls"},
         {"role": "assistant", "kind": "text",
          "text": "- " + "\n- ".join(words(25, j) for j in range(14)) + "\n\n✅ Valmis: #12"}]

SHELL = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 520; implicitHeight: 790
        AppLook { id: look }
        ClaudeThread {
            id: t; anchors.fill: parent; c: look; hasSession: true; where: ""
            // As Tasks' MessageText: a Column, whose height comes only at its layout
            reply: Component {
                Column {
                    property string text: ""
                    property var linkMenu: null
                    spacing: 12
                    ClaudeReply { width: parent.width; c: look; text: parent.text; visible: text !== "" }
                    Rectangle { width: parent.width; height: 44; visible: /Valmis/.test(parent.text) }
                }
            }
        }
        property var shortLines: @SHORT@
        property var longLines: @LONG@
        property var list: null
        property var mark: null
        property var empty: null
        function find(it) {
            for (const k of it.children) {
                if (!list && k.verticalLayoutDirection === ListView.BottomToTop) list = k
                if (!mark && k.after !== undefined && k.late !== undefined) mark = k
                if (!empty && k.room !== undefined && k.title !== undefined) empty = k
                find(k)
            }
        }
        // The newest row: whether it is made, and its end from the view's end (0: at the newest)
        function seen() {
            const it = list.itemAtIndex(0)
            return { made: !!it, gap: it ? Math.round(it.mapToItem(list, 0, it.height).y - list.height) : null,
                     drawn: list.follow.drawn, mark: mark.loading }
        }
        property var out: ({})
        property int tick: 0
        Timer {
            running: true; repeat: true; interval: 16
            onTriggered: {
                const n = ++w.tick
                if (n === 1) w.find(t)
                // Its first read on its way: the mark, not "The session has said nothing yet."
                if (n === 2) { t.where = "a"; t.loading = true }
                if (n === 25) w.out.reading = { mark: w.mark.loading, shown: w.mark.visible, empty: w.empty.visible }
                if (n === 26) { t.lines = w.shortLines; t.loading = false }
                if (n === 50) w.out.short = w.seen()
                // The long one, as Tasks gives it: its lines, then its id
                if (n === 51) { t.lines = w.longLines; t.where = "b" }
                if (n === 90) w.out.long = w.seen()
                // One with nothing said: the empty pane's words
                if (n === 91) { t.lines = []; t.where = "c" }
                if (n === 110) w.out.none = { mark: w.mark.loading, empty: w.empty.visible }
                // Back to the long one from the empty
                if (n === 111) { t.lines = w.longLines; t.where = "b" }
                if (n === 150) w.out.again = w.seen()
                if (n === 151) { console.warn("RESULT " + JSON.stringify(w.out)); Qt.quit() }
            }
        }
    }
}
'''

# The big preview is a layer over the screen, which offscreen has none of
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ClaudeOpen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            (app / "kit").mkdir()
            for f in HERE.iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f)
            (app / "kit" / "AppImagePreview.qml").write_text(PREVIEW)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml", "ClipCopy.qml", "Spin.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
            shell = SHELL.replace("@SHORT@", json.dumps(SHORT)).replace("@LONG@", json.dumps(LONG))
            (app / "shell.qml").write_text(shell)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=100)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("ClaudeThread didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_the_mark_while_the_first_read_comes(self):
        self.assertEqual(self.r["reading"], {"mark": True, "shown": True, "empty": False})

    def test_a_long_conversation_after_a_short_one_shows(self):
        steps = ("short", "long", "again")
        for step in steps:
            got = self.r[step]
            self.assertEqual((got["made"], got["gap"]), (True, 0), step + ": the newest row is made, at the view's end")
        for step in steps:
            got = self.r[step]
            self.assertEqual((got.get("drawn"), got["mark"]), (True, False), step + ": drawn, and no mark over it")

    def test_nothing_said_has_its_words(self):
        self.assertEqual(self.r["none"], {"mark": False, "empty": True})


if __name__ == "__main__":
    unittest.main()
