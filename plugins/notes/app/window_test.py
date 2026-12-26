#!/usr/bin/env python3
"""Notes' whole window (shell.qml) while the open note's file changes under it (#4782): renamed, moved or trashed
elsewhere with text not yet saved, what was typed is in a note afterwards; and an Undo pressed while another change
runs still happens. Run in Quickshell offscreen: the app's files, its shell.qml with a case's steps put in, beside the
plugin's real `notes` command, on notes in a throwaway folder, with a throwaway home and XDG_RUNTIME_DIR, so nothing
reaches the desktop's Notes or its signal bus."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent          # plugins/notes/app
END = "    // Where the window is over a restart or a crash"

# In the window: each step waits for its condition (polled), then acts
STEPS = r'''
        Item {
            id: t
            property var out: ({})
            property var steps: []
            readonly property var ed: view.noteEditor.markdown
            TestEvent { id: events }
            function then(cond, act) { steps.push([cond, act]) }
            function sh(...args) { Quickshell.execDetached(args) }
            function notes(...args) { sh(store.command, ...args) }
            readonly property bool still: !view.busy && !actions.running && !win.queue.length
            function end() { console.warn("RESULT " + JSON.stringify(out)); Qt.quit() }
            Timer {
                interval: 20; running: true; repeat: true
                // A key pressed by a step (QtTest's) lets the window's events run, this timer's too when it is late: the
                // next step, or the end, came in the middle of this one (#6068)
                property bool busy: false
                onTriggered: {
                    if (busy) return
                    if (!t.steps.length) return t.end()
                    busy = true
                    try { if (t.steps[0][0]()) t.steps.shift()[1]() } finally { busy = false }
                }
            }
            Timer { running: true; interval: 20000; onTriggered: { t.out.stuck = t.steps.length; t.end() } }
            Component.onCompleted: {
                then(() => store.loaded && ed.open && store.note && store.note.body, () => {})
                %s
            }
        }
    }
'''


@unittest.skipUnless(shutil.which("qs") and shutil.which("jq"), "needs Quickshell (qs) and jq")
class Window(unittest.TestCase):
    FILES = {"Work/Plan.md": "# Plan\n\nFirst.\n", "Other.md": "# Other\n\nAnother note.\n"}

    def play(self, steps, files=None):
        """steps run in the window, the first file open; what they put in out, and the notes after it by their ids"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            app, notes = tmp / "plugins/notes/app", tmp / "Notes"
            app.mkdir(parents=True)
            for f in HERE.iterdir():
                if f.suffix == ".qml" and f.name != "shell.qml":
                    (app / f.name).symlink_to(f.resolve())
            # The big preview in Claude's replies is a layer over the screen, which offscreen has none of
            (app / "kit").mkdir()
            for f in (HERE / "kit").iterdir():
                if f.name != "AppImagePreview.qml":
                    (app / "kit" / f.name).symlink_to(f.resolve())
            (app / "kit/AppImagePreview.qml").write_text(
                "import QtQuick\nItem { property var c; signal dismissed(); function open(list, i) {} }\n")
            for d in ("bin", "lib"):
                (app.parent / d).symlink_to(HERE.parent / d)
            (tmp / "bin").symlink_to(HERE.parents[2] / "bin")       # Access is written with the desktop's own command
            shell = (HERE / "shell.qml").read_text()
            head, rest = shell.split(END)
            (app / "shell.qml").write_text("import QtTest\n" + head.rstrip().removesuffix("}") + STEPS % steps + END + rest)
            for i, (name, text) in enumerate((files or self.FILES).items()):
                p = notes / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
                os.utime(p, (1_700_000_000 - i, 1_700_000_000 - i))
            (tmp / "run").mkdir(mode=0o700)
            (tmp / "home").mkdir()
            env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
            env.update(QT_QPA_PLATFORM="offscreen", NO_COLOR="1", NOTES_DIR=str(notes), HOME=str(tmp / "home"),
                       XDG_RUNTIME_DIR=str(tmp / "run"))
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            chosen = tmp / "home/.config/nightdrive/claude-access.json"
            self.access = json.loads(chosen.read_text()) if chosen.exists() else {}
            after = {p.relative_to(notes).as_posix(): p.read_text() for p in notes.rglob("*.md")}
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        out = json.loads(found.group(1))
        self.assertNotIn("stuck", out, run.stdout + run.stderr)
        return out, after

    # Typed and at once renamed elsewhere, before the autosave (800 ms)
    def test_a_note_renamed_elsewhere_is_written_on_in(self):
        out, files = self.play('''
            then(() => true, () => { view.edit(); ed.insert(" typed"); notes("rename", "Work/Plan.md", "Project") })
            then(() => ed.fileId === "Work/Project.md", () => {
                out.text = ed.text; out.editing = ed.typing; ed.insert(" on") })
            then(() => !ed.dirty && still, () => { out.picked = store.picked })''')
        self.assertEqual(out, {"text": "# Project\n\nFirst. typed\n", "editing": True, "picked": "Work/Project.md"})
        self.assertEqual(files, {"Work/Project.md": "# Project\n\nFirst. typed on\n", "Other.md": self.FILES["Other.md"]})

    def test_a_note_moved_elsewhere_is_written_on_in(self):
        _, files = self.play('''
            then(() => true, () => { view.edit(); ed.insert(" typed"); notes("move", "Work/Plan.md", "Home") })
            then(() => ed.fileId === "Home/Plan.md" && !ed.dirty && still, () => {})''')
        self.assertEqual(files, {"Home/Plan.md": "# Plan\n\nFirst. typed\n", "Other.md": self.FILES["Other.md"]})

    def test_a_note_gone_leaves_what_was_typed_in_its_folder(self):
        # A copy of the gone note isn't the note: it stays as it is
        files = dict(self.FILES, **{"Copy.md": "# Copy\n\nFirst.\n"})
        _, after = self.play('''
            then(() => true, () => { view.edit(); ed.insert(" typed"); sh("rm", store.root + "/Work/Plan.md") })
            then(() => ed.open && ed.fileId !== "Work/Plan.md" && still, () => {})''', files)
        self.assertEqual(after, {"Work/Plan (not saved).md": "# Plan (not saved)\n\nFirst. typed\n",
                                 "Other.md": files["Other.md"], "Copy.md": files["Copy.md"]})

    def test_undo_of_a_rename_while_a_refile_runs(self):
        out, files = self.play('''
            then(() => true, () => actions.rename("Work/Plan.md", "Project", r => { out.r = r; store.follow(r.id, r.old_id) }, win.failed))
            then(() => still && ed.fileId === "Work/Project.md", () => {
                win.refile("Other.md", "Other")
                out.busy = actions.running
                win.unrename(out.r) })
            then(() => still && ed.fileId === "Work/Plan.md", () => {})''')
        self.assertTrue(out["busy"])
        self.assertEqual(files, self.FILES)

    def test_folders_while_another_change_runs(self):
        out, _ = self.play('''
            then(() => true, () => { win.refile("Other.md", "Other"); win.makeFolder("New"); win.removeFolder("New"); win.makeFolder("Newer") })
            then(() => still && store.folders.some(f => f.path === "Newer"), () => { out.folders = store.folders.map(f => f.path) })''')
        self.assertEqual(out["folders"], ["Newer", "Work"])

    # A new note left empty goes as it is left, and the rows with it: the keys go on from the note open before it (#5689)
    def test_keys_from_a_new_note_left_empty(self):
        files = {"N%d.md" % i: "# N%d\n\nText %d.\n" % (i, i) for i in range(5)}
        for key, want in (("Down", ["N3.md", 0]), ("Up", ["N1.md", 0]), ("Down, Qt.ShiftModifier", ["N3.md", 1]),
                          ("S", ["N3.md", 0]), ("End", ["N4.md", 0])):
            with self.subTest(key=key):
                out, after = self.play('''
                    then(() => true, () => win.pick("N2.md"))
                    then(() => ed.fileId === "N2.md" && still, () => win.newNote(""))
                    then(() => view.noteEditor.blankNew && view.editing, () => {
                        view.release()
                        events.keyClick(Qt.Key_%s%s, -1) })
                    then(() => still && ed.open && ed.fileId === store.picked && store.shown.length === 5, () => {
                        out.at = [store.picked, marks.count] })''' % (key, "" if "," in key else ", Qt.NoModifier"), files)
                self.assertEqual(out, {"at": want})
                self.assertEqual(after, files)


if __name__ == "__main__":
    unittest.main()
