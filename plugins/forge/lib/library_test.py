#!/usr/bin/env python3
"""The library on disk: names, finding a print by a part of its name, the history, and nothing left of a failed add (#4468): `.github/ci/check.py --test plugins/forge/lib/library_test.py`."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import library  # noqa: E402


class Library(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["FORGE_LIBRARY"] = os.path.join(self.tmp.name, "Prints")
        self.addCleanup(os.environ.pop, "FORGE_LIBRARY")

    def add(self, name, **data):
        with library.new(name) as p:
            p.data.update(data)
        return p

    def test_names(self):
        self.assertEqual(library.slug("Pipe hook (22 mm)"), "pipe-hook-22-mm")
        self.assertEqual(library.slug("Hyllynkannatin äöå"), "hyllynkannatin-aoa")
        self.assertEqual(library.slug("../../"), "print")
        self.assertEqual(library.slug("日本"), "print")
        self.assertEqual(library.title("/x/pipe_hook-v2.stl"), "pipe hook v2")
        self.assertEqual(library.title("pipe-hook-model_files.zip"), "pipe hook")

    def test_two_of_a_name_get_a_folder_each(self):
        self.assertEqual([self.add("Hook").id, self.add("Hook").id], ["hook", "hook-2"])
        self.assertEqual(library.find("hook").id, "hook")

    def test_finding(self):
        for name in ("Pipe hook", "Pipe clamp", "Wall hook"):
            self.add(name)
        self.assertEqual(library.find("Pipe Hook").id, "pipe-hook")
        self.assertEqual(library.find("wall").id, "wall-hook")
        self.assertEqual(library.find("clamp").id, "pipe-clamp")
        with self.assertRaisesRegex(library.LibraryError, "which one"):
            library.find("pipe")
        with self.assertRaisesRegex(library.LibraryError, "no such print"):
            library.find("box")

    def test_a_failed_add_leaves_nothing(self):
        with self.assertRaises(ValueError), library.new("Hook") as p:
            with open(p.path("source", "a.stl"), "w", encoding="ascii"):
                raise ValueError
        self.assertEqual(os.listdir(library.root()), [])

    def test_folders_that_arent_prints_are_left_out(self):
        self.add("Hook")
        os.mkdir(os.path.join(library.root(), "mine"))
        os.mkdir(os.path.join(library.root(), "broken"))
        for text in ("{", "[]"):
            with open(os.path.join(library.root(), "broken", "project.json"), "w", encoding="ascii") as f:
                f.write(text)
            self.assertEqual([p.id for p in library.all_projects()], ["hook"])

    def test_history(self):
        p = self.add("Hook")
        self.assertFalse(p.ended("done"))
        p.started({"copies": 1})
        self.assertTrue(p.ended("stopped", 60))
        self.assertFalse(p.ended("done", 90))          # it has its result
        p.started({"copies": 4})
        with open(p.path("history.jsonl"), "a", encoding="ascii") as f:
            f.write('{"at": 12')
        self.assertEqual([(h["copies"], h["result"], h["seconds"]) for h in p.history()], [(1, "stopped", 60), (4, None, None)])


    def test_what_a_killed_command_left_goes_after_an_hour(self):
        """An add or a slicing killed midway (the window closed) leaves its hidden folder: `list` removes it (#4792)."""
        p = self.add("Hook")
        root, now = os.environ["FORGE_LIBRARY"], 10_000_000
        made = {}
        for name, age in ((".new-old", 7200), (".new-young", 60), ("hook/.slice-old", 7200), ("hook/.slice-young", 60),
                          (".other", 7200), ("hook/source", 7200)):
            path = made[name] = os.path.join(root, name)
            os.makedirs(os.path.join(path, "inner"), exist_ok=True)
            for each in (os.path.join(path, "inner"), path):
                os.utime(each, (now - age, now - age))
        # One whose folder is old, but a file in it was written a minute ago: an add copying a big zip
        os.makedirs(os.path.join(root, ".new-busy", "source"))
        os.utime(os.path.join(root, ".new-busy"), (now - 7200, now - 7200))
        os.utime(os.path.join(root, ".new-busy", "source"), (now - 60, now - 60))
        library.sweep(now)
        left = {n for n in made if os.path.exists(made[n])}
        self.assertEqual(left, {".new-young", "hook/.slice-young", ".other", "hook/source"})
        self.assertTrue(os.path.exists(os.path.join(root, ".new-busy")))
        self.assertEqual(library.find("hook").id, p.id)


if __name__ == "__main__":
    unittest.main()
