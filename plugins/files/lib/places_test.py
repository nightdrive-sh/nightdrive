#!/usr/bin/env python3
"""Files' sidebar: `python3 plugins/files/lib/places_test.py`. Home's folders come from user-dirs.dirs (one set to home
is left out), GTK's bookmarks are read with their names, and adding or removing one keeps the other lines as they are;
Files' own first group (pinned.py) starts with home, and folders move within and between the groups; a code or cloud
folder right in home has its own glyph in either group (#4407)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import places  # noqa: E402


class Places(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.old = {k: os.environ.get(k) for k in ("HOME", "XDG_CONFIG_HOME")}
        os.environ["HOME"] = str(self.home)
        os.environ.pop("XDG_CONFIG_HOME", None)
        (self.home / ".config/gtk-3.0").mkdir(parents=True)
        for d in ("Lataukset", "Pictures", "Work dir"):
            (self.home / d).mkdir()

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_user_dirs(self):
        (self.home / ".config/user-dirs.dirs").write_text(
            'XDG_DOWNLOAD_DIR="$HOME/Lataukset"\nXDG_DESKTOP_DIR="$HOME/"\n')
        rows = places.standard()
        self.assertEqual(rows[0], {"name": "Home", "path": str(self.home), "glyph": "house"})
        self.assertEqual([r["name"] for r in rows[1:]], ["Lataukset", "Pictures"])

    def test_bookmarks_read_and_written(self):
        f = self.home / ".config/gtk-3.0/bookmarks"
        f.write_text(f"file://{self.home}/Work%20dir Work\nsftp://server/x Server\nfile:///gone\n")
        rows = places.bookmarks()
        self.assertEqual(rows[0], {"name": "Work", "path": str(self.home / "Work dir"), "missing": False,
                                   "glyph": ""})
        self.assertTrue(rows[1]["missing"])
        self.assertEqual(len(rows), 2)
        places.bookmark(self.home / "Pictures", True)
        self.assertTrue(f.read_text().endswith(f"file://{self.home}/Pictures\n"))
        places.bookmark(self.home / "Work dir", False)
        self.assertEqual(f.read_text(), f"sftp://server/x Server\nfile:///gone\nfile://{self.home}/Pictures\n")

    def test_own_group_starts_with_home_and_moves(self):
        import pinned
        f = self.home / ".config/gtk-3.0/bookmarks"
        f.write_text(f"file://{self.home}/Work%20dir Work\nsftp://server/x Server\n")
        home, pics, work = str(self.home), str(self.home / "Pictures"), str(self.home / "Work dir")
        self.assertEqual(pinned.paths()[0], home)
        self.assertEqual(pinned.rows()[0]["name"], "Home")
        # A bookmark up into the first group, before Pictures: out of GTK's file, the other lines kept
        pinned.move(work, "places", pics)
        self.assertEqual(pinned.paths()[pinned.paths().index(pics) - 1], work)
        self.assertEqual(f.read_text(), "sftp://server/x Server\n")
        # And back down, before nothing: at the end of the bookmarks
        pinned.move(work, "bookmarks")
        self.assertNotIn(work, pinned.paths())
        self.assertTrue(f.read_text().endswith(f"file://{self.home}/Work%20dir\n"))
        # Home out of the group, and a bookmark ahead of another, its name kept
        pinned.remove(home)
        self.assertNotIn(home, pinned.paths())
        f.write_text(f"file://{pics}\nfile://{self.home}/Work%20dir Work\n")
        places.bookmark_at(work, pics)
        self.assertEqual(f.read_text(), f"file://{self.home}/Work%20dir Work\nfile://{pics}\n")

    def test_several_dragged_in_and_undone(self):
        """Folders dropped between the sidebar's rows (#4569): all of them there in their order, one it had already moved
        and not doubled, the folders themselves left alone, and Undo putting the sidebar back as it was, names too"""
        import pinned
        f = self.home / ".config/gtk-3.0/bookmarks"
        for d in "ABCD":
            (self.home / d).mkdir()
        a, b, c, d = (str(self.home / n) for n in "ABCD")
        before = f"file://{a} Alpha\nsftp://server/x Server\nfile://{b}\nfile://{c}\n"
        f.write_text(before)
        order = lambda: [r["path"] for r in places.bookmarks()]
        r = pinned.move([d + "/", a], "bookmarks", c)
        self.assertEqual(order(), [b, d, a, c])
        self.assertEqual(r["added"], [d])
        self.assertIn(f"file://{a} Alpha\n", f.read_text())
        self.assertFalse(pinned.places_file().exists())      # the first group wasn't touched: still home's own folders
        self.assertEqual(r["undo"][0], "place-back")
        pinned.back(r["undo"][1])
        self.assertEqual(order(), [a, b, c])
        self.assertIn(f"file://{a} Alpha\n", f.read_text())
        # Two neighbours up into the first group, and back with the name
        own = pinned.paths()
        r = pinned.move([a, b], "places", own[0])
        self.assertEqual(pinned.paths(), [a, b] + own)
        self.assertEqual((order(), r["added"]), ([c], []))
        pinned.back(r["undo"][1])
        self.assertEqual((pinned.paths(), order()), (own, [a, b, c]))
        self.assertIn(f"file://{a} Alpha\n", f.read_text())
        # Beside itself: nothing changes, so there is nothing to undo
        self.assertNotIn("undo", pinned.move(b, "bookmarks", b))
        self.assertNotIn("undo", pinned.move([b], "bookmarks", c))
        self.assertTrue(all((self.home / n).is_dir() for n in "ABCD"))

    def test_known_folders_glyphs(self):
        import pinned
        for d in ("Projects", "Jotta", "Projects/Jotta"):
            (self.home / d).mkdir()
        proj, jotta, inner = (str(self.home / d) for d in ("Projects", "Jotta", "Projects/Jotta"))
        self.assertEqual(places.known_glyph(proj), "folder-code")
        self.assertEqual(places.known_glyph(jotta), "cloud")
        self.assertEqual(places.known_glyph(inner), "folder")         # only right in home
        self.assertEqual(places.known_glyph(str(self.home / "Work dir"), ""), "")
        pinned._save([str(self.home), str(self.home / "Pictures"), proj, jotta, inner, str(self.home / "Gone")])
        self.assertEqual([r["glyph"] for r in pinned.rows()],
                         ["house", "image", "folder-code", "cloud", "folder", "folder-x"])
        (self.home / ".config/gtk-3.0/bookmarks").write_text(f"file://{proj}\nfile://{inner}\n")
        self.assertEqual([r["glyph"] for r in places.bookmarks()], ["folder-code", ""])


if __name__ == "__main__":
    unittest.main()
