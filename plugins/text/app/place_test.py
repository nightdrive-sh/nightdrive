#!/usr/bin/env python3
"""Text's place over a crash, a restart and the user's close (TextKeep.qml, #5906; kit/placeapp.py runs it): two files
and an untitled one with something in it, the second one shown, each with its cursor and scroll, its unsaved text in its
draft. Closed by the user, only what isn't saved comes back; `text FILE` after a crash shows that file. The text itself
over a reload and a kill: keep_sandbox_test.py."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402


class Text(placeapp.Case):
    name = "text"
    fields = """
            function read(): string {
                return JSON.stringify({ ready: keep.live && !win.reading, shown: win.doc ? win.doc.name : "", docs: win.docs.map(d => ({ name: d.name, cursor: d.area.cursorPosition,
                    y: d.scrolled, dirty: d.dirty, words: d.area.text.length })) })
            }
            function go(): void { win.open("%(dir)s/one.txt"); win.open("%(dir)s/two.txt") }
            function put(): void {
                win.docs[0].area.cursorPosition = 40; win.docs[0].scrollTo(900)
                win.docs[1].area.cursorPosition = 500; win.docs[1].scrollTo(1200)
            }
            function type(): void { win.newDoc(); win.doc.area.text = "in no file"; win.docs[0].area.insert(0, "mine "); win.show(1) }
            function write(): void { win.show(0); win.docs[0].area.insert(0, "again ") }
            function save(): void { win.docs[0].save() }
            function shut(): void { win.closed() }"""

    def make(self):
        self.fields = self.fields % {"dir": self.root}
        self.plugin("text")
        self.put_in("Doc.qml", "    function focusText()", "    function scrollTo(y) { flick.contentY = y }\n")
        self.put_in("TextKeep.qml", "    function changed() {", "    readonly property bool live: place.live\n")
        self.probe()
        for name in ("one", "two", "three"):
            (self.root / f"{name}.txt").write_text("".join(f"{name} line {i}\n" for i in range(300)))

    def there(self, now):
        return [d["name"] for d in now.get("docs", [])] == ["one.txt", "two.txt"] and now["shown"] == "two.txt"

    def went(self):
        super().went()
        self.ipc("put")
        now = self.still()
        self.assertEqual([(d["cursor"], d["y"]) for d in now["docs"]], [(40, 900), (500, 1200)])
        return now

    def rest(self, now):
        return now["docs"] == []

    def unsaved(self):
        self.went()
        self.ipc("type")
        self.assertTrue(until(lambda: len(list((self.root / "home/state/nightdrive/text/unsaved").glob("*.json"))) == 2))
        now = self.still()
        self.assertEqual([(d["name"], d["dirty"]) for d in now["docs"]], [("one.txt", True), ("two.txt", False), ("Untitled", True)])
        return now

    def test_unsaved_text_in_its_place(self):
        was = self.unsaved()
        self.restart()
        self.back(was)
        # Closed by the user it comes back too, the saved file doesn't
        self.ipc("shut")
        self.ended()
        self.start()
        self.assertTrue(until(lambda: sorted(d["name"] for d in self.read()["docs"]) == ["Untitled", "one.txt"]), self.read())

    def test_a_file_asked_for_as_text_starts(self):
        self.unsaved()
        self.restart()
        self.launch()
        self.assertTrue(until(lambda: self.read()))
        self.ipc("open", str(self.root / "three.txt"), target="text")
        self.assertTrue(until(lambda: len(self.read()["docs"]) == 4), self.read())
        self.assertEqual(self.still()["shown"], "three.txt")

    def test_a_draft_that_is_another_windows(self):
        """Another Text that still runs holds one.txt's draft: saving the file here leaves its text on the disk"""
        self.unsaved()
        self.restart()
        folder = self.root / "home/state/nightdrive/text/unsaved"
        theirs = next(f for f in folder.glob("*.json") if "mine " in f.read_text())
        text = theirs.read_text()
        away = self.root / "theirs"
        theirs.rename(away)                 # not among those taken, as one held isn't
        self.start()
        self.still()
        away.rename(theirs)
        self.ipc("write")
        self.assertTrue(until(lambda: any("again " in f.read_text() for f in folder.glob("*.json") if f != theirs)))
        self.ipc("save")
        self.assertTrue(until(lambda: "again " in (self.root / "one.txt").read_text()), self.read())
        self.still(2)
        self.assertEqual(theirs.read_text(), text)

    def test_a_file_gone_is_left_out(self):
        self.went()
        self.restart()
        (self.root / "two.txt").unlink()
        self.start()
        now = self.still()
        self.assertEqual(([d["name"] for d in now["docs"]], now["shown"]), (["one.txt"], "one.txt"))
        self.no_errors()


if __name__ == "__main__":
    unittest.main()
