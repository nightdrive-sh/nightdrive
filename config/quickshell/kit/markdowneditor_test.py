#!/usr/bin/env python3
"""The kit's MarkdownEditor (Notes' and Story's writing, #4116): it saves what is typed through the app's command's
`write --md5 --expect`, only over the text it started from, takes in a change made elsewhere while nothing here is
unsaved, and holds one as a conflict while something is. Run in Quickshell offscreen, in a config of its own that
links the kit and the desktop's Theme, Icons and TouchScroll as an app does; the app's command is a small stand-in
(FAKE) that writes the file as story.py and notes.py do and answers with its md5."""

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

# The app's command: write [--json] --md5 M [--expect E] ID, the text on stdin; exit 3 when --expect doesn't hold
FAKE = r'''
import hashlib, sys
args = sys.argv[1:]
root = args.pop(0)
assert args.pop(0) == "write"
opts = {}
while args[0].startswith("--"):
    flag = args.pop(0)
    if flag != "--json":
        opts[flag] = args.pop(0)
path = root + "/" + args[0]
text = sys.stdin.buffer.read().decode()
md5 = lambda t: hashlib.md5(t.encode()).hexdigest()
if md5(text) != opts["--md5"]:
    sys.exit(1)
if "--expect" in opts and md5(open(path).read()) != opts["--expect"]:
    sys.exit(3)
open(path, "w").write(text)
print('{"id": "%s", "md5": "%s"}' % (args[0], md5(text)))
'''

SHELL = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 400
        AppLook { id: look }
        MarkdownEditor {
            id: ed
            anchors.fill: parent
            c: look
            command: ["python3", "%(fake)s", "%(root)s"]
            property var log: ({})
            property int step: 0
            onSaved: (id, text, answer) => {
                if (auto) { log.autoSaved = text; w.finish(); return }
                if (!twice) log.saved = text
                next.start()
            }
            property bool twice: false
            property bool auto: false
            onConflictedChanged: if (conflicted && twice) log.twiceConflict = true
        }
        Timer { id: next; interval: 50; onTriggered: w.run() }
        function finish() { console.warn("RESULT " + JSON.stringify(ed.log)); Qt.quit() }
        function run() {
            const s = ed.step++
            if (s === 0) {
                ed.load("a.md", "# A\n\nhello", -1)
                ed.log.cursor = ed.cursor
                ed.insert(" world")
                ed.log.dirty = ed.dirty
                ed.flush()                       // onSaved goes on
            } else if (s === 1) {
                ed.log.dirtyAfter = ed.dirty
                ed.outside("# A\n\nchanged elsewhere")      // nothing unsaved: taken in
                ed.log.taken = ed.text
                ed.insert("!")
                ed.outside("# A\n\nagain elsewhere")        // something unsaved: a conflict
                ed.log.conflicted = ed.conflicted
                ed.log.status = ed.status
                ed.keepTheirs("# A\n\nagain elsewhere")
                ed.log.theirs = ed.text
                ed.log.conflictedAfter = ed.conflicted
                // Saved again before the first answers (the save by itself, then Esc or another note, as Notes leaves
                // a note it shows): the waiting save is checked against what the first wrote, no conflict (#4136)
                ed.load("a.md", ed.log.saved, -1)
                ed.twice = true
                ed.insert(" twice")
                ed.flush()
                ed.flush()
                ed.insert("!")
                ed.flush()
            } else if (s === 2) {
                ed.log.twiceBusy = ed.busy
                if (ed.busy) { ed.step--; return }
                ed.log.twiceText = ed.base
                // One change from a saved text and no flush(): it saves by itself after saveDelay (#4158: the
                // handler read dirty before its binding had the change, so a lone key or a draft accepted whole
                // waited for Esc or quitting)
                ed.load("a.md", ed.base, -1)
                ed.auto = true
                ed.insert("?")
                giveUp.start()
            }
        }
        Timer { id: giveUp; interval: 3000; onTriggered: { ed.log.autoSaved = null; w.finish() } }
        Component.onCompleted: next.start()
        Timer { running: true; interval: 15000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app, files = tmp / "app", tmp / "files"
            app.mkdir()
            files.mkdir()
            (files / "a.md").write_text("# A\n\nhello")
            (tmp / "fake.py").write_text(FAKE)
            (app / "kit").symlink_to(HERE)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
            (app / "shell.qml").write_text(SHELL % {"fake": tmp / "fake.py", "root": files})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            cls.saved = (files / "a.md").read_text()
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found or found.group(1) == "{}":
            raise AssertionError("MarkdownEditor didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_load_puts_the_cursor_at_the_end(self):
        self.assertEqual(self.out["cursor"], len("# A\n\nhello"))

    def test_typing_is_saved_through_the_command(self):
        self.assertTrue(self.out["dirty"])
        self.assertEqual(self.out["saved"], "# A\n\nhello world")
        self.assertFalse(self.out["dirtyAfter"])

    def test_a_change_elsewhere_is_taken_in_when_nothing_is_unsaved(self):
        self.assertEqual(self.out["taken"], "# A\n\nchanged elsewhere")

    def test_a_change_elsewhere_over_unsaved_text_is_a_conflict(self):
        self.assertTrue(self.out["conflicted"])
        self.assertEqual(self.out["status"], "Changed elsewhere")
        self.assertEqual(self.out["theirs"], "# A\n\nagain elsewhere")
        self.assertFalse(self.out["conflictedAfter"])

    def test_a_save_asked_again_while_one_runs_is_no_conflict(self):
        self.assertNotIn("twiceConflict", self.out)
        self.assertEqual(self.out["twiceText"], "# A\n\nhello world twice!")

    def test_one_change_saves_by_itself(self):
        self.assertEqual(self.out["autoSaved"], "# A\n\nhello world twice!?")
        self.assertEqual(self.saved, "# A\n\nhello world twice!?")


if __name__ == "__main__":
    unittest.main()
