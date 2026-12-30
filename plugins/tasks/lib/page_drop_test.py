#!/usr/bin/env python3
"""A file dropped on a task's page goes where it was let go (#4954): `.github/ci/check.py --test
plugins/tasks/lib/page_drop_test.py`.

The page's own drop lay over the whole page, Claude's thread too, so the thread's field never got a file: every drop
was attached to the task, and the whole page lit up. Now the thread's pane is its own target (kit/ClaudeFileDrop.qml):
a file let go there goes into the message, as a paste does, and only that pane lights up; one let go on the note's side
is attached to the task, and only that side lights up. Narrow, the page's own area has both sides (app/PageDrop.qml, #6349;
turning the page during a drag: drag_turn_test.py). The whole window (app/shell.qml) runs in Quickshell offscreen,
wide and narrow, with a QML Drag carrying file:// URLs as a file manager's does, on a task with no session yet.
PAGE_DROP_SHOTS=DIR saves the page's pictures while a file is held over each side."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from window_run import window  # noqa: E402

DRIVER = r"""
    // A file manager's drag: file:// URLs under text/uri-list. A QML Drag carries no URLs, so it gives them as its
    // dropUrls, which the page's drops read as a file manager's (FileUrl.dropped, ClaudeFileDrop.urls)
    Item {
        id: carrier; parent: keyRoot; width: 2; height: 2; z: 1000
        property var dropUrls: [Quickshell.env("DROP_URLS")]
        Drag.keys: ["text/uri-list"]
        Drag.hotSpot: Qt.point(1, 1)
    }
    Timer { running: true; interval: 100; onTriggered: tc.go() }
    TestCase {
        id: tc; when: false; name: "pagedrop"; parent: keyRoot
        property var out: ({})
        readonly property string shots: Quickshell.env("PAGE_DROP_SHOTS") || ""
        // 60 s is for a hang: it ends as soon as f holds, and a command and the read after it take seconds on a busy
        // machine (#5839)
        function until(f) { const end = Date.now() + 60000; while (!f() && Date.now() < end) wait(30); return !!f() }
        function find(item, test) {
            if (test(item)) return item
            for (const ch of item.children) { const f = find(ch, test); if (f) return f }
            return null
        }
        function shot(name) {
            if (!shots) return
            let saved = false
            keyRoot.grabToImage(r => { r.saveToFile(shots + "/" + name + ".png"); saved = true })
            until(() => saved)
        }
        function size(w) {
            keyRoot.anchors.fill = undefined
            keyRoot.width = w; keyRoot.height = 900
            wait(500)
        }
        function byName(n) { return find(taskPage, i => i.objectName === n && i.visible !== false) }
        function pastes() { return find(taskPage, i => i.files !== undefined && typeof i.discard === "function") }
        function attachments() {
            return find(taskPage, i => typeof i.attach === "function" && typeof i.detach === "function")
        }
        // Held over the middle of item (a part of the page), then let go: which side lit up while it was held
        function dropOn(item, tag) {
            const p = item.mapToItem(keyRoot, item.width / 2, item.height / 2)
            carrier.x = p.x; carrier.y = p.y
            carrier.Drag.active = true
            carrier.x += 3; carrier.y += 3; wait(200)
            const thread = byName("threadDrop"), page = byName("pageDrop")
            const lit = { thread: !!thread && thread.containsDrag, page: !!page && page.containsDrag }
            shot(tag)
            carrier.Drag.drop()
            carrier.Drag.active = false
            return lit
        }
        function go() {
            try { run() } catch (e) { out.error = String(e) + " " + e.stack }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
        function dropSide(tag, onThread) {
            const p = pastes(), a = attachments()
            const pasted = p ? p.files.length : -1, attached = a ? a.files.length : -1
            const thread = find(taskPage, i => i.pasteWhere !== undefined && typeof i.takeFiles === "function")
            const note = find(taskPage, i => i.innerList !== undefined && i.contentY !== undefined)
            const lit = dropOn(onThread ? thread : note, tag)
            // A file in the message is kept as the task's attachment too (paste.py), read a moment after: waited for, or
            // on a busy machine it came during the next drop and was counted there (#5839)
            const went = (!onThread || until(() => pastes() && pastes().files.length > pasted))
                         && until(() => attachments() && attachments().files.length > attached && !attachments().busy)
            out[tag] = { lit: lit, went: went,
                         pasted: pastes() ? pastes().files.length - pasted : -1,
                         attached: attachments() ? attachments().files.length - attached : -1 }
            wait(300)
        }
        function run() {
            until(() => win.whole && win.tasks.length > 0)
            size(1400)
            win.openNumber(1)
            until(() => taskPage.made().task.number === 1 && attachments() && !attachments().busy)
            wait(500)
            dropSide("wideThread", true)
            dropSide("wideNote", false)
            size(720)
            taskPage.made().pane = 1; wait(300)
            dropSide("narrowThread", true)
            taskPage.made().pane = 0; wait(300)
            dropSide("narrowNote", false)
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class PageDrop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app = window(tmp, DRIVER, (HERE / "cli.py").read_text(), "import QtTest\n")
            shot = tmp / "dropped shot.png"
            shot.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 64)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NIGHTDRIVE_TASKS_DIR=str(tmp / "tasks"),
                       XDG_STATE_HOME=str(tmp / "state"), DROP_URLS=shot.as_uri())
            r = subprocess.run([sys.executable, str(HERE / "cli.py"), "add", "--json", "--list", "Main",
                                "A task with no session"], env=env, capture_output=True, text=True, check=True)
            assert json.loads(r.stdout)["id"]
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=150)
        cls.log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", cls.log)
        if not found:
            raise AssertionError("The window didn't run:\n" + cls.log[-4000:])
        cls.r = json.loads(found.group(1))
        assert "error" not in cls.r, (cls.r, cls.log[-2000:])

    def into_message(self, tag, by="thread"):
        got = self.r.get(tag) or {}
        self.assertEqual(got.get("lit"), {"thread": by == "thread", "page": by == "page"}, (tag, self.r))
        self.assertTrue(got.get("went"), (tag, got))
        self.assertEqual((got["pasted"], got["attached"]), (1, 1), (tag, got))     # one attachment: the message's

    def attached(self, tag):
        got = self.r.get(tag) or {}
        self.assertEqual(got.get("lit"), {"thread": False, "page": True}, (tag, self.r))
        self.assertTrue(got.get("went"), (tag, got))
        self.assertEqual((got["pasted"], got["attached"]), (0, 1), (tag, got))

    def test_wide_drop_on_the_thread_goes_into_the_message(self):
        self.into_message("wideThread")

    def test_wide_drop_on_the_note_is_attached(self):
        self.attached("wideNote")

    def test_narrow_drop_on_claude_goes_into_the_message(self):
        self.into_message("narrowThread", by="page")

    def test_narrow_drop_on_the_note_is_attached(self):
        self.attached("narrowNote")


if __name__ == "__main__":
    unittest.main()
