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


class Tty(io.TextIOWrapper):
    def isatty(self):
        return True


def run(*args, stdin="", tty=False):
    out, err = io.StringIO(), io.StringIO()
    given = (Tty if tty else io.TextIOWrapper)(io.BytesIO(stdin.encode()))
    with redirect_stdout(out), redirect_stderr(err), mock.patch("sys.stdin", given):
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

    def test_create_takes_a_text_only_whole(self):
        md5 = hashlib.md5("what I wrote\n".encode()).hexdigest()
        code, r, err = self.p("create", "--json", "--md5", md5, "Scene (not saved)", stdin="what I wrote\n")
        self.assertEqual(code, 0, err)
        self.assertEqual((self.root / r["id"]).read_text(), "# Scene (not saved)\n\nwhat I wrote\n")
        # Asked again after a reload that ended the first before its answer: the same file; another text, one of its own
        again = self.p("create", "--json", "--md5", md5, "Scene (not saved)", stdin="what I wrote\n")[1]
        self.assertEqual(again, r)
        other = hashlib.md5(b"more").hexdigest()
        more = [self.p("create", "--json", "--md5", other, "Scene (not saved)", stdin="more")[1]["id"] for _ in range(2)]
        self.assertEqual(more, ["Scene (not saved) 2.md"] * 2)
        self.assertEqual(self.p("create", "--md5", md5, "Cut", stdin="what I")[0], 1)
        self.assertFalse((self.root / "Cut.md").exists())

    def test_a_new_story_has_its_overview_and_characters(self):
        self.assertTrue((self.root / "Overview.md").is_file())
        self.assertTrue((self.root / "Characters").is_dir())
        self.assertEqual(titles(self.root), ["Overview", "Characters"])

    def test_chapters_days_and_files_to_any_depth(self):
        self.p("create", "Chapter 1")
        self.p("create", "Day 1", "--under", "Chapter 1.md")          # the chapter's file becomes its group
        self.p("create", "Story", "--under", "Chapter 1/Day 1.md")
        self.p("create", "Dialogue", "--after", "Chapter 1/Day 1/Story.md")
        self.p("create", "Day 2", "--after", "Chapter 1/Day 1")
        self.p("create", "Story", "--under", "Chapter 1/Day 2.md")      # the same name in another day
        self.p("create", "Prologue", "--after", "Overview.md")
        self.assertEqual(titles(self.root), ["Overview", "Prologue", "Characters", "Chapter 1", "  Day 1",
                                             "    Story", "    Dialogue", "  Day 2", "    Story"])
        # The disk mirrors it, each group's own text its folder's note
        for f in ("Chapter 1/Chapter 1.md", "Chapter 1/Day 1/Day 1.md", "Chapter 1/Day 1/Story.md",
                  "Chapter 1/Day 1/Dialogue.md", "Chapter 1/Day 2/Story.md"):
            self.assertTrue((self.root / f).is_file(), f)
        self.assertEqual((self.root / "Chapter 1/Day 1/Dialogue.md").read_text(), "# Dialogue\n\n")
        rows = {r["id"]: r for r in Tree(self.root).rows()}
        self.assertEqual(rows["Chapter 1/Day 1"]["doc"], "Chapter 1/Day 1/Day 1.md")
        self.assertEqual(rows["Characters"]["doc"], "")              # a group without a text of its own

    def test_a_folder_of_pictures_is_no_group(self):
        # The texts' pictures (#4141) go in Images; an empty folder is still a group (one just made)
        (self.root / "Images").mkdir()
        (self.root / "Images" / "cabin.jpg").write_bytes(b"x")
        (self.root / "Empty").mkdir()
        self.assertEqual(titles(self.root), ["Overview", "Characters", "Empty"])

    def test_a_group_made_and_its_note(self):
        self.p("create", "Chapter 2", "--group")
        self.assertTrue((self.root / "Chapter 2/Chapter 2.md").is_file())
        code, r, _ = self.p("note", "Characters", "--json")
        self.assertEqual(r["doc"], "Characters/Characters.md")
        self.assertEqual((self.root / r["doc"]).read_text(), "# Characters\n\n")

    def test_moves_up_down_in_and_out(self):
        self.p("create", "A")
        self.p("create", "B")
        self.p("move", "B.md", "--up")
        self.assertEqual(titles(self.root), ["Overview", "Characters", "B", "A"])
        code, r, _ = self.p("move", "A.md", "--in", "--json")       # under B, which becomes a group
        self.assertEqual(r["id"], "B/A.md")
        self.assertEqual(titles(self.root), ["Overview", "Characters", "B", "  A"])
        self.assertTrue((self.root / "B/B.md").is_file())
        self.p("move", "B/A.md", "--out")
        self.assertEqual(titles(self.root), ["Overview", "Characters", "B", "A"])
        self.assertTrue((self.root / "A.md").is_file())

    def test_a_group_moves_with_all_in_it(self):
        self.p("create", "Day 1")
        self.p("create", "Story", "--under", "Day 1.md")
        self.p("create", "Chapter 1")
        self.p("move", "Day 1", "--under", "Chapter 1.md")
        self.assertTrue((self.root / "Chapter 1/Day 1/Story.md").is_file())
        self.assertEqual(titles(self.root), ["Overview", "Characters", "Chapter 1", "  Day 1", "    Story"])

    def test_a_move_onto_a_name_taken_is_refused(self):
        self.p("create", "Jack", "--under", "Characters")
        self.p("create", "Jack")
        code, _, err = self.p("move", "Jack.md", "--in")
        self.assertEqual(code, 1)
        self.assertIn("there already", err)
        self.assertTrue((self.root / "Jack.md").is_file())

    def test_a_name_taken_as_a_file_or_a_group_gets_a_number(self):
        self.p("create", "Day 1", "--group")
        code, r, _ = self.p("create", "Day 1", "--json")
        self.assertEqual(r["id"], "Day 1 2.md")

    def test_rename_renames_the_file_and_its_heading(self):
        self.p("create", "Chaper 1")
        self.p("create", "Talk", "--under", "Chaper 1.md")
        code, r, _ = self.p("rename", "Chaper 1", "Chapter 1", "--json")
        self.assertEqual((r["id"], r["old_id"], r["doc"]), ("Chapter 1", "Chaper 1", "Chapter 1/Chapter 1.md"))
        self.assertEqual((self.root / "Chapter 1/Chapter 1.md").read_text(), "# Chapter 1\n\n")
        self.assertTrue((self.root / "Chapter 1/Talk.md").is_file())
        self.assertEqual(titles(self.root), ["Overview", "Characters", "Chapter 1", "  Talk"])

    def test_the_disk_wins_over_the_order_file(self):
        self.p("create", "Scene")
        self.p("create", "Line", "--under", "Scene.md")
        self.p("create", "Other")
        (self.root / "Other.md").unlink()                                  # removed in Files
        (self.root / "Characters/Darlene.md").write_text("# Darlene\n")     # made by Claude: last in its group
        self.assertEqual(titles(self.root), ["Overview", "Characters", "  Darlene", "Scene", "  Line"])
        # Read only: the order file is written at the next change, not by a look at the tree
        self.p("move", "Scene", "--up")
        self.assertNotIn("Other.md", (self.root / ".story.json").read_text())

    def test_write_checks_what_it_writes_over(self):
        text = "# Overview\n\nNew text\n"
        md5 = hashlib.md5(text.encode()).hexdigest()
        old = (self.root / "Overview.md").read_text()
        code, r, _ = self.p("write", "Overview.md", "--json", "--md5", md5, "--expect",
                            hashlib.md5(old.encode()).hexdigest(), stdin=text)
        self.assertEqual(code, 0)
        self.assertEqual(r["md5"], md5)
        self.assertEqual((self.root / "Overview.md").read_text(), text)
        # Asked again after a reload of the window that came before the answer: the file has it, no conflict (#5080)
        code, r, _ = self.p("write", "Overview.md", "--json", "--md5", md5, "--expect",
                            hashlib.md5(old.encode()).hexdigest(), stdin=text)
        self.assertEqual((code, r["md5"]), (0, md5))
        # Saved elsewhere since: exit 3, nothing written
        code, _, _ = self.p("write", "Overview.md", "--json", "--expect", "0" * 32, stdin="mine")
        self.assertEqual(code, 3)
        # Cut short on the way: refused
        code, _, _ = self.p("write", "Overview.md", "--json", "--md5", md5, stdin="# Over")
        self.assertEqual(code, 1)
        self.assertEqual((self.root / "Overview.md").read_text(), text)

    def test_an_empty_write_leaves_the_file(self):
        # Nothing on stdin (an empty pipe, a terminal) emptied the file; now only --md5 (the window's) or --empty (#4795)
        old = (self.root / "Overview.md").read_text()
        for given in ("", "\n"):        # an unset variable echoed is a line break alone
            code, _, err = self.p("write", "Overview.md", stdin=given)
            self.assertEqual(code, 1)
            self.assertIn("--empty", err)
        self.assertEqual((self.root / "Overview.md").read_text(), old)
        code, _, _ = run("-p", self.name, "write", "Overview.md", "--empty", tty=True)
        self.assertEqual(code, 1)
        self.assertEqual((self.root / "Overview.md").read_text(), old)
        code, _, _ = self.p("write", "Overview.md", "--md5", hashlib.md5(b"").hexdigest(), stdin="")
        self.assertEqual(code, 0)
        self.assertEqual((self.root / "Overview.md").read_text(), "")
        (self.root / "Overview.md").write_text(old)
        code, _, _ = self.p("write", "Overview.md", "--empty", stdin="")
        self.assertEqual(code, 0)
        self.assertEqual((self.root / "Overview.md").read_text(), "")

    def test_a_tree_change_keeps_a_draft_id_given_meanwhile(self):
        # Tree.save wrote back .story.json as it read it, so a draft's count given between was lost (#4795)
        tree = Tree(self.root)
        self.p("draft", "Overview.md", "--title", "T", stdin="text")
        given = json.loads((self.root / ".story.json").read_text())["drafts"]
        tree.save()
        self.assertEqual(json.loads((self.root / ".story.json").read_text())["drafts"], given)
        # And what this one changed is still its own
        tree.kept["images"] = {"Overview.md": ["x.png"]}
        tree.save()
        data = json.loads((self.root / ".story.json").read_text())
        self.assertEqual((data["drafts"], data["images"]), (given, {"Overview.md": ["x.png"]}))
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.endswith(".tmp")], [])

    def test_a_tree_command_waits_for_another_one(self):
        # Each read .story.json alone, so a move made meanwhile was written over by what the other had read (#4795)
        import subprocess
        self.p("create", "C1"); self.p("create", "C2")
        env = dict(os.environ)
        with projects.locked(self.root):
            other = subprocess.Popen([sys.executable, "-I", str(Path(story.__file__)), "-p", self.name, "move", "C2.md",
                                      "--up"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            with self.assertRaises(subprocess.TimeoutExpired):
                other.wait(timeout=1)
            # What this one writes meanwhile, the other reads once it has the lock
            tree = Tree(self.root)
            tree.kept["images"] = {"C1.md": ["x.png"]}
            tree.save()
        self.assertEqual(other.wait(timeout=30), 0, other.stderr.read())
        other.stderr.close()
        data = json.loads((self.root / ".story.json").read_text())
        self.assertEqual(data["images"], {"C1.md": ["x.png"]})
        ids = [r["id"] for r in Tree(self.root).rows()]
        self.assertLess(ids.index("C2.md"), ids.index("C1.md"))

    def test_state_writers_at_once_keep_each_others(self):
        # pick as j and k go by and prefs at once: each kept the other's or failed on one .tmp name (#4795)
        import threading
        errors = []

        def picks():
            try:
                for i in range(40):
                    projects.pick(self.name, f"F{i}.md")
            except Exception as e:      # noqa: BLE001 (the test's own failure)
                errors.append(e)
        threads = [threading.Thread(target=picks) for _ in range(3)]
        for t in threads:
            t.start()
        for i in range(40):
            projects.prefs(claude="hidden" if i % 2 else "shown")
        projects.prefs(claude="hidden")
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        state = projects.read_state()
        self.assertEqual(state["prefs"], {"claude": "hidden"})
        self.assertEqual(state["project"], self.name)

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
