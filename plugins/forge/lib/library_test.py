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

        def made(name, age, inner="source/a.stl"):
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(os.path.join(path, inner)), exist_ok=True)
            open(os.path.join(path, inner), "w").close()
            for top, dirs, files in os.walk(path):
                for n in dirs + files + [""]:
                    os.utime(os.path.join(top, n), (now - age, now - age))
            return path
        gone = [made(".new-abc_1234", 7200), made("hook/.slice-abcd1234", 7200, "a.gcode")]
        kept = [made(".new-young123", 60), made("hook/.slice-young123", 60, "a.gcode"),
                # Not tempfile's, or not an add's: the library may be a folder of the user's where another keeps its own
                made(".new-thing", 7200), made(".new-abcd1234", 7200, "other/a"), made("hook/.slice-mine", 7200, "a"),
                # Old but for a file deep in it written a minute ago: an add copying a big zip
                made(".new-busy1234", 7200, "source/deep/a.stl")]
        os.utime(os.path.join(kept[-1], "source/deep/a.stl"), (now - 60, now - 60))
        library.sweep(now)
        self.assertEqual([os.path.exists(x) for x in gone + kept], [False] * len(gone) + [True] * len(kept))
        self.assertEqual(library.find("hook").id, p.id)

if __name__ == "__main__":
    unittest.main()
