#!/usr/bin/env python3
"""addbooks.py: files dropped on Reader copied into the library: EPUBs and PDFs only, a folder's with its subfolders
under its own name, a name the library has gets " 2", a file it has byte for byte is skipped, the originals stay, and a
folder holding the library doesn't take in its own copies. On a throwaway home."""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="reader-addbooks-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import addbooks  # noqa: E402
import books  # noqa: E402

LIBRARY = os.path.join(HOME, "Documents", "Books")


def tearDownModule():
    shutil.rmtree(HOME, ignore_errors=True)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def listing(root):
    return sorted(os.path.relpath(os.path.join(d, n), root) for d, _, fs in os.walk(root) for n in fs)


class AddBooks(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(os.path.join(HOME, "Documents"), ignore_errors=True)
        self.src = tempfile.mkdtemp(dir=HOME)

    def tearDown(self):
        shutil.rmtree(self.src, ignore_errors=True)

    def test_folder_with_subfolders_only_books(self):
        top = os.path.join(self.src, "Shelf")
        write(top + "/a.epub", b"epub a")
        write(top + "/notes.txt", b"not a book")
        write(top + "/.hidden.epub", b"hidden")
        write(top + "/Magazines/b.PDF", b"pdf b")
        write(top + "/.git/c.pdf", b"hidden folder")
        d = addbooks.add([top])
        self.assertEqual(listing(LIBRARY), ["Shelf/Magazines/b.PDF", "Shelf/a.epub"])
        self.assertEqual(len(d["added"]), 2)
        self.assertEqual(d["ignored"], 1)
        self.assertEqual(d["same"], [])
        # the originals stay
        self.assertTrue(os.path.exists(top + "/a.epub") and os.path.exists(top + "/Magazines/b.PDF"))
        # the ids are the library's own, so the window can open what it gets
        self.assertEqual(d["added"][0]["id"], books.book_id(os.path.join(LIBRARY, "Shelf", "a.epub")))

    def test_name_taken_gets_a_number(self):
        write(LIBRARY + "/Book.epub", b"one")
        write(LIBRARY + "/Book 2.epub", b"two")
        d = addbooks.add([write(self.src + "/Book.epub", b"three")])
        self.assertEqual(os.path.basename(d["added"][0]["path"]), "Book 3.epub")
        with open(LIBRARY + "/Book.epub", "rb") as f:
            self.assertEqual(f.read(), b"one")      # never written over

    def test_identical_file_skipped(self):
        have = write(LIBRARY + "/Old name.pdf", b"the same bytes")
        d = addbooks.add([write(self.src + "/New name.pdf", b"the same bytes")])
        self.assertEqual(d["added"], [])
        self.assertEqual(d["same"], [{"id": books.book_id(have), "path": have, "name": "New name.pdf"}])
        self.assertEqual(listing(LIBRARY), ["Old name.pdf"])

    def test_same_drop_twice_adds_once(self):
        f = write(self.src + "/x.epub", b"x")
        addbooks.add([f])
        d = addbooks.add([f])
        self.assertEqual((len(d["added"]), len(d["same"])), (0, 1))
        self.assertEqual(listing(LIBRARY), ["x.epub"])

    def test_two_identical_in_one_drop(self):
        d = addbooks.add([write(self.src + "/a.epub", b"same"), write(self.src + "/b.epub", b"same")])
        self.assertEqual((len(d["added"]), len(d["same"])), (1, 1))

    def test_other_files_and_missing_ignored(self):
        d = addbooks.add([write(self.src + "/song.mp3", b"m"), self.src + "/gone.epub"])
        self.assertEqual((d["added"], d["ignored"]), ([], 2))
        self.assertFalse(os.path.exists(LIBRARY))

    def test_folder_holding_the_library(self):
        write(LIBRARY + "/in.epub", b"in")
        docs = os.path.join(HOME, "Documents")
        write(docs + "/Papers/p.pdf", b"paper")
        d = addbooks.add([docs])
        self.assertEqual(listing(LIBRARY), ["Documents/Papers/p.pdf", "in.epub"])
        self.assertEqual(len(d["added"]), 1)

    def test_hidden_folder_named_plainly(self):
        write(self.src + "/.mybooks/a.epub", b"a")
        addbooks.add([self.src + "/.mybooks"])
        self.assertEqual(listing(LIBRARY), ["mybooks/a.epub"])
        d = addbooks.add([self.src + "/.mybooks"])     # seen as the same the next time
        self.assertEqual((len(d["added"]), len(d["same"])), (0, 1))

    def test_name_taken_meanwhile_not_written_over(self):
        # Another writer takes the free name while the copy runs: the link fails and the next number is taken
        real = addbooks.free_name
        calls = []

        def racing(path):
            got = real(path)
            if not calls:
                write(got, b"the other writer's")
            calls.append(got)
            return got
        addbooks.free_name = racing
        try:
            d = addbooks.add([write(self.src + "/X.pdf", b"mine")])
        finally:
            addbooks.free_name = real
        with open(LIBRARY + "/X.pdf", "rb") as f:
            self.assertEqual(f.read(), b"the other writer's")
        self.assertEqual(os.path.basename(d["added"][0]["path"]), "X 2.pdf")

    def test_no_partial_file_left(self):
        write(self.src + "/a.epub", b"a")
        addbooks.add([self.src + "/a.epub"])
        self.assertEqual(os.listdir(LIBRARY), ["a.epub"])


if __name__ == "__main__":
    unittest.main()
