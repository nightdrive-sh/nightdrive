#!/usr/bin/env python3
"""Claude's append and its undo, and listings while files go (#4784): `.github/ci/check.py --test
plugins/notes/lib/append_test.py`. unappend takes the text off only while the note is byte for byte as append left it:
an edit of the same length is the user's. A note that goes between the walk and its read is left out of list, search
and find, not a traceback."""

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

# notes.py sends its changes as signals (signal_emit.py): to a runtime dir of the tests' own, never the user's bus
RUN = tempfile.mkdtemp(prefix="nrun", dir="/tmp")
os.environ["XDG_RUNTIME_DIR"] = RUN
atexit.register(shutil.rmtree, RUN, True)
NOTES = tempfile.mkdtemp(prefix="notes")
atexit.register(shutil.rmtree, NOTES, True)
os.environ["NOTES_DIR"] = NOTES

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import notes  # noqa: E402
import store  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        for p in Path(NOTES).iterdir():
            shutil.rmtree(p) if p.is_dir() else p.unlink()

    def run_notes(self, *args, text=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("NIGHTDRIVE_MCP")}
        return subprocess.run([sys.executable, str(HERE / "notes.py"), *args], env=env, input=text,
                              capture_output=True, text=True, timeout=30)


class Unappend(Base):
    def append(self, name, text):
        out = self.run_notes("append", "--json", name, text=text)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def unappend(self, added, *extra):
        return self.run_notes("unappend", "--expect", added["md5"], added["id"], str(added["size_before"]),
                              str(added["size_after"]), *extra)

    def test_takes_off_what_it_added(self):
        note = Path(NOTES, "Shop.md")
        note.write_text("# Shop\n\n- bread")
        added = self.append("Shop.md", "- milk")
        self.assertEqual(note.read_text(), "# Shop\n\n- bread\n- milk\n")
        out = self.unappend(added)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(note.read_text(), "# Shop\n\n- bread")      # the newline append put before it too

    def test_an_edit_of_the_same_size_is_kept(self):
        note = Path(NOTES, "Shop.md")
        note.write_text("# Shop\n\n")
        added = self.append("Shop.md", "- milk")
        self.assertEqual((added["size_before"], added["size_after"]), (8, 15))
        note.write_text("# Shop\n\n- eggs\n")           # the user's, the same length
        out = self.unappend(added)
        self.assertEqual(out.returncode, 1)
        self.assertEqual(note.read_text(), "# Shop\n\n- eggs\n")

    def test_no_md5_or_sizes_backwards_change_nothing(self):
        note = Path(NOTES, "Shop.md")
        note.write_text("# Shop\n")
        added = self.append("Shop.md", "- milk")
        old = note.read_bytes()
        self.assertEqual(self.run_notes("unappend", "Shop.md", str(added["size_before"]),
                                        str(added["size_after"])).returncode, 1)
        backwards = dict(added, size_before=added["size_after"] + 5)
        self.assertEqual(self.unappend(backwards).returncode, 1)
        self.assertEqual(note.read_bytes(), old)       # no NUL padding

    def test_byte_for_byte(self):
        note = Path(NOTES, "Raw.md")
        note.write_bytes(b"# Raw \xff\n")
        added = self.append("Raw.md", "more")
        note.write_bytes(note.read_bytes().replace(b"\xff", b"\xfe"))     # decoded, both would be U+FFFD
        self.assertEqual(self.unappend(added).returncode, 1)
        self.assertEqual(note.read_bytes(), b"# Raw \xfe\nmore\n")

    def test_a_note_with_spaces(self):
        note = Path(NOTES, "Work plan.md")
        note.write_text("# Work plan\n")
        out = self.unappend(self.append("Work plan.md", "next"))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(note.read_text(), "# Work plan\n")


class Vanishing(Base):
    """A file unlinked between the walk and its read (refile's link-then-unlink, the Hub's sync, Files)."""

    def setUp(self):
        super().setUp()
        Path(NOTES, "Keep.md").write_text("# Keep\n\nmilk\n")
        self.gone = Path(NOTES, "Gone.md")
        self.gone.write_text("# Gone\n\nmilk\n")
        os.utime(self.gone, (2e9, 2e9))      # newest, so it is read before Keep.md

    def test_gone_before_its_read(self):
        read = store.read_text

        def unlink_first(path):
            if path == self.gone and path.exists():
                path.unlink()
            return read(path)

        for call in (lambda: notes.list_notes(0), lambda: notes.search("milk", 50)):
            self.gone.write_text("# Gone\n\nmilk\n")
            with self.subTest(call=call), unittest.mock.patch.object(store, "read_text", unlink_first):
                self.assertEqual([n["id"] for n in call()["notes"]], ["Keep.md"])

    def test_gone_before_its_stat(self):
        walk = os.walk

        def walk_then_unlink(*a, **k):
            for entry in walk(*a, **k):
                if self.gone.exists():      # listed by the walk, gone before all_paths stats it
                    self.gone.unlink()
                yield entry

        with unittest.mock.patch.object(os, "walk", walk_then_unlink):
            self.assertEqual([p.name for p in store.all_paths()], ["Keep.md"])

    def test_find_by_title_skips_it(self):
        title_of = store.title_of

        def unlink_first(path, text=None):
            if path == self.gone and path.exists():
                path.unlink()
            return title_of(path, text)

        with unittest.mock.patch.object(store, "title_of", unlink_first):
            self.assertEqual(store.find("Keep").name, "Keep.md")


if __name__ == "__main__":
    unittest.main()
