#!/usr/bin/env python3
"""Notes' open note (#4136): a note opens straight in the editor, with no reading view apart from it, and the keyboard
stays with the list's keys until Enter puts it in the text; Esc takes it out again, saved, the note still in the editor.
Another note picked takes its place, and a new note left empty goes. Run in Quickshell offscreen: NoteView and Store
in a config of their own beside the plugin's real `notes` command, on notes in a throwaway folder (NOTES_DIR), with a
throwaway XDG_RUNTIME_DIR, so nothing reaches the desktop's Notes or its signal bus."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent          # plugins/notes/app

SHELL = r'''
import QtQuick
import Quickshell
import qs
import qs.kit
ShellRoot {
    FloatingWindow {
        id: w
        implicitWidth: 900; implicitHeight: 600
        AppLook { id: look }
        Store { id: store }
        NoteView { id: view; anchors.fill: parent; c: look; store: store; focus: true }
        readonly property var ed: view.noteEditor
        property var out: ({})
        property var steps: []
        // Each step waits for its condition (polled), then acts
        function then(cond, act) { steps.push([cond, act]) }
        Timer {
            interval: 50; running: true; repeat: true
            onTriggered: {
                if (!w.steps.length) { console.warn("RESULT " + JSON.stringify(w.out)); Qt.quit(); return }
                const s = w.steps[0]
                if (!s[0]()) return
                w.steps.shift()
                s[1]()
            }
        }
        Timer { running: true; interval: 20000; onTriggered: { console.warn("RESULT " + JSON.stringify(w.out)); Qt.quit() } }
        Component.onCompleted: {
            view.forceActiveFocus()
            then(() => store.loaded && ed.open, () => {
                out.opened = { id: ed.noteId, picked: store.picked, editing: view.editing, keys: view.activeFocus }
                view.edit()
            })
            then(() => true, () => {
                out.edit = { editing: view.editing, atEnd: ed.markdown.cursor === ed.markdown.text.replace(/\s+$/, "").length }
                ed.markdown.insert(" more")
                view.release()
            })
            then(() => !view.busy, () => {
                out.released = { editing: view.editing, open: ed.open, id: ed.noteId, keys: view.activeFocus }
                view.marks = ["more"]
                out.marked = (ed.markdown.doc.area.text.match(/background-color/g) || []).length
                view.marks = []
                if (view.leave()) store.picked = store.shown[store.index + 1].id
            })
            then(() => ed.open && ed.noteId !== out.opened.id, () => {
                out.stepped = { id: ed.noteId, picked: store.picked, editing: view.editing }
                if (view.leave()) store.create("", note => view.editNew(note), m => out.failed = m)
            })
            then(() => ed.open && ed.noteId === "Untitled.md", () => {
                out.created = { editing: view.editing, text: ed.markdown.text }
                view.leave()
            })
            then(() => !view.busy && ed.open && ed.noteId !== "Untitled.md", () => {
                out.left = { id: ed.noteId, editing: view.editing }
            })
        }
    }
}
'''


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class NoteView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            plugin, notes, run_dir = tmp / "notes", tmp / "Notes", tmp / "run"
            app = plugin / "app"
            app.mkdir(parents=True)
            notes.mkdir()
            run_dir.mkdir(mode=0o700)
            # The plugin's files, its lib and command, beside a shell.qml of the test's own
            for f in HERE.iterdir():
                if f.suffix == ".qml" and f.name != "shell.qml" or f.name in ("kit", "Icons.qml", "Theme.qml", "TouchScroll.qml"):
                    (app / f.name).symlink_to(f.resolve())
            for d in ("bin", "lib"):
                (plugin / d).symlink_to(HERE.parent / d)
            (app / "shell.qml").write_text(SHELL)
            (notes / "Newest.md").write_text("# Newest\n\nThe first line.\n")
            (notes / "Older.md").write_text("# Older\n\nAnother note.\n")
            os.utime(notes / "Older.md", (1_700_000_000, 1_700_000_000))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NOTES_DIR=str(notes),
                       XDG_RUNTIME_DIR=str(run_dir))
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            cls.files = sorted(p.name for p in notes.iterdir() if not p.name.startswith("."))
            cls.newest = (notes / "Newest.md").read_text()
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("NoteView didn't run:\n" + log)
        cls.out = json.loads(found.group(1))
        cls.log = log

    def test_a_note_opens_in_the_editor_the_keys_still_the_lists(self):
        self.assertEqual(self.out.get("opened"), {"id": "Newest.md", "picked": "Newest.md", "editing": False, "keys": True})

    def test_enter_puts_the_keyboard_in_the_text_at_its_end(self):
        self.assertEqual(self.out.get("edit"), {"editing": True, "atEnd": True})

    def test_esc_gives_the_keys_back_saved_the_note_still_open(self):
        self.assertEqual(self.out.get("released"), {"editing": False, "open": True, "id": "Newest.md", "keys": True})
        self.assertEqual(self.newest, "# Newest\n\nThe first line. more\n")

    def test_a_search_marks_its_words_in_the_text(self):
        self.assertEqual(self.out.get("marked"), 1)

    def test_another_note_takes_its_place(self):
        self.assertEqual(self.out.get("stepped"), {"id": "Older.md", "picked": "Older.md", "editing": False})

    def test_a_new_note_is_written_in_and_goes_when_left_empty(self):
        self.assertEqual(self.out.get("created"), {"editing": True, "text": "# \n"})
        self.assertEqual(self.out.get("left"), {"id": "Older.md", "editing": False})
        self.assertEqual(self.files, ["Newest.md", "Older.md"])


if __name__ == "__main__":
    unittest.main()
