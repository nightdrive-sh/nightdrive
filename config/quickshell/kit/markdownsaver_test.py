#!/usr/bin/env python3
"""The kit's MarkdownSaver and what MarkdownEditor does with its answers (#4772): nothing written is lost between two
saves, to another file's save, to a conflict on a file no longer open, or behind a command that doesn't start or answer.
Each case is a Quickshell run of its own, offscreen, as several end by quitting the way Notes and Story do: once busy
is false. The app's command is a slow stand-in (FAKE) with notes.py's write, create and discard."""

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

# COMMAND ROOT write|create|discard --json [--md5 M] [--expect E] [--with-base] ID|TITLE; a file called hang.md never
# answers. --with-base (Tasks' note, #5003) merges as simply as a test needs: lines added at the file's end since base
# go after the text, anything else is a conflict
FAKE = r'''
import hashlib, json, os, sys, time
root, command, *rest = sys.argv[1:]
opts = {}
while rest[0].startswith("--"):
    flag = rest.pop(0)
    opts[flag] = True if flag in ("--json", "--with-base") else rest.pop(0)
name = rest[0]
md5 = lambda t: hashlib.md5(t.encode()).hexdigest()
text, base = sys.stdin.read(), None
if "--with-base" in opts:
    d = json.loads(text)
    text, base = d["text"], d["base"]
time.sleep(60 if name == "hang.md" else 0.3)
if "--md5" in opts and md5(text) != opts["--md5"]:
    sys.exit("cut short")
if command == "create":
    name += ".md"
    if os.path.exists(root + "/" + name):
        name = name[:-3] + " 2.md"
path = root + "/" + name
if command != "create" and not os.path.exists(path):
    sys.exit("No such file")
now = open(path).read() if os.path.exists(path) else ""
if base is not None and now not in (base, text):
    if not (now.startswith(base) and text.startswith(base)):
        sys.exit(3)
    text += now[len(base):]
elif "--expect" in opts and md5(now) != opts["--expect"]:
    sys.exit(3)
if command == "discard":
    os.unlink(path)
else:
    open(path, "w").write(text)
print(json.dumps({"id": name, "md5": md5(text), "text": text}))
'''

SHELL = r'''
import QtQuick
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 600; implicitHeight: 400
        property var log: []
        property bool quitting: false
        readonly property bool busy: %(what)s.busy
        onBusyChanged: next()
        function next() { if (quitting && !busy) { console.warn("RESULT " + JSON.stringify(log)); Qt.quit() } }
        function quit() { quitting = true; next() }
        AppLook { id: look }
        MarkdownSaver {
            id: saver
            command: %(command)s
            onSaved: (id, text, note) => w.log.push("saved " + id + " " + text)
            onConflict: (id, text) => w.log.push("conflict " + id + " " + text)
            onFailed: (id, message, text) => w.log.push("failed " + id + " " + text)
            onSetAside: (id, note) => w.log.push("aside " + note.id)
            onDiscarded: (id, gone) => w.log.push("discarded " + id + " " + gone)
        }
        MarkdownEditor {
            id: ed
            anchors.fill: parent
            c: look
            command: %(command)s
            onMessage: (text, danger) => w.log.push(text)
        }
        Timer { id: later; property var act; onTriggered: act() }
        function after(ms, act) { later.interval = ms; later.act = act; later.start() }
        Timer { running: true; interval: 12000; onTriggered: { w.log.push("STUCK"); console.warn("RESULT " + JSON.stringify(w.log)); Qt.quit() } }
        Timer { running: true; interval: 50; onTriggered: { %(body)s } }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Case(unittest.TestCase):
    def play(self, what, body, files, command=None):
        """body run in the window; what it logged, and the files after it: a.md … by their names"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app, root = tmp / "app", tmp / "files"
            app.mkdir()
            root.mkdir()
            for name, text in files.items():
                (root / name).write_text(text)
            (tmp / "fake.py").write_text(FAKE)
            (app / "kit").symlink_to(HERE)
            for name in ("Theme.qml", "Icons.qml", "TouchScroll.qml"):
                (app / name).symlink_to(QUICKSHELL / name)
            command = json.dumps(command or ["python3", str(tmp / "fake.py"), str(root)])
            (app / "shell.qml").write_text(SHELL % {"what": what, "command": command, "body": body})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            after = {p.name: p.read_text() for p in root.iterdir()}
        found = re.search(r"RESULT (\[.*\])", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        log = json.loads(found.group(1))
        self.assertNotIn("STUCK", log)
        return log, after


class Saver(Case):
    def test_quitting_between_two_saves_writes_the_last(self):
        log, files = self.play("saver", 'saver.save("a.md", "A1", "A"); saver.save("a.md", "A2", "A"); w.quit()',
                               {"a.md": "A"})
        self.assertEqual(files, {"a.md": "A2"})
        self.assertEqual(log, ["saved a.md A1", "saved a.md A2"])

    def test_each_files_save_and_discard_keep_their_places(self):
        log, files = self.play("saver", '''saver.save("a.md", "A1", "A"); saver.save("a.md", "A2", "A")
            saver.save("b.md", "B1", "B"); saver.discard("c.md", "C"); saver.save("a.md", "A3", "A"); w.quit()''',
                               {"a.md": "A", "b.md": "B", "c.md": "C"})
        self.assertEqual(files, {"a.md": "A3", "b.md": "B1"})
        self.assertNotIn("saved a.md A2", log)            # only a file's latest text waits

    def test_keep_mine_waiting_still_writes_over_with_the_text_after_it(self):
        _, files = self.play("saver", '''saver.save("b.md", "B1", "B"); saver.save("a.md", "A1", null)
            saver.save("a.md", "A2", "A"); w.quit()''', {"a.md": "theirs", "b.md": "B"})
        self.assertEqual(files, {"a.md": "A2", "b.md": "B1"})

    def test_each_text_is_set_aside_once(self):
        _, files = self.play("saver", '''saver.save("b.md", "B1", "B"); saver.keepAside("a.md", "A", "one")
            saver.keepAside("a.md", "A", "two"); saver.keepAside("a.md", "A", "two"); w.quit()''', {"b.md": "B"})
        self.assertEqual(files, {"b.md": "B1", "A (not saved).md": "one", "A (not saved) 2.md": "two"})

    def test_a_job_keeps_the_command_it_was_asked_with(self):
        _, files = self.play("saver", '''const c = saver.command
            saver.save("a.md", "A1", "A"); saver.save("a.md", "A2", "A"); saver.command = ["/nonexistent/other"]
            saver.save("a.md", "other story", "A"); w.quit()''', {"a.md": "A"})
        self.assertEqual(files, {"a.md": "A2"})

    def test_unsaved_is_each_files_saves_under_way_and_what_is_written_since(self):
        # Kept over a reload and put back in their order (#5080). "A" is gone back to: still the last of its file
        log, files = self.play("ed", '''const said = () => w.log.push(ed.unsaved.map(j => j.id + " " + j.text).join(", "))
            said(); ed.load("a.md", "A", 1); said(); ed.insert("1"); said(); ed.flush(); said()
            ed.insert("2"); ed.flush(); said(); ed.edit([[2, -1]], 2); said()
            const kept = JSON.parse(JSON.stringify(ed.unsaved))
            kept.forEach(j => j.id = "c.md")        // ed goes on saving its own
            saver.save("b.md", "B1", "B"); saver.putBack(kept)
            w.after(3000, () => { w.log.push("then " + ed.unsaved.length + saver.pending.length); w.quit() })''',
            {"a.md": "A", "b.md": "B", "c.md": "A"})
        self.assertEqual([l for l in log if not l.startswith("saved")],
                         ["", "", "a.md A1", "a.md A1", "a.md A1, a.md A12", "a.md A1, a.md A12, a.md A1", "then 00"])
        self.assertEqual(files, {"a.md": "A1", "b.md": "B1", "c.md": "A1"})

    def test_a_command_that_cant_start_fails(self):
        log, _ = self.play("saver", 'saver.save("a.md", "A1", "A"); saver.save("b.md", "B1", "B"); w.quit()', {},
                           ["/nonexistent/cmd"])
        self.assertEqual(log, ["failed a.md A1", "failed b.md B1"])

    def test_a_command_that_hangs_fails_and_the_next_goes_on(self):
        log, files = self.play("saver", '''saver.timeLimit = 1500
            saver.save("hang.md", "H1", "H"); saver.save("a.md", "A1", "A"); w.quit()''', {"a.md": "A", "hang.md": "H"})
        self.assertEqual(log, ["failed hang.md H1", "saved a.md A1"])
        self.assertEqual(files, {"a.md": "A1", "hang.md": "H"})


class Editor(Case):
    """a.md was changed elsewhere ("theirs") since the editor read "A" """
    KEPT = {"a.md": "theirs", "b.md": "B", "a (not saved).md": "A mine"}
    FILES = {"a.md": "theirs", "b.md": "B"}

    def test_a_conflict_on_a_file_no_longer_open_is_set_aside(self):
        log, files = self.play("ed", '''ed.load("a.md", "A", -1); ed.insert(" mine"); ed.flush()
            ed.clear(); ed.load("b.md", "B", -1); w.quit()''', self.FILES)
        self.assertEqual(files, self.KEPT)
        self.assertEqual(log, ["Not saved in a.md: what you wrote is in a (not saved).md"])

    def test_clearing_a_conflict_sets_it_aside(self):
        _, files = self.play("ed", '''ed.load("a.md", "A", -1); ed.insert(" mine"); ed.outside("theirs")
            ed.flush(); ed.clear(); ed.load("b.md", "B", -1); w.quit()''', self.FILES)
        self.assertEqual(files, self.KEPT)

    def test_a_dropped_one_isnt(self):
        _, files = self.play("ed", '''ed.load("a.md", "A", -1); ed.insert(" mine"); ed.outside("theirs")
            ed.clear(true); w.quit()''', self.FILES)
        self.assertEqual(files, self.FILES)

    def test_a_conflict_met_while_closing_is_set_aside_once(self):
        _, files = self.play("ed", '''ed.load("a.md", "A", -1); ed.insert(" mine"); ed.flush(); ed.flush(true)
            w.quit()''', self.FILES)
        self.assertEqual(files, self.KEPT)

    def test_a_file_gone_meanwhile_is_set_aside(self):
        _, files = self.play("ed", '''ed.load("a.md", "A", -1); ed.insert(" mine"); ed.flush(); ed.clear(); w.quit()''',
                             {"b.md": "B"})
        self.assertEqual(files, {"b.md": "B", "a (not saved).md": "A mine"})

    def test_back_in_a_file_still_saving_goes_on_from_what_was_written(self):
        _, files = self.play("ed", '''ed.load("a.md", "A", -1); ed.insert(" mine"); ed.flush(); ed.clear()
            ed.load("b.md", "B", -1); ed.clear(); ed.load("a.md", "A", -1); ed.insert(" more"); ed.flush(); w.quit()''',
                             {"a.md": "A", "b.md": "B"})
        self.assertEqual(files, {"a.md": "A mine more", "b.md": "B"})

    def test_back_in_a_file_whose_save_is_a_conflict_holds_it(self):
        log, files = self.play("ed", '''ed.load("a.md", "A", -1); ed.insert(" mine"); ed.flush(); ed.clear()
            ed.load("a.md", "theirs", -1)
            w.after(1500, () => { w.log.push(ed.status, ed.text); w.quit() })''', self.FILES)
        self.assertEqual(log, ["Changed elsewhere", "A mine"])
        self.assertEqual(files, self.FILES)


class Merging(Case):
    """merges (Tasks' note, #5003): a line added at the file's end elsewhere ("log") while the editor has "A" unsaved"""
    def test_a_change_elsewhere_is_saved_with_what_is_written(self):
        log, files = self.play("ed", '''ed.merges = true; ed.load("a.md", "A", -1); ed.insert(" mine")
            ed.outside("A\\nlog"); w.after(1500, () => { w.log.push(ed.text, ed.status); w.quit() })''', {"a.md": "A\nlog"})
        self.assertEqual(files, {"a.md": "A mine\nlog"})
        self.assertEqual(log, ["A mine\nlog", "Saved"])

    def test_typing_during_the_save_goes_on_and_takes_the_merge_next(self):
        log, files = self.play("ed", '''ed.merges = true; ed.load("a.md", "A", -1); ed.insert(" mine"); ed.flush()
            w.after(100, () => { ed.insert(" more"); w.after(2500, () => { w.log.push(ed.text, ed.status); w.quit() }) })''',
                               {"a.md": "A\nlog"})
        self.assertEqual(files, {"a.md": "A mine more\nlog"})
        self.assertEqual(log, ["A mine more\nlog", "Saved"])

    def test_lines_both_changed_are_a_conflict(self):
        log, files = self.play("ed", '''ed.merges = true; ed.load("a.md", "A", -1); ed.insert(" mine")
            ed.outside("theirs"); w.after(1500, () => { w.log.push(ed.status, ed.text); w.quit() })''', {"a.md": "theirs"})
        self.assertEqual(files, {"a.md": "theirs"})
        self.assertEqual(log, ["Changed elsewhere", "A mine"])


if __name__ == "__main__":
    unittest.main()
