#!/usr/bin/env python3
"""A story's images (images.py, #4142): a character's pictures copied in beside it, named after it, their order in
.story.json and not in its Markdown, ones put there by hand found by their name, their files following a rename, a
move and a file becoming a group, trashed with it, and the story's every image with the texts that show it."""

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
import story  # noqa: E402

# A picture's bytes: what is in it doesn't matter, only its name and that it is a file
PIXEL = bytes.fromhex("89504e470d0a1a0a")


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err), mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(b""))):
        code = story.main(list(args))
    return code, json.loads(out.getvalue()) if code == 0 and "--json" in args else out.getvalue(), err.getvalue()


class ImagesTest(unittest.TestCase):
    def setUp(self):
        self.name = self.id().rsplit(".", 1)[-1]
        code, made, err = run("new", self.name, "--json")
        self.assertEqual(code, 0, err)
        self.root = Path(made["path"])
        self.src = Path(TMP.name) / "from" / self.name
        self.src.mkdir(parents=True)
        self.p("create", "Jack", "--under", "Characters")
        self.text = (self.root / "Characters/Jack.md").read_text()

    def p(self, *args):
        code, out, err = run("-p", self.name, *args)
        self.assertEqual(code, 0, err)
        return out

    def picture(self, name):
        (self.src / name).write_bytes(PIXEL)
        return str(self.src / name)

    def paths(self, nid):
        return [i["path"] for i in self.p("images", nid, "--json")["images"]]

    def add_three(self):
        self.p("images", "Characters/Jack.md", "--add", self.picture("a.jpg"), self.picture("b.PNG"), "--json")
        self.p("images", "Characters/Jack.md", "--add", self.picture("c.webp"), "--json")

    def test_pictures_are_copied_in_beside_the_character_named_after_it(self):
        self.add_three()
        self.assertEqual(self.paths("Characters/Jack.md"),
                         ["Characters/Jack.jpg", "Characters/Jack 2.png", "Characters/Jack 3.webp"])
        self.assertTrue((self.src / "a.jpg").exists())                       # a copy: the original stays
        self.assertEqual((self.root / "Characters/Jack.md").read_text(), self.text)
        order = json.loads((self.root / ".story.json").read_text())["images"]
        self.assertEqual(order["Characters/Jack.md"][0], "Characters/Jack.jpg")
        # Not in the tree: the tree is the story's text
        self.assertNotIn("Characters/Jack.jpg", [r["id"] for r in self.p("tree", "--json")["rows"]])

    def test_the_order_is_kept_and_changed(self):
        self.add_three()
        self.p("images", "Characters/Jack.md", "--move", "Characters/Jack 3.webp", "--to", "0", "--json")
        self.assertEqual(self.paths("Characters/Jack.md"),
                         ["Characters/Jack 3.webp", "Characters/Jack.jpg", "Characters/Jack 2.png"])

    def test_one_put_there_by_hand_comes_last_and_another_characters_not(self):
        self.p("images", "Characters/Jack.md", "--add", self.picture("a.jpg"), "--json")
        (self.root / "Characters/Jack 5.png").write_bytes(PIXEL)
        (self.root / "Characters/Jackie.png").write_bytes(PIXEL)
        self.p("create", "Jack 2", "--under", "Characters")
        (self.root / "Characters/Jack 2.png").write_bytes(PIXEL)              # Jack 2's own
        self.assertEqual(self.paths("Characters/Jack.md"), ["Characters/Jack.jpg", "Characters/Jack 5.png"])
        self.assertEqual(self.paths("Characters/Jack 2.md"), ["Characters/Jack 2.png"])

    def test_a_picture_in_the_story_already_is_listed_as_it_is(self):
        (self.root / "Mood").mkdir()
        (self.root / "Mood/rain.jpg").write_bytes(PIXEL)
        self.p("images", "Characters/Jack.md", "--add", str(self.root / "Mood/rain.jpg"), "--json")
        self.assertEqual(self.paths("Characters/Jack.md"), ["Mood/rain.jpg"])
        self.assertFalse((self.root / "Characters/Jack.jpg").exists())

    def test_not_a_picture_is_refused(self):
        (self.src / "notes.txt").write_text("x")
        code, _, err = run("-p", self.name, "images", "Characters/Jack.md", "--add", str(self.src / "notes.txt"))
        self.assertEqual(code, 1)
        self.assertIn("isn't a picture", err)

    def test_a_rename_takes_its_pictures_with_their_numbers(self):
        self.add_three()
        self.p("images", "Characters/Jack.md", "--move", "Characters/Jack 3.webp", "--to", "0", "--json")
        self.p("rename", "Characters/Jack.md", "John")
        self.assertEqual(self.paths("Characters/John.md"),
                         ["Characters/John 3.webp", "Characters/John.jpg", "Characters/John 2.png"])
        self.assertFalse((self.root / "Characters/Jack.jpg").exists())

    def test_a_file_made_a_group_and_moved_keeps_its_pictures(self):
        self.add_three()
        self.p("create", "Childhood", "--under", "Characters/Jack.md")        # Jack.md becomes Jack/Jack.md
        self.assertEqual(self.paths("Characters/Jack"),
                         ["Characters/Jack/Jack.jpg", "Characters/Jack/Jack 2.png", "Characters/Jack/Jack 3.webp"])
        self.p("move", "Characters/Jack", "--out")
        self.assertEqual(self.paths("Jack"), ["Jack/Jack.jpg", "Jack/Jack 2.png", "Jack/Jack 3.webp"])

    def test_trashed_with_its_character(self):
        self.add_three()
        with mock.patch("tree.nightdrive", return_value={"names": []}) as trash:
            self.p("trash", "Characters/Jack.md", "--json")
        given = trash.call_args.args
        self.assertIn(str(self.root / "Characters/Jack.md"), given)
        self.assertIn(str(self.root / "Characters/Jack 2.png"), given)

    def test_a_shared_picture_stays_when_its_character_is_trashed(self):
        # A picture of the story's own listed for Jack, and one of his that a chapter shows: neither goes with him (#4795)
        self.add_three()
        (self.root / "Images").mkdir()
        (self.root / "Images/x.png").write_bytes(PIXEL)
        (self.root / "Day 1.md").write_text("# Day 1\n\n![](Images/x.png)\n![](Characters/Jack%202.png)\n")
        self.p("images", "Characters/Jack.md", "--add", str(self.root / "Images/x.png"), "--json")
        self.assertIn("Images/x.png", self.paths("Characters/Jack.md"))
        with mock.patch("tree.nightdrive", return_value={"names": []}) as trash:
            self.p("trash", "Characters/Jack.md", "--json")
        given = trash.call_args.args
        self.assertIn(str(self.root / "Characters/Jack.jpg"), given)
        self.assertNotIn(str(self.root / "Images/x.png"), given)
        self.assertNotIn(str(self.root / "Characters/Jack 2.png"), given)

    def test_a_listed_path_outside_the_story_is_left_out(self):
        # .story.json written by hand: ×, a rename or a trash never reach a file outside the story (#4795)
        outside = self.src / "keep.png"
        outside.write_bytes(PIXEL)
        order = self.root / ".story.json"
        data = json.loads(order.read_text())
        data["images"] = {"Characters/Jack.md": [str(outside), os.path.relpath(outside, self.root / "Characters"),
                                                 os.path.relpath(outside, self.root)]}
        order.write_text(json.dumps(data))
        os.symlink(self.src, self.root / "Out")
        data["images"]["Characters/Jack.md"].append("Out/keep.png")
        order.write_text(json.dumps(data))
        self.assertEqual(self.paths("Characters/Jack.md"), [])
        code, _, err = run("-p", self.name, "images", "Characters/Jack.md", "--remove", "Out/keep.png")
        self.assertEqual(code, 1)
        with mock.patch("tree.nightdrive", return_value={"names": []}) as trash:
            self.p("trash", "Characters/Jack.md", "--json")
        self.assertEqual(trash.call_args.args[-1], str(self.root / "Characters/Jack.md"))
        self.assertTrue(outside.exists())

    def test_removed_to_the_trash(self):
        self.add_three()
        with mock.patch("tree.nightdrive", return_value={"names": ["x"]}) as trash:
            self.p("images", "Characters/Jack.md", "--remove", "Characters/Jack 2.png", "--json")
        self.assertEqual(trash.call_args.args[-1], str(self.root / "Characters/Jack 2.png"))

    def test_every_image_whose_and_where_shown(self):
        self.add_three()
        (self.root / "Images").mkdir()
        (self.root / "Images/sea view.jpg").write_bytes(PIXEL)
        (self.root / ".claude").mkdir(exist_ok=True)
        (self.root / ".claude/hidden.png").write_bytes(PIXEL)
        with open(self.root / "Overview.md", "a") as f:
            f.write("\n![The sea](<Images/sea view.jpg>)\n![](Characters/Jack.jpg \"Jack\")\n![](https://x.org/a.png)\n")
        found = {r["path"]: r for r in self.p("images", "--json")}
        self.assertEqual(set(found), {"Characters/Jack.jpg", "Characters/Jack 2.png", "Characters/Jack 3.webp",
                                      "Images/sea view.jpg"})
        self.assertEqual(found["Characters/Jack.jpg"]["title"], "Jack")
        self.assertEqual(found["Characters/Jack.jpg"]["shown_in"], ["Overview.md"])
        self.assertEqual(found["Images/sea view.jpg"]["of"], "")
        self.assertEqual(found["Images/sea view.jpg"]["shown_in"], ["Overview.md"])


if __name__ == "__main__":
    unittest.main()
