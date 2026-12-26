#!/usr/bin/env python3
"""A note's pictures go with it (#4162): moved to another folder, its own pictures move along and the links to the
rest are written to reach them from there; the move back undoes both; to the trash, its own pictures go along and a
restore puts them all back. Run through `.github/ci/check.py --test plugins/notes/lib/pictures_test.py`."""

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# notes.py sends its changes as signals (signal_emit.py): to a runtime dir of the tests' own, never the user's bus
RUN = tempfile.mkdtemp(prefix="nrun", dir="/tmp")
os.environ["XDG_RUNTIME_DIR"] = RUN
atexit.register(shutil.rmtree, RUN, True)


class Pictures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.notes = self.home / "Notes"
        (self.notes / "Work").mkdir(parents=True)
        (self.notes / "Pics").mkdir()
        (self.notes / "Work/cat.png").write_bytes(b"cat")
        (self.notes / "Work/my dog.png").write_bytes(b"dog")
        (self.notes / "Work/shared.png").write_bytes(b"shared")
        (self.notes / "Pics/far.png").write_bytes(b"far")
        self.plan = ("# Plan\n![](cat.png) ![a dog](my%20dog.png \"Rex\")\n![](shared.png) ![](../Pics/far.png)\n"
                     "![](missing.png) ![](https://example.com/x.png) ![](/abs/y.png)\n")
        (self.notes / "Work/Plan.md").write_text(self.plan)
        (self.notes / "Work/Other.md").write_text("# Other\n![](shared.png)\n")
        os.utime(self.notes / "Work/Plan.md", (1_000_000, 1_000_000))

    def tearDown(self):
        self.tmp.cleanup()

    def notes_cmd(self, *args):
        env = dict(os.environ, NOTES_DIR=str(self.notes), HOME=str(self.home))
        done = subprocess.run([sys.executable, str(HERE / "notes.py"), *args], env=env, capture_output=True, text=True,
                              timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout) if "--json" in args else done.stdout

    def test_move_takes_its_own_and_relinks_the_rest(self):
        r = self.notes_cmd("move", "--json", "--", "Work/Plan.md", "Done")
        self.assertEqual(r["id"], "Done/Plan.md")
        self.assertEqual(sorted(p["to"] for p in r["pictures"]), ["Done/cat.png", "Done/my dog.png"])
        self.assertEqual((self.notes / "Done/cat.png").read_bytes(), b"cat")
        self.assertFalse((self.notes / "Work/cat.png").exists())
        self.assertTrue((self.notes / "Work/shared.png").exists())       # Other.md links it too: it stays
        text = (self.notes / "Done/Plan.md").read_text()
        self.assertEqual(text, "# Plan\n![](cat.png) ![a dog](my%20dog.png \"Rex\")\n![](../Work/shared.png) "
                               "![](../Pics/far.png)\n![](../Work/missing.png) ![](https://example.com/x.png) ![](/abs/y.png)\n")
        self.assertEqual((self.notes / "Done/Plan.md").stat().st_mtime, 1_000_000)   # not made the newest note

    def test_the_move_back_undoes_it(self):
        r = self.notes_cmd("move", "--json", "--", "Work/Plan.md", "Done/Deeper")
        self.assertIn("![](../../Work/shared.png)", (self.notes / "Done/Deeper/Plan.md").read_text())
        back = self.notes_cmd("move", "--json", "--", r["id"], r["old_folder"])
        self.assertEqual(back["id"], "Work/Plan.md")
        self.assertEqual((self.notes / "Work/Plan.md").read_text(), self.plan)
        self.assertEqual((self.notes / "Work/cat.png").read_bytes(), b"cat")
        self.assertEqual(list((self.notes / "Done/Deeper").iterdir()), [])

    def test_a_taken_name_gets_a_number_the_same_bytes_none(self):
        (self.notes / "Done").mkdir()
        (self.notes / "Done/cat.png").write_bytes(b"another cat")
        (self.notes / "Done/my dog.png").write_bytes(b"dog")
        self.notes_cmd("move", "--json", "--", "Work/Plan.md", "Done")
        text = (self.notes / "Done/Plan.md").read_text()
        self.assertIn("![](cat%202.png)", text)
        self.assertIn("![a dog](my%20dog.png \"Rex\")", text)
        self.assertEqual((self.notes / "Done/cat 2.png").read_bytes(), b"cat")
        self.assertFalse((self.notes / "Work/my dog.png").exists())

    def test_a_link_to_the_picture_isnt_its_copy(self):
        # Taken for the same bytes, the link was kept and the only picture deleted (#4783)
        (self.notes / "Done").mkdir()
        (self.notes / "Done/cat.png").symlink_to("../Work/cat.png")
        r = self.notes_cmd("move", "--json", "--", "Work/Plan.md", "Done")
        self.assertIn("![](cat%202.png)", (self.notes / "Done/Plan.md").read_text())
        self.assertEqual((self.notes / "Done/cat 2.png").read_bytes(), b"cat")
        self.notes_cmd("move", "--json", "--", r["id"], "Work")
        self.assertEqual((self.notes / "Work/cat 2.png").read_bytes(), b"cat")

    def test_a_note_reached_through_a_linked_folder_keeps_its_picture(self):
        (self.notes / "Link").symlink_to("Work")
        self.notes_cmd("move", "--json", "--", "Link/Plan.md", "Work")
        self.assertEqual((self.notes / "Work/cat.png").read_bytes(), b"cat")

    def test_a_picture_name_that_differs_by_case_is_taken(self):
        (self.notes / "Done").mkdir()
        (self.notes / "Done/Cat.png").write_bytes(b"another cat")
        self.notes_cmd("move", "--json", "--", "Work/Plan.md", "Done")
        self.assertEqual(sorted(p.name for p in (self.notes / "Done").glob("*.png")),
                         ["Cat.png", "cat 2.png", "my dog.png"])

    def test_trash_takes_its_own_and_restore_brings_them_back(self):
        r = self.notes_cmd("trash", "--json", "Work/Plan.md")
        self.assertEqual(sorted(r["pictures"]), ["Work/cat.png", "Work/my dog.png"])
        self.assertEqual(len(r["names"]), 3)
        self.assertFalse((self.notes / "Work/cat.png").exists())
        self.assertTrue((self.notes / "Work/shared.png").exists())
        # bin/notes restore's own step: the files command's restore
        env = dict(os.environ, NOTES_DIR=str(self.notes), HOME=str(self.home))
        done = subprocess.run([str(HERE.parents[2] / "bin/nightdrive"), "files", "restore", *r["names"]], env=env,
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((self.notes / "Work/Plan.md").read_text(), self.plan)
        self.assertEqual((self.notes / "Work/my dog.png").read_bytes(), b"dog")

    def test_a_note_without_pictures_moves_as_before(self):
        r = self.notes_cmd("move", "--json", "--", "Work/Other.md", "")
        self.assertEqual(r["pictures"], [])
        self.assertEqual((self.notes / "Other.md").read_text(), "# Other\n![](Work/shared.png)\n")


if __name__ == "__main__":
    unittest.main()
