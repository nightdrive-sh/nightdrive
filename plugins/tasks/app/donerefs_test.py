#!/usr/bin/env python3
"""A #N in a conversation shows that its task is done (#6369): `.github/ci/check.py --test
plugins/tasks/app/donerefs_test.py`.

Tasks' Thread runs in Quickshell offscreen over made-up tasks and lines: Claude's reply, your own line, another
session's message and the question over the field (#6371).
- Done: the number is dim and has a check in place of its #, drawn over the text; open, Ready and unknown numbers have
  their #, and a number in code is no link. Each link is a pill.
- Marked done, the check comes to the lines already there; opened again, it goes. Only the texts that name the task are
  laid out again: a read of the tasks that changes none leaves every text be.
- The text itself has no mark, so what is copied has #N; the tip and the click are as they were.
- No line moves or wraps anew as a mark comes, nor does a pill make a line higher."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

SHELL = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 620; implicitHeight: 700
        color: look.bg !== undefined ? look.bg : "#1e1e2e"
        AppLook { id: look }
        TextEdit { id: probe; visible: false; textFormat: TextEdit.RichText }
        property var opened: []
        property var laid: []           // the texts laid out again since the last step, by their first words
        property var out: ({})
        // 1 open, 2 done, 3 Ready (Claude's word, not the user's), 53 and 5353 open: one's digits in the other
        function made(done) {
            return [1, 2, 3, 53, 5353].map(n => ({ id: "t" + n, number: n, title: "Task " + n, list: "Home",
                                                  done: done.indexOf(n) >= 0, ready: n === 3, session: "" }))
        }
        readonly property var few: [
            { role: "user", kind: "text", text: "Mine: is #1 or #2 done?" },
            { role: "assistant", kind: "text", text: "Reply: **#1**:n viimeistely, #2, #3 ja #99.\n\n- Odottaa: #5353, sitten #53.\n- Koodi: `#1` ja `#2`. [Käsin](ref:#2) ja [x](ref:%)" },
            { role: "assistant", kind: "text", text: "Other: only #3 here" },
            { role: "user", kind: "text", text: "Session: #1 landed", from: { kind: "task", task: 3, title: "Task 3" } }
        ]
        readonly property var many: Array.from({ length: 60 }, (_, i) => ({ role: i % 2 ? "assistant" : "user", kind: "text",
            text: "Line " + i + ": " + "#1, #53 ".repeat(i % 7 + 9) + "and so on" }))
        Thread {
            id: t; anchors.fill: parent; anchors.margins: 16; c: look; hasSession: true; where: "a"
            tasks: w.made([2]); lines: w.few
            ask: ({ id: "q", tool: "AskUserQuestion", input: { questions: [
                { question: "Question: land #1 after #2?", header: "Land", multiSelect: false, options: [{ label: "Yes" }, { label: "No" }] }] } })
            onOpenNumber: n => w.opened = w.opened.concat([n])
        }
        function all(it, test, out) {
            for (const k of it.children) { if (test(k)) out.push(k); w.all(k, test, out) }
            return out
        }
        // Those in sight: the question's card has its raw input too, hidden
        function texts() { return w.all(t, k => k.hasOwnProperty("refDone") && k.hasOwnProperty("linkSent") && k.length > 0 && k.visible, []) }
        function textOf(words) { return w.texts().find(x => x.getText(0, x.length).startsWith(words)) }
        function marksOf(x) { return w.all(x, k => k.hasOwnProperty("spots"), [])[0] }
        // Each text's done names, its size, and the names a pill and a check are drawn for
        function seen() {
            const o = {}
            for (const x of w.texts()) {
                const all = x.getText(0, x.length), m = w.marksOf(x)
                o[all.split(":")[0].trim()] = {
                    done: x.doneIds, text: all, height: x.implicitHeight, width: x.implicitWidth,
                    pills: !m ? [] : m.spots.map(s => s.id), checks: !m ? [] : m.spots.filter(s => s.done).map(s => s.id),
                    // Each mark's box is its name's: its # at the start, its last digit before the end
                    fits: !m || m.spots.every(s => x.positionAt(s.x + 1, s.y + s.h / 2) === s.at
                        && x.positionToRectangle(s.at + s.id.length - 1).x < s.x + s.w)
                }
            }
            return o
        }
        function watch() {
            for (const x of w.texts()) x.textChanged.connect(() => w.laid.push(x.getText(0, x.length).split(":")[0].trim()))
        }
        function list() { return w.all(t, k => k.verticalLayoutDirection === ListView.BottomToTop && k.follow !== undefined, [])[0] }
        function middle() {
            const l = w.list()
            for (const at of [0.5, 0.45, 0.55]) {           // between two rows there is none
                const i = l.indexAt(1, l.contentY + l.height * at)
                if (i >= 0) return i
            }
            return -1
        }
        function topOf(i) { const l = w.list(), r = l.itemAtIndex(i); return r ? Math.round(r.y - l.contentY) : null }
        // The heights a line has over the texts of the long conversation, each once
        function lineHeights() {
            const out = []
            for (const x of w.texts()) { const h = Math.round(x.contentHeight / x.lineCount); if (out.indexOf(h) < 0) out.push(h) }
            return out
        }
        property var lh: null
        property int at: -1
        property int step: 0
        property var steps: [
            () => { t.fromOpen = ({}); for (const c of w.all(t, k => k.hasOwnProperty("prompt") && k.hasOwnProperty("keep"), [])) t.toggleFrom(c.key) },
            () => { w.out.first = w.seen(); w.watch(); },
            () => { w.laid = []; t.tasks = w.made([2]) },
            () => { w.out.same = w.laid; w.laid = []; t.tasks = w.made([1, 2]) },
            () => { w.out.marked = w.seen(); w.out.laid = w.laid; w.laid = [];
                    const x = w.textOf("Reply"); x.selectAll(); w.out.picked = x.selectedText
                    AppSelection.copy(); probe.paste(); w.out.pasted = { text: probe.getText(0, probe.length), html: probe.text }
                    x.select(3, 9)
                    w.out.tip = x.linkTip("ref:%231"); x.linkActivated("ref:%231") },
            () => { t.tasks = w.made([]) },
            () => { w.out.kept = w.textOf("Reply").selectedText; w.textOf("Reply").deselect(); w.out.none = w.seen(); w.out.opened = w.opened },
            () => { t.lines = w.many; t.where = "b" },
            () => { const l = w.list(); l.contentY -= 1500; l.follow.scrolled() },
            () => { w.at = w.middle(); w.out.wasOn = w.list().follow.on; w.out.was = w.topOf(w.at); w.out.height = w.list().itemAtIndex(w.at).height
                    t.tasks = w.made([1, 53]) },
            () => { w.out.now = w.topOf(w.at); w.out.after = w.list().itemAtIndex(w.at).height; w.out.manyDone = w.texts()[0].doneIds
                    w.lh = w.lineHeights(); t.refDone = null },
            () => { w.out.lineHeights = { pills: w.lh, flat: w.lineHeights() } },
        ]
        Timer {
            running: true; repeat: true; interval: 400
            onTriggered: {
                if (w.step < w.steps.length) { w.steps[w.step++](); return }
                console.warn("RESULT " + JSON.stringify(w.out)); Qt.quit()
            }
        }
    }
}
'''

PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class DoneRefs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            app.mkdir()
            for f in HERE.iterdir():
                if f.name not in ("shell.qml", "kit"):
                    (app / f.name).symlink_to(f.resolve())
            (app / "kit").mkdir()
            # The big preview is a layer over the screen, which offscreen has none of
            for f in (HERE / "kit").iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f.resolve())
            (app / "kit" / "AppImagePreview.qml").write_text(PREVIEW)
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=100)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The thread didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))

    def checks(self, step, words):
        got = self.r[step][words]
        self.assertTrue(got["fits"], got)
        return got["checks"]

    def test_done_has_a_check(self):
        self.assertEqual(self.checks("first", "Mine"), ["#2"])
        self.assertEqual(self.checks("first", "Reply"), ["#2"], "not Ready #3, unknown #99, nor the one in code")
        self.assertEqual(self.checks("first", "Other"), [])
        self.assertEqual(self.checks("first", "Session"), [])
        self.assertEqual(self.checks("first", "Question"), ["#2"])
        self.assertEqual(self.r["first"]["Question"]["pills"], ["#1", "#2"])
        self.assertEqual(sorted(self.r["first"]["Reply"]["pills"]), ["#1", "#2", "#3", "#53", "#5353", "#99"])

    def test_marked_done_and_opened_again(self):
        self.assertEqual(self.checks("marked", "Mine"), ["#1", "#2"])
        self.assertEqual(self.checks("marked", "Reply"), ["#1", "#2"])
        self.assertEqual(self.checks("marked", "Session"), ["#1"])
        self.assertEqual(self.checks("marked", "Question"), ["#1", "#2"])
        for words in ("Mine", "Reply", "Other", "Session", "Question"):
            self.assertEqual((self.r["none"][words]["done"], self.checks("none", words)), ("", []), words)

    def test_only_what_changed_is_laid_out_again(self):
        self.assertEqual(self.r["same"], [])
        self.assertEqual(sorted(set(self.r["laid"])), ["Mine", "Question", "Reply", "Session"])

    def test_the_text_is_as_it_was(self):
        for words in ("Mine", "Reply", "Session", "Question"):
            for what in ("text", "width", "height"):
                self.assertEqual(self.r["marked"][words][what], self.r["none"][words][what], (words, what))
        self.assertIn("#1:n viimeistely, #2, #3 ja #99.", self.r["picked"])
        self.assertEqual(self.r["pasted"]["text"].split(), self.r["picked"].split())
        self.assertNotRegex(self.r["pasted"]["html"], r"transparent|#00000000|letter-spacing")
        self.assertEqual(len(self.r["kept"]), 6, "what is selected stays so as a mark goes")

    def test_a_link_written_by_hand_is_no_pill(self):
        self.assertIn("Käsin ja x", self.r["first"]["Reply"]["text"])

    def test_the_tip_and_the_click(self):
        self.assertEqual((self.r["tip"], self.r["opened"]), ("Task 1", [1]))

    def test_the_lines_stay(self):
        self.assertFalse(self.r["wasOn"], "scrolled up")
        self.assertIsNotNone(self.r["was"])
        self.assertIn("#53", self.r["manyDone"])
        self.assertEqual((self.r["now"], self.r["after"]), (self.r["was"], self.r["height"]))

    def test_a_pill_makes_no_line_higher(self):
        self.assertEqual(len(self.r["lineHeights"]["pills"]), 1, self.r["lineHeights"])
        self.assertEqual(self.r["lineHeights"]["pills"], self.r["lineHeights"]["flat"])

    def test_no_qml_warnings(self):
        self.assertNotRegex(self.log, r"(AppText|RefMarks|Thread|MessageText|SessionMessage|ClaudeReply|ClaudeSaid|ClaudeThread|ClaudePermit)\.qml:\d+")
        self.assertNotRegex(self.log, r"RefMark\.js:\d+")
        self.assertNotIn("Binding loop", self.log)


if __name__ == "__main__":
    unittest.main()
