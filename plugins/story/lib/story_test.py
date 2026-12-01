#!/usr/bin/env python3
"""Story's projects and tree (projects.py, tree.py, story.py, #4116): a new story's folder, files made under others and
their order kept in .story.json across reads, moves into and out of a folder moving the files with them, renames,
the disk winning over the order file, and the editor's write with its checks."""

import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
TMP = tempfile.TemporaryDirectory()
os.environ["STORIES_DIR"] = str(Path(TMP.name) / "Stories")
os.environ["XDG_STATE_HOME"] = str(Path(TMP.name) / "state")
sys.path.insert(0, str(HERE))
import projects  # noqa: E402
import story  # noqa: E402
from tree import Tree  # noqa: E402


def run(*args, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err), mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(stdin.encode()))):
        code = story.main(list(args))
    return code, json.loads(out.getvalue()) if code == 0 and "--json" in args else out.getvalue(), err.getvalue()


def titles(root):
    return [("  " * r["depth"]) + r["title"] for r in Tree(root).rows()]


class StoryTest(unittest.TestCase):
    def setUp(self):
        self.name = self.id().rsplit(".", 1)[-1]
        code, made, err = run("new", self.name, "--json")
        self.assertEqual(code, 0, err)
        self.root = Path(made["path"])

    def p(self, *args, stdin=""):
        return run("-p", self.name, *args, stdin=stdin)

    def test_a_new_story_has_its_overview_and_characters(self):
        self.assertTrue((self.root / "Overview.md").is_file())
        self.assertTrue((self.root / "Characters").is_dir())
        self.assertEqual(titles(self.root), ["Overview", "Characters"])

    def test_a_file_under_another_and_the_order_kept(self):
        self.p("create", "Chapter 1")
        self.p("create", "Dialogue", "--under", "Chapter 1.md")
        self.p("create", "Jack", "--under", "Characters")
        self.p("create", "Prologue", "--after", "Overview.md")
        # Nested in the tree only: the dialogue's file stays beside its scene's
        self.assertTrue((self.root / "Dialogue.md").is_file())
        self.assertTrue((self.root / "Characters/Jack.md").is_file())
        self.assertEqual(titles(self.root),
                         ["Overview", "Prologue", "Characters", "  Jack", "Chapter 1", "  Dialogue"])
        self.assertEqual((self.root / "Dialogue.md").read_text(), "# Dialogue\n\n")

    def test_moves_up_down_in_and_out(self):
        self.p("create", "A")
        self.p("create", "B")
        self.p("move", "B.md", "--up")
        self.assertEqual(titles(self.root), ["Overview", "Characters", "B", "A"])
        self.p("move", "A.md", "--in")
        self.assertEqual(titles(self.root), ["Overview", "Characters", "B", "  A"])
        self.p("move", "A.md", "--out")
        self.assertEqual(titles(self.root), ["Overview", "Characters", "B", "A"])

    def test_into_a_folder_and_out_the_file_moves_with_those_under_it(self):
        self.p("create", "Jack")
        self.p("create", "Notes on Jack", "--under", "Jack.md")
        code, r, _ = self.p("move", "Jack.md", "--in", "--json")
        self.assertEqual(r["id"], "Characters/Jack.md")
        self.assertTrue((self.root / "Characters/Notes on Jack.md").is_file())
        self.assertFalse((self.root / "Jack.md").exists())
        self.assertEqual(titles(self.root), ["Overview", "Characters", "  Jack", "    Notes on Jack"])
        self.p("move", "Characters/Jack.md", "--out")
        self.assertTrue((self.root / "Jack.md").is_file())
        self.assertTrue((self.root / "Notes on Jack.md").is_file())

    def test_a_move_onto_a_name_taken_is_refused(self):
        self.p("create", "Jack", "--under", "Characters")
        self.p("create", "Jack")
        code, _, err = self.p("move", "Jack.md", "--in")
        self.assertEqual(code, 1)
        self.assertIn("there already", err)
        self.assertTrue((self.root / "Jack.md").is_file())

    def test_rename_renames_the_file_and_its_heading(self):
        self.p("create", "Chaper 1")
        self.p("create", "Talk", "--under", "Chaper 1.md")
        code, r, _ = self.p("rename", "Chaper 1.md", "Chapter 1", "--json")
        self.assertEqual((r["id"], r["old_id"]), ("Chapter 1.md", "Chaper 1.md"))
        self.assertEqual((self.root / "Chapter 1.md").read_text(), "# Chapter 1\n\n")
        self.assertEqual(titles(self.root), ["Overview", "Characters", "Chapter 1", "  Talk"])

    def test_renaming_a_folder_keeps_what_is_in_it(self):
        self.p("create", "Jack", "--under", "Characters")
        self.p("rename", "Characters", "Cast")
        self.assertTrue((self.root / "Cast/Jack.md").is_file())
        self.assertEqual(titles(self.root), ["Overview", "Cast", "  Jack"])

    def test_the_disk_wins_over_the_order_file(self):
        self.p("create", "Scene")
        self.p("create", "Line", "--under", "Scene.md")
        (self.root / "Scene.md").unlink()                  # removed in Files: what was under it takes its place
        (self.root / "Characters/Darlene.md").write_text("# Darlene\n")     # made by Claude: last in its folder
        self.assertEqual(titles(self.root), ["Overview", "Characters", "  Darlene", "Line"])
        # Read only: the order file is written at the next change, not by a look at the tree
        self.p("move", "Line.md", "--up")
        self.assertEqual(titles(self.root), ["Overview", "Line", "Characters", "  Darlene"])
        self.assertNotIn("Scene.md", (self.root / ".story.json").read_text())

    def test_write_checks_what_it_writes_over(self):
        text = "# Overview\n\nNew text\n"
        md5 = hashlib.md5(text.encode()).hexdigest()
        old = (self.root / "Overview.md").read_text()
        code, r, _ = self.p("write", "Overview.md", "--json", "--md5", md5, "--expect",
                            hashlib.md5(old.encode()).hexdigest(), stdin=text)
        self.assertEqual(code, 0)
        self.assertEqual(r["md5"], md5)
        self.assertEqual((self.root / "Overview.md").read_text(), text)
        # Saved elsewhere since: exit 3, nothing written
        code, _, _ = self.p("write", "Overview.md", "--json", "--expect", "0" * 32, stdin="mine")
        self.assertEqual(code, 3)
        # Cut short on the way: refused
        code, _, _ = self.p("write", "Overview.md", "--json", "--md5", md5, stdin="# Over")
        self.assertEqual(code, 1)
        self.assertEqual((self.root / "Overview.md").read_text(), text)

    def test_no_file_outside_the_story(self):
        code, _, err = self.p("read", "../../etc/passwd", "--json")
        self.assertEqual(code, 1)
        code, _, _ = self.p("write", "../outside.md", stdin="x")
        self.assertEqual(code, 1)

    def test_pick_remembers_the_story_and_its_file(self):
        self.p("pick", "Overview.md")
        rows = {p["name"]: p for p in projects.list_projects()}
        self.assertTrue(rows[self.name]["current"])
        self.assertEqual(rows[self.name]["open"], "Overview.md")
        self.p("pick")                                       # the story alone: its file kept
        self.assertEqual({p["name"]: p for p in projects.list_projects()}[self.name]["open"], "Overview.md")

    def test_a_story_name_taken_or_empty_is_refused(self):
        self.assertEqual(run("new", self.name)[0], 1)
        self.assertEqual(run("new", " ../ ")[0], 1)


if __name__ == "__main__":
    unittest.main()
