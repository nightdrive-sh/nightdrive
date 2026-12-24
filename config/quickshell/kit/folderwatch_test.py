"""folderwatch.py: a tree followed as its folders come, go and move, no event of its own making, and a root made later."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import folderwatch  # noqa: E402


class Below(folderwatch.Tree):
    def folders(self):
        for d, _, _ in os.walk(self.root):
            yield d


class TreeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.join(tmp.name, "a/b")

    def tree(self, kind=Below):
        w = kind(self.root)
        self.addCleanup(os.close, w.fd)
        return w

    def names(self, w):
        return {name for _, name, _ in w.events(0)}

    def watched(self, w):
        return {os.path.relpath(p, self.root) for p in w.dirs.values()}

    def touch(self, *rel):
        with open(os.path.join(self.root, *rel), "w"):
            pass

    def test_folders_that_come_go_and_move(self):
        os.makedirs(os.path.join(self.root, "x/y"))
        w = self.tree()
        self.assertTrue(w.setup())
        self.assertEqual(self.watched(w), {".", "x", "x/y"})
        os.rename(os.path.join(self.root, "x"), os.path.join(self.root, "z"))
        self.assertEqual(self.names(w), {"x", "z", ""})
        w.setup()
        self.assertEqual(self.watched(w), {".", "z", "z/y"})
        self.touch("z/y", "file")
        self.assertIn((os.path.join(self.root, "z/y"), "file"), {(p, n) for p, n, _ in w.events(0)})
        # Moved out of the tree: followed no more
        os.rename(os.path.join(self.root, "z"), self.root + "-out")
        w.events(0)
        w.setup()
        self.assertEqual(self.watched(w), {"."})
        with open(self.root + "-out/file", "w"):
            pass
        self.assertTrue(all(mask & folderwatch.IGNORED for _, _, mask in w.events(0)))

    def test_setup_again_makes_no_events(self):
        """One that did would set off the setup after it, without end"""
        os.makedirs(os.path.join(self.root, "x"))
        w = self.tree()
        w.setup()
        w.setup()
        self.assertEqual(w.events(0), [])

    def test_a_folder_is_watched_before_it_is_read(self):
        os.makedirs(self.root)
        seen = []

        class Named(folderwatch.Tree):
            def folders(self):
                yield self.root
                seen.extend(self.dirs.values())
        self.tree(Named).setup()
        self.assertEqual(seen, [self.root])

    def test_a_root_made_later(self):
        w = self.tree(folderwatch.Tree)
        self.assertFalse(w.setup())
        self.assertEqual(w.toward, "a")
        os.makedirs(self.root)
        self.assertEqual(self.names(w), {"a"})
        self.assertTrue(w.setup())
        self.assertEqual(self.watched(w), {"."})
        w.events(0)
        self.touch("file")
        self.assertEqual(self.names(w), {"file"})

    def test_none_to_be_had(self):
        with mock.patch.object(folderwatch, "libc") as libc:
            libc.inotify_init1.return_value = -1
            self.assertRaises(OSError, folderwatch.instance)

    def test_a_name_that_isnt_utf8(self):
        os.makedirs(self.root)
        fd = folderwatch.instance()
        self.addCleanup(os.close, fd)
        wd = folderwatch.add(fd, os.fsencode(self.root), folderwatch.CREATE)
        with open(os.fsencode(self.root) + b"/caf\xe9", "w"):
            pass
        self.assertEqual(folderwatch.read(fd, 1), [(wd, b"caf\xe9", folderwatch.CREATE, 0)])
        self.assertEqual(folderwatch.read(fd, 0), [])


if __name__ == "__main__":
    unittest.main()
