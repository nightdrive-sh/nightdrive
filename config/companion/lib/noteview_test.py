#!/usr/bin/env python3
"""The Notes view's requests on the computer (noteview.py, #4074), through the real `notes` command on a throwaway
folder: the list and its "same" while nothing changed, a search, a note with its MD5, a picture and what isn't one, a
save over the text it began from and one that lost to another (409 with the note as it is now), a new note named after
its heading, refile, and the demo's own trash.

    .github/ci/check.py --test config/companion/lib/noteview_test.py
"""
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = tempfile.mkdtemp(prefix="noteview-test-")
os.environ["XDG_STATE_HOME"] = os.path.join(TMP, "state")
os.environ["XDG_CACHE_HOME"] = os.path.join(TMP, "cache")
sys.path.insert(0, str(HERE))
import noteview  # noqa: E402
import noteview_demo  # noqa: E402


def md5(text):
    return hashlib.md5(text.encode()).hexdigest()


class View(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(dir=TMP))
        (self.root / "Work").mkdir()
        (self.root / "Plan.md").write_text("# Plan\n\nFirst #idea\n")
        (self.root / "Work/Q3.md").write_text("# Q3\r\n\r\nNumbers\r\n")
        (self.root / "Work/pic.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (self.root / ".hidden.md").write_text("# Hidden\n")
        self.view = noteview.Computer(self.root)

    def test_list_and_same(self):
        got = self.view.read()
        self.assertEqual(sorted(n["id"] for n in got["notes"]), ["Plan.md", "Work/Q3.md"])
        plan = next(n for n in got["notes"] if n["id"] == "Plan.md")
        self.assertEqual((plan["title"], plan["folder"], plan["tags"]), ("Plan", "", ["idea"]))
        self.assertEqual(set(plan), {"id", "title", "folder", "modified", "excerpt", "tags"})
        self.assertEqual([f["path"] for f in got["folders"]], ["Work"])
        self.assertEqual(got["tags"], [{"name": "idea", "count": 1}])
        self.assertEqual((got["source"], got["sync"]), ("computer", None))
        self.assertEqual(self.view.read(got["version"]), {"version": got["version"], "same": True})
        (self.root / "Plan.md").write_text("# Plan\n\nSecond\n")
        self.assertNotIn("same", self.view.read(got["version"]))

    def test_search(self):
        got = self.view.search("numbers")
        self.assertEqual([n["id"] for n in got["notes"]], ["Work/Q3.md"])
        self.assertEqual(got["notes"][0]["lines"], ["Numbers"])
        self.assertEqual(self.view.search("  ")["notes"], [])

    def test_note_keeps_its_bytes(self):
        note = self.view.note("Work/Q3.md")["note"]
        self.assertEqual(note["text"], "# Q3\r\n\r\nNumbers\r\n")
        self.assertEqual(note["md5"], md5(note["text"]))

    def test_paths_are_checked(self):
        for bad in ("../x.md", ".hidden.md", "Work/pic.png", "nope.md", ""):
            with self.assertRaises(noteview.NotFound, msg=bad):
                self.view.path(bad)
        self.assertEqual(self.view.file("Work/pic.png")[1], "image/png")
        self.assertEqual(noteview.get(self.view, ["file"], {"id": ["Plan.md"]})[0], 404)
        self.assertEqual(noteview.get(self.view, ["note"], {"id": ["../etc/passwd"]})[0], 404)

    def test_save_over_its_own_text_only(self):
        note = self.view.note("Plan.md")["note"]
        got = self.view.save({"id": "Plan.md", "text": "# Plan\n\nEdited\n", "expect": note["md5"]})["note"]
        self.assertEqual(got["md5"], md5("# Plan\n\nEdited\n"))
        status, body = noteview.post(self.view, "save", {"id": "Plan.md", "text": "lost", "expect": note["md5"]})
        self.assertEqual(status, 409)
        self.assertTrue(body["conflict"])
        self.assertEqual(body["note"]["text"], "# Plan\n\nEdited\n")
        self.assertEqual((self.root / "Plan.md").read_text(), "# Plan\n\nEdited\n")

    def test_a_save_says_what_it_began_from(self):
        status, body = noteview.post(self.view, "save", {"id": "Plan.md", "text": "blind"})
        self.assertEqual((status, (self.root / "Plan.md").read_text()), (400, "# Plan\n\nFirst #idea\n"))

    def test_a_new_note_that_isnt_written_leaves_none(self):
        real, fail = self.view.run, "write"

        def run(*args, **kw):
            if args[0] == fail:
                raise noteview.NotFound("No space left")
            return real(*args, **kw)
        self.view.run = run
        self.assertEqual(noteview.post(self.view, "save", {"text": "# Trip\n"})[0], 400)
        self.assertEqual(sorted(p.name for p in self.root.glob("*.md")), [".hidden.md", "Plan.md"])
        fail = "refile"         # written, only not named: saved all the same, or the page would make it again
        self.assertEqual(self.view.save({"text": "# Trip\n"})["note"]["id"], "Untitled.md")

    def test_new_note_and_refile(self):
        got = self.view.save({"folder": "Work", "text": "# Trip\n\nBags\n"})["note"]
        self.assertEqual(got["id"], "Work/Trip.md")
        self.assertEqual((self.root / "Work/Trip.md").read_text(), "# Trip\n\nBags\n")
        self.assertEqual(noteview.post(self.view, "save", {"text": "# "})[0], 400)
        self.view.save({"id": "Work/Trip.md", "text": "# Long trip\n\nBags\n", "expect": got["md5"]})
        moved = self.view.refile({"id": "Work/Trip.md", "was": "Trip"})
        self.assertEqual((moved["note"]["id"], moved["renamed"]), ("Work/Long trip.md", True))
        self.assertFalse((self.root / "Work/Trip.md").exists())

    def test_demo(self):
        demo = noteview_demo.Demo()
        ids = [n["id"] for n in demo.read()["notes"]]
        self.assertIn("Work/Release 0.7.md", ids)
        self.assertEqual(demo.file("Work/plan.png")[1], "image/png")
        demo.trash({"id": "Ideas.md"})
        self.assertNotIn("Ideas.md", [n["id"] for n in demo.read()["notes"]])


if __name__ == "__main__":
    unittest.main()
