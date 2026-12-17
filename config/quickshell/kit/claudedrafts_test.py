#!/usr/bin/env python3
"""What is written stays with its thread (#4764): `.github/ci/check.py --test config/quickshell/kit/claudedrafts_test.py`.

Tasks' page and its project manager have one ClaudeThread each, and `where` names whose thread it shows (a task's id,
a project's). The words and pictures written for #A went with the next task opened, and ⏎ sent them to its session.
Here the thread runs in Quickshell offscreen: written for a, b opened, b's field is empty, a's words and file come back
with a, ⏎ on b sends b's own, a queued line being changed isn't kept as a draft, and allDrafts / keepDrafts (ViewKeep's
reload) carry every thread's."""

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
        property var sent: []
        ClaudeThread {
            id: t; anchors.fill: parent; c: look; hasSession: true; where: "a"
            onSend: text => w.sent = w.sent.concat([text])
        }
        function find(it) {
            for (const k of it.children) {
                if (k.files !== undefined && typeof k.discard === "function") return k
                const f = find(k)
                if (f) return f
            }
            return null
        }
        Timer {
            running: true; interval: 50
            onTriggered: {
                const out = {}
                const pastes = w.find(t)
                t.draft = "for a"
                pastes.files = [{ name: "a.png", path: "/x/a.png", image: true }]
                t.where = "b"
                out.bOpened = { text: t.draft, files: pastes.files.length }
                t.draft = "for b"
                out.all = t.allDrafts
                t.submit()
                out.sent = w.sent
                out.bAfterSend = t.draft
                t.where = "a"
                out.aBack = { text: t.draft, files: pastes.files.map(f => f.path) }
                t.where = "b"
                out.bBack = t.draft
                // A queued line changed (↑) and another thread opened: neither its words nor the change stay
                t.lines = [{ role: "user", kind: "text", text: "queued one", pending: "queued" }]
                out.editing = t.editQueued() ? t.editing : ""
                t.where = "c"
                t.where = "b"
                out.afterEdit = { text: t.draft, editing: t.editing, kept: Object.keys(t.allDrafts).sort() }
                // A reload: every thread's put back before one is open, then the open one's comes to the field
                const kept = JSON.parse(JSON.stringify(t.allDrafts))
                t.where = ""
                t.keepDrafts({ a: { text: "kept a", files: [] }, b: { text: "kept b", files: [] } })
                out.reloadEmpty = t.draft
                t.where = "b"
                out.reloadB = t.draft
                t.keepDrafts(kept)
                out.keptHere = t.draft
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
class ClaudeDrafts(unittest.TestCase):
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

    def test_another_thread_opens_with_its_own_field(self):
        self.assertEqual(self.r["bOpened"], {"text": "", "files": 0})

    def test_enter_sends_only_what_was_written_for_it(self):
        self.assertEqual(self.r["sent"], ["for b"])
        self.assertEqual(self.r["bAfterSend"], "")

    def test_coming_back_brings_the_words_and_files(self):
        self.assertEqual(self.r["aBack"], {"text": "for a", "files": ["/x/a.png"]})
        self.assertEqual(self.r["bBack"], "", "b's message was sent: nothing stays")

    def test_all_drafts_has_every_thread(self):
        self.assertEqual(self.r["all"]["a"]["text"], "for a")
        self.assertEqual(self.r["all"]["b"]["text"], "for b")

    def test_a_queued_change_is_not_a_draft(self):
        self.assertEqual(self.r["editing"], "queued one")
        self.assertEqual(self.r["afterEdit"], {"text": "", "editing": "", "kept": ["a"]})

    def test_a_reload_puts_each_back_with_its_thread(self):
        self.assertEqual(self.r["reloadEmpty"], "")
        self.assertEqual(self.r["reloadB"], "kept b")
        self.assertEqual(self.r["keptHere"], "")


if __name__ == "__main__":
    unittest.main()
