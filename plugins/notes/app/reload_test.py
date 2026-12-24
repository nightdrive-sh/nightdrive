#!/usr/bin/env python3
"""What Notes hasn't finished outlives a reload of its window, closing or not (#5083): a text being saved, in the open
note or one just left, a new note left empty to delete, a file to name after its title:
`.github/ci/check.py --test plugins/notes/app/reload_test.py`."""
import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import draftapp  # noqa: E402

# notes.py's next write, discard or refile (hold names it), held until long after the reload: before it has done
# anything, or after, its answer not given
PYTHON = """#!/bin/bash
if [[ -e "{root}/hold" ]]; then
    read -r what how < "{root}/hold"
    if [[ " $* " == *" $what "* ]]; then
        rm "{root}/hold"
        [[ $how == after ]] && "{python}" "$@" > "{root}/answer"
        touch "{root}/held"
        sleep 20 > /dev/null 2>&1
    fi
fi
exec "{python}" "$@"
"""


class Reload(draftapp.Base):
    name = "notes"
    fields = '''
            function read(): string { const e = view.noteEditor.markdown
                return JSON.stringify({ ready: place.live && e.open, id: e.fileId, text: e.text, status: e.status,
                                        blank: view.noteEditor.blankNew, cursor: e.cursor, visible: win.visible }) }
            function write(text: string): void { view.edit(); view.noteEditor.markdown.insert(text) }
            function pick(id: string): void { win.pick(id) }
            function fresh(): void { win.newNote("") }
            function quit(): void { win.quit(true) }'''

    def make(self):
        self.plugin("notes")
        self.probe()
        # Offscreen Quickshell answers no IPC after a reload: the file "close" closes the reloaded window, once all is
        # back in it ("later") or as it starts ("at once", and reloads once more: "and again")
        self.put_in("shell.qml", "    AppReload {}", """    FileView { id: closeFile; path: "%s/close"; blockLoading: true; blockWrites: true; printErrors: false }
    Timer { running: closeFile.text().trim() === "at once"; interval: 1; onTriggered: win.quit(true) }
    Timer { running: closeFile.text().trim() === "and again"; interval: 1
            onTriggered: { win.quit(true); closeFile.setText("no"); Quickshell.reload(false) } }
    Timer { running: place.live && closeFile.text().trim() === "later"; interval: 300; onTriggered: win.quit(true) }
""" % self.root)
        self.notes = self.root / "home/Notes"
        self.notes.mkdir(parents=True)
        for i, name in enumerate(("Plan", "Other")):
            p = self.notes / f"{name}.md"
            p.write_text(f"# {name}\n\nFirst.\n")
            os.utime(p, (1_700_000_000 - i, 1_700_000_000 - i))
        bin_ = self.root / "bin"
        bin_.mkdir()
        (bin_ / "python3").write_text(PYTHON.format(root=self.root, python=sys.executable))
        (bin_ / "python3").chmod(0o755)
        self.env["PATH"] = f"{bin_}:{self.env['PATH']}"
        self.env.pop("NOTES_DIR", None)

    def files(self):
        return {str(p.relative_to(self.notes)): p.read_text() for p in self.notes.rglob("*.md")}

    OTHER = "# Other\n\nFirst.\n"
    PLAN = "# Plan\n\nFirst.\n"

    def until(self, check):
        self.assertTrue(draftapp.until(check), f"{self.files()}\n{self.log()}")

    def hold(self, what, how="before"):
        (self.root / "hold").write_text(f"{what} {how}\n")

    def held(self):
        self.until((self.root / "held").exists)

    def saving(self, how="before"):
        """Plan open, "being saved" written in it and its save held"""
        self.start()
        self.assertEqual(self.read()["id"], "Plan.md")
        self.hold("write", how)
        self.ipc("write", " being saved")
        self.held()

    def new(self, text=""):
        self.start()
        self.ipc("fresh")
        self.until(lambda: self.read().get("id") == "Untitled.md")
        if text:
            self.ipc("write", text)

    def reload(self, close=""):
        if close:
            (self.root / "close").write_text(close)
        self.ipc("reload")

    def closes(self):
        self.proc.wait(20)
        self.assertIn("Reloading configuration", self.log())
        self.no_errors()

    def stays(self):
        time.sleep(1)
        self.assertIsNone(self.proc.poll(), self.log())
        self.no_errors()

    def test_a_reload_as_it_closes_saves_the_text_and_closes_it(self):
        for how in ("before", "after"):     # written but not answered: no conflict
            with self.subTest(how):
                self.saving(how)
                self.ipc("write", ", and more")
                self.ipc("quit")
                self.reload()
                self.closes()
                self.assertEqual(self.files(), {"Plan.md": "# Plan\n\nFirst. being saved, and more\n", "Other.md": self.OTHER})
            (self.notes / "Plan.md").write_text(self.PLAN)
            (self.root / "held").unlink()

    def test_a_note_left_for_another_keeps_its_text(self):
        self.saving()
        self.ipc("pick", "Other.md")
        self.until(lambda: self.read().get("id") == "Other.md")
        self.reload()
        self.until(lambda: self.files()["Plan.md"] == "# Plan\n\nFirst. being saved\n")
        self.stays()
        self.assertEqual(self.after_reload()["id"], "Other.md")
        self.assertEqual(self.files(), {"Plan.md": "# Plan\n\nFirst. being saved\n", "Other.md": self.OTHER})

    def test_both_notes_texts_are_kept(self):
        self.saving("after")
        self.ipc("write", ", and more")
        self.ipc("pick", "Other.md")
        self.until(lambda: self.read().get("id") == "Other.md")
        self.ipc("write", " here too")
        self.reload()
        want = {"Plan.md": "# Plan\n\nFirst. being saved, and more\n", "Other.md": "# Other\n\nFirst. here too\n"}
        self.until(lambda: self.files() == want)
        self.stays()
        self.assertEqual(self.files(), want)

    def test_the_open_note_goes_on_where_it_was(self):
        self.saving("after")
        self.ipc("write", ", and more")
        at = self.read()["cursor"]
        self.reload()
        self.until(lambda: self.after_reload().get("status") == "Saved" and "and more" in self.files()["Plan.md"])
        self.stays()
        self.assertEqual(self.after_reload()["cursor"], at)
        self.assertEqual(self.files(), {"Plan.md": "# Plan\n\nFirst. being saved, and more\n", "Other.md": self.OTHER})

    def test_changed_elsewhere_as_it_reloads_it_is_held_as_a_conflict(self):
        self.saving()
        (self.notes / "Plan.md").write_text("# Plan\n\nTheirs.\n")
        self.reload()
        self.until(lambda: self.after_reload().get("status") == "Changed elsewhere")
        self.stays()
        self.assertIn("being saved", self.after_reload()["text"])
        self.assertEqual(self.files(), {"Plan.md": "# Plan\n\nTheirs.\n", "Other.md": self.OTHER})

    def test_changed_elsewhere_as_it_closes_it_is_kept_aside(self):
        self.saving()
        (self.notes / "Plan.md").write_text("# Plan\n\nTheirs.\n")
        self.ipc("quit")
        self.reload()
        self.closes()
        self.assertEqual(self.files(), {"Plan.md": "# Plan\n\nTheirs.\n", "Other.md": self.OTHER,
                                        "Plan (not saved).md": "# Plan (not saved)\n\nFirst. being saved\n"})

    def test_kept_aside_as_it_reloads_it_is_in_one_note(self):
        self.start()
        self.hold("create", "after")        # made, its answer not heard
        self.ipc("write", " mine")
        (self.notes / "Plan.md").write_text("# Plan\n\nTheirs.\n")
        self.ipc("quit")
        self.held()
        self.reload()
        self.closes()
        self.assertEqual(self.files(), {"Plan.md": "# Plan\n\nTheirs.\n", "Other.md": self.OTHER,
                                        "Plan (not saved).md": "# Plan (not saved)\n\nFirst. mine\n"})

    def test_it_stays_out_of_sight_as_it_closes(self):
        self.saving()
        self.ipc("quit")
        self.hold("write")              # the one asked again too
        self.reload()
        self.until(lambda: self.after_reload().get("visible") is False)
        self.closes()

    def test_the_text_a_window_from_before_kept_is_saved(self):
        # The update that brought the saves kept reloads a window that kept the open note's text alone
        keep = self.app / "NotesKeep.qml"
        now = keep.read_text()
        self.assertEqual(now.count("unsaved: e.unsaved,"), 1)
        keep.write_text(now.replace("unsaved: e.unsaved,", "text: e.dirty ? e.text : null, base: e.base,")
                        .replace("writing: root.view.noteEditor.writing,", ""))
        self.saving()
        keep.write_text(now)
        self.reload()
        self.until(lambda: self.files()["Plan.md"] == "# Plan\n\nFirst. being saved\n")
        self.stays()

    def test_closed_as_the_reloaded_window_starts(self):
        self.saving()
        self.reload("at once")
        self.closes()
        self.assertEqual(self.files(), {"Plan.md": "# Plan\n\nFirst. being saved\n", "Other.md": self.OTHER})

    def test_closed_as_the_reloaded_window_starts_and_reloaded_again(self):
        self.saving()
        self.reload("and again")
        self.closes()
        self.assertEqual(self.log().count("Reloading configuration"), 2, self.log())
        self.assertEqual(self.files(), {"Plan.md": "# Plan\n\nFirst. being saved\n", "Other.md": self.OTHER})

    def test_a_new_note_left_empty_goes(self):
        self.new()
        self.hold("discard")
        self.ipc("quit")
        self.held()
        self.reload()
        self.closes()
        self.assertEqual(self.files(), {"Plan.md": self.PLAN, "Other.md": self.OTHER})

    def test_a_new_note_empty_over_a_reload_goes_when_left(self):
        self.new()
        self.reload("later")
        self.closes()
        self.assertEqual(self.files(), {"Plan.md": self.PLAN, "Other.md": self.OTHER})

    def test_a_note_is_named_after_its_title_as_it_closes(self):
        for what in ("write", "refile"):
            with self.subTest(what):
                self.new()
                self.hold(what)
                self.ipc("write", "Idea")
                self.ipc("quit")
                self.held()
                self.reload()
                self.closes()
                self.assertEqual(self.files(), {"Plan.md": self.PLAN, "Other.md": self.OTHER, "Idea.md": "# Idea\n"})
            (self.notes / "Idea.md").unlink()
            (self.root / "held").unlink()

    def test_a_note_written_in_before_a_reload_is_named_when_left(self):
        self.new("Idea")
        self.until(lambda: self.files().get("Untitled.md") == "# Idea\n" and self.read()["status"] == "Saved")
        self.reload("later")
        self.closes()
        self.assertEqual(self.files(), {"Plan.md": self.PLAN, "Other.md": self.OTHER, "Idea.md": "# Idea\n"})


if __name__ == "__main__":
    unittest.main()
