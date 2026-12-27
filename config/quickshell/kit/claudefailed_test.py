#!/usr/bin/env python3
"""What failed stays in sight (#4773): `.github/ci/check.py --test config/quickshell/kit/claudefailed_test.py`.

The kit's ClaudeOutbox and ClaudeThread (with its ClaudePermit card) run in Quickshell offscreen, wired as Tasks and
ClaudeChat wire them:
- Two quick sends of the same words: once the first is read back, the second, whose say hasn't answered, isn't
  dropped with it, and when it then fails it shows Not sent with Retry. Both read back, both go.
- Allow on the question card turns it into a spinner; a failed answer (outbox.answerLost) lets it work again, and only
  on the thread it was for.
- A failed edit of a queued message gives its new words back: to the field, being changed again, or to the draft of
  the thread it was for when another is open; while another queued line is being changed they wait for it to end,
  and a picture in the field doesn't make them a change.
- A long queued message, which the thread shows cut, is changed and sent again whole (#6111).
- A say failing after its line was read back, with no other of the same words waiting, isn't shown as Not sent."""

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

SHELL = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 620; implicitHeight: 600
        AppLook { id: look }
        ClaudeOutbox { id: box }
        property var edits: []
        ClaudeThread {
            id: t; anchors.fill: parent; c: look; hasSession: true; where: "a"; outbox: box
            onEdit: (old, text) => w.edits = w.edits.concat([[old, text]])
        }
        ClaudeThread { id: longer; width: 600; height: 500; c: look; hasSession: true; where: "c"; outbox: box }
        function find(it, test) {
            for (const k of it.children) {
                if (test(k)) return k
                const f = find(k, test)
                if (f) return f
            }
            return null
        }
        function shown(key, lines) {
            return box.merged(key, lines).filter(l => l.local).map(l => [l.text, l.pending, l.error])
        }
        function yes(n) {
            const l = []
            for (let i = 0; i < n; i++) l.push({ role: "user", kind: "text", text: "yes" })
            return l
        }
        Timer {
            running: true; interval: 50
            onTriggered: {
                const out = {}
                // Two quick sends of "yes": both before either is read back
                const first = box.add("a", "yes", []), second = box.add("a", "yes", [])
                box.set("a", first, "sent")
                box.seen("a", w.yes(1))
                out.oneBack = w.shown("a", w.yes(1))
                box.set("a", second, "failed", "ssh: connection closed")
                box.seen("a", w.yes(1))
                out.secondFailed = w.shown("a", w.yes(1))
                // Both read back: neither shows nor stays
                const third = box.add("a", "ok", []), fourth = box.add("a", "ok", [])
                box.set("a", third, "sent"); box.set("a", fourth, "sent")
                const two = [{ role: "user", kind: "text", text: "ok" }, { role: "user", kind: "text", text: "ok" }]
                box.seen("a", two)
                out.bothBack = w.shown("a", two).filter(l => l[0] === "ok").length

                // The question card: Allow, failed, Allow again
                const card = w.find(t, k => typeof k.reply === "function" && k.sending !== undefined)
                t.ask = { tool: "Bash", input: { command: "ls" } }
                card.reply(true, [])
                out.sendingAfterAllow = card.sending
                box.answerLost("b")
                out.sendingAfterAnothersFailure = card.sending
                box.answerLost("a")
                out.sendingAfterFailure = card.sending
                t.ask = null

                // A queued message changed: the field empties as it goes, and a failure brings the words back
                t.lines = [{ role: "user", kind: "text", text: "old words", pending: "queued" }]
                t.editQueued()
                t.draft = "new words"
                t.submit()
                out.edits = w.edits
                out.fieldWhileSending = t.draft
                box.editLost("a", "old words", "new words")
                out.afterFailure = { text: t.draft, editing: t.editing }
                // Failed for another thread than the one open: it waits as that thread's draft
                box.editLost("b", "old b", "b's new words")
                out.otherDraft = (t.allDrafts.b || {}).text || ""
                // Taking a line away (no words) failed: nothing to give back
                t.draft = ""; t.stopEditing()
                box.editLost("a", "old words", "")
                out.afterRemoval = t.draft
                // Its say failed after the thread had read its line back, and no other like it waits: it went
                const late = box.add("a", "hello", [])
                box.seen("a", [{ role: "user", kind: "text", text: "hello" }])
                box.set("a", late, "failed", "ssh: connection closed")
                out.lateFailure = w.shown("a", [{ role: "user", kind: "text", text: "hello" }]).filter(l => l[0] === "hello")
                // A picture waiting in the field: the words come after it as a new message, not as the change
                const pastes = w.find(t, k => k.files !== undefined && typeof k.discard === "function")
                pastes.files = [{ name: "a.png", path: "/x/a.png", image: true }]
                box.editLost("a", "old words", "pictured words")
                out.withPicture = { text: t.draft, editing: t.editing }
                pastes.files = []
                t.draft = ""
                // Another queued line being changed when it fails: the words wait for that change to end
                t.lines = [{ role: "user", kind: "text", text: "x", pending: "queued" },
                           { role: "user", kind: "text", text: "y", pending: "queued" }]
                t.editQueued(); t.editQueued()
                out.editingX = t.editing
                box.editLost("a", "y", "new y")
                out.whileEditing = { text: t.draft, editing: t.editing }
                t.submit()
                // A long queued message the thread shows cut: all of it in the field, changed and found by all of it
                const cutLine = { role: "user", kind: "text", text: "lon", whole: "long one", pending: "queued" }
                box.edit("c", "long one", "long one!", [cutLine])
                box.seen("c", [cutLine])
                out.longChanged = box.merged("c", [cutLine]).map(l => l.whole || l.text)
                out.longRetry = box.again("c", Object.assign({}, cutLine, { pending: "failed" })).text
                longer.lines = [cutLine]
                longer.editQueued()
                out.longField = { text: longer.draft, editing: longer.editing, gone: longer.editGone }
                later.out = out
                later.start()
            }
        }
        Timer {
            id: later
            interval: 50
            property var out: ({})
            onTriggered: {
                out.longLabel = !!w.find(longer, k => /^Queued · editing/.test(k.text || ""))
                out.afterEditEnds = { text: t.draft, editing: t.editing }
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
    }
}
'''

# The big preview is a layer over the screen, which offscreen has none of
PREVIEW = "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n"


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class ClaudeFailed(unittest.TestCase):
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
            (app / "shell.qml").write_text(SHELL)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=100)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("ClaudeThread didn't run:\n" + log[-4000:])
        cls.r = json.loads(found.group(1))

    def test_the_second_of_the_same_words_waits_for_its_own_answer(self):
        self.assertEqual(self.r["oneBack"], [["yes", "sent", ""]], "the first read back, the second still on its way")

    def test_the_second_failed_shows_not_sent(self):
        self.assertEqual(self.r["secondFailed"], [["yes", "failed", "ssh: connection closed"]])

    def test_both_read_back_both_go(self):
        self.assertEqual(self.r["bothBack"], 0)

    def test_a_failed_answer_lets_the_card_work_again(self):
        self.assertTrue(self.r["sendingAfterAllow"])
        self.assertTrue(self.r["sendingAfterAnothersFailure"], "another thread's failure isn't this card's")
        self.assertFalse(self.r["sendingAfterFailure"])

    def test_a_failed_edit_gives_the_words_back(self):
        self.assertEqual(self.r["edits"], [["old words", "new words"]])
        self.assertEqual(self.r["fieldWhileSending"], "")
        self.assertEqual(self.r["afterFailure"], {"text": "new words", "editing": "old words"})

    def test_a_failed_edit_for_another_thread_waits_in_its_draft(self):
        self.assertEqual(self.r["otherDraft"], "b's new words")

    def test_a_failure_after_its_line_came_is_not_shown(self):
        self.assertEqual(self.r["lateFailure"], [])

    def test_a_picture_in_the_field_does_not_join_the_change(self):
        self.assertEqual(self.r["withPicture"], {"text": "pictured words", "editing": ""})

    def test_words_wait_while_another_line_is_changed(self):
        self.assertEqual(self.r["editingX"], "x")
        self.assertEqual(self.r["whileEditing"], {"text": "x", "editing": "x"})
        self.assertEqual(self.r["afterEditEnds"], {"text": "new y", "editing": ""})

    def test_a_long_one_shown_cut_keeps_its_end(self):
        self.assertEqual(self.r["longField"], {"text": "long one", "editing": "long one", "gone": False})
        self.assertTrue(self.r["longLabel"], "its bubble says it is being changed")
        self.assertEqual(self.r["longChanged"], ["long one!"])
        self.assertEqual(self.r["longRetry"], "long one")

    def test_a_failed_removal_gives_nothing_back(self):
        self.assertEqual(self.r["afterRemoval"], "")


if __name__ == "__main__":
    unittest.main()
