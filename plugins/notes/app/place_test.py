#!/usr/bin/env python3
"""Notes' place over a crash, a restart and the user's close (NotesKeep.qml, #5905; kit/placeapp.py runs it): the
folder, the note open and how far it is scrolled, and the list scrolled away from it. A note gone meanwhile leaves its
folder, a note renamed as Notes went is opened under its new name, and an empty new one isn't looked for."""
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

NOTES = 40


class Notes(placeapp.Case):
    name = "notes"
    fields = """
            function read(): string { const e = view.noteEditor.markdown
                return JSON.stringify({ ready: place.live && store.loaded && e.open, folder: store.scopeFolder, tag: store.scopeTag,
                    note: e.fileId, y: Math.round(e.scrollY), cursor: e.cursor, top: list.view.count ? list.view.indexAt(20, list.view.contentY + 3) : -1, count: store.shown.length }) }
            function go(): void { store.pickFolder("Work"); win.pick("Work/Plan 05.md") }
            function scroll(note: real, rows: real): void { view.noteEditor.scroll(note); list.view.contentY = rows }
            function write(text: string): void { view.edit(); view.noteEditor.markdown.insert(text) }
            function search(): void { list.field.text = "05"; search.query = "05" }
            function fresh(): void { win.newNote("") }
            function tag(): void { store.pickTag("home") }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("notes")
        self.probe()
        self.notes = self.root / "home/Notes"
        (self.notes / "Work").mkdir(parents=True)
        for i in range(NOTES):
            for p in (self.notes / f"Top {i:02}.md", self.notes / "Work" / f"Plan {i:02}.md"):
                p.write_text(f"# {p.stem}\n\n" + (f"#home {p.stem} says something. " * 12 + "\n\n") * 30)
                os.utime(p, (1_700_000_000 - i, 1_700_000_000 - i))
        self.env.pop("NOTES_DIR", None)

    def there(self, now):
        return now.get("note") == "Work/Plan 05.md"

    def went(self):
        super().went()
        self.ipc("scroll", "700", "1500")
        self.assertTrue(until(lambda: self.read()["y"] == 700 and self.read()["top"] > 15), self.read())
        return self.still()

    def rest(self, now):
        return (now["folder"], now["note"], now["y"], now["top"], now["count"]) == ("Work", "Work/Plan 00.md", 0, 0, NOTES)

    def test_a_note_gone_leaves_its_folder(self):
        self.went()
        self.restart()
        (self.notes / "Work/Plan 05.md").unlink()
        self.start()
        now = self.still()
        self.assertEqual((now["folder"], now["note"], now["top"], now["count"]), ("Work", "Work/Plan 00.md", 0, NOTES - 1))

    def test_a_folder_gone_leaves_every_note(self):
        self.went()
        self.restart()
        for p in (self.notes / "Work").iterdir():
            p.unlink()
        (self.notes / "Work").rmdir()
        self.start()
        now = self.still()
        self.assertEqual((now["folder"], now["note"], now["count"]), ("", "Top 00.md", NOTES))

    def test_a_tag_stays_after_the_users_close(self):
        self.start()
        self.ipc("tag")
        self.assertTrue(until(lambda: self.read()["tag"] == "home"))
        self.ipc("shut")
        self.ended()
        self.start()
        self.assertEqual(self.still()["tag"], "home")

    def test_a_note_asked_for_over_a_search_put_back(self):
        self.start()
        self.ipc("search")
        self.assertTrue(until(lambda: self.read()["count"] == 2), self.read())
        self.still()
        for ask, note in ((("pick", "Work/Plan 07.md"), "Work/Plan 07.md"), (("newNote", ""), "Untitled.md")):
            self.kill()
            kept = json.loads(self.file.read_text())
            kept["place"]["query"] = "05"
            self.file.write_text(json.dumps(kept))
            self.launch()
            self.assertTrue(until(lambda ask=ask: self.read() and (self.ipc(*ask, target="notes"), True)[1]))
            # The notes read and the kept place done with, however long that takes (#6167)
            self.assertTrue(until(lambda note=note: self.read().get("ready") and self.read()["note"] == note), f"{self.read()}\n{self.log()}")
            now = self.still()
            self.assertEqual((now["note"], now["count"] > 2), (note, True), self.log())

    def new(self):
        self.start()
        self.ipc("go")
        self.assertTrue(until(lambda: self.there(self.read())), self.log())
        self.ipc("fresh")
        self.assertTrue(until(lambda: self.read()["note"] == "Work/Untitled.md"), self.log())

    def test_a_note_named_as_notes_goes(self):
        self.new()
        self.ipc("write", "Idea")
        self.restart()
        self.start()
        self.assertEqual(self.still()["note"], "Work/Idea.md")

    def test_an_empty_new_note(self):
        self.new()
        self.restart()
        self.assertFalse((self.notes / "Work/Untitled.md").exists())
        self.start()
        self.assertEqual(self.still()["note"], "Work/Plan 05.md")


if __name__ == "__main__":
    unittest.main()
