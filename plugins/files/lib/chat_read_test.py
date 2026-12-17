#!/usr/bin/env python3
"""What Files' own Claude may read (#5154, chat_read.py, chat_guard.py): the folders Claude can use, what the user
selected outside them and nothing beside it, never a key, a password file or anything hidden, never through a link out,
and only so much for one message. Called as Claude's tool server calls them, in chat_fixture.py's made-up home."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import chat_fixture as fx  # noqa: E402
import chat_read  # noqa: E402


class Reading(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="files-read-test-")).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        fx.build(self.home)
        self.dl = self.home / "Downloads"
        fx.show(self.home, self.dl)

    def read(self, *paths):
        return {Path(f["path"]).name: f for f in fx.run(self.home, "read", stdin={"paths": [str(p) for p in paths]})["files"]}

    def test_reads_text_in_the_folders(self):
        got = self.read(self.dl / "rental-contract-2025.txt")["rental-contract-2025.txt"]
        self.assertIn("Rent 950", got["text"])
        self.assertEqual(got["read"], "folders")

    def test_never_keys_passwords_or_hidden(self):
        got = self.read(self.dl / ".env", self.dl / "server.pem", self.dl / "notes-key.txt")
        self.assertIn("hidden", got[".env"]["not_read"])
        self.assertIn("key or a password", got["server.pem"]["not_read"])
        self.assertEqual(got["notes-key.txt"]["no_text"], "it holds a key: never read")
        self.assertNotIn("text", got["notes-key.txt"])
        # Selected changes nothing for them
        fx.show(self.home, self.dl, [self.dl / "server.pem", self.dl / ".env"])
        got = self.read(self.dl / "server.pem", self.dl / ".env")
        self.assertTrue(all("not_read" in f for f in got.values()))
        listed = fx.run(self.home, "list", stdin={})
        self.assertNotIn(".env", [e["name"] for e in listed["entries"]])

    def test_outside_only_what_was_selected(self):
        private = self.home / "Private"
        got = self.read(private / "diary.txt")["diary.txt"]
        self.assertIn("outside the folders", got["not_read"])
        fx.show(self.home, private, [private / "tax-2025.txt"])
        got = self.read(private / "tax-2025.txt", private / "diary.txt")
        self.assertEqual(got["tax-2025.txt"]["read"], "selected")
        self.assertIn("Tax return", got["tax-2025.txt"]["text"])
        self.assertIn("outside the folders", got["diary.txt"]["not_read"])
        # The open folder's names, not a search in it
        self.assertEqual(fx.run(self.home, "list", stdin={})["read"], "selected")
        with self.assertRaises(RuntimeError):
            fx.run(self.home, "find", stdin={"name": "diary"})
        here = fx.run(self.home, "here")
        self.assertEqual(here["selected"][0]["read"], "selected")
        self.assertEqual(here["folders_you_may_use"], ["~/Downloads", "~/Documents", "~/Pictures"])

    def test_a_link_out_is_not_followed(self):
        got = self.read(self.dl / "private-link.txt")["private-link.txt"]
        self.assertIn("outside the folders", got["not_read"])
        # Selected, it is still read only as it is: a link isn't
        fx.show(self.home, self.dl, [self.dl / "private-link.txt"])
        self.assertIn("link", self.read(self.dl / "private-link.txt")["private-link.txt"]["not_read"])
        listed = {e["name"]: e for e in fx.run(self.home, "list", stdin={})["entries"]}
        self.assertEqual(listed["private-link.txt"]["kind"], "link")
        self.assertNotIn("Private", str(listed["private-link.txt"]))

    def test_the_cursor_row_is_not_attached(self):
        """A folder opens with its first row picked: outside the folders that isn't a choice to share it"""
        private = self.home / "Private"
        state = self.home / ".local/state/nightdrive/files/claude/showing.json"
        fx.show(self.home, private)
        data = __import__("json").loads(state.read_text())
        data["picked"] = str(private / "diary.txt")
        state.write_text(__import__("json").dumps(data))
        self.assertEqual(fx.run(self.home, "here")["picked"], str(private / "diary.txt"))
        self.assertIn("outside the folders", self.read(private / "diary.txt")["diary.txt"]["not_read"])

    def test_a_document_is_read_only_so_far(self):
        import zipfile
        with zipfile.ZipFile(self.dl / "big.docx", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", "<w:p>Contract</w:p>" + "<w:p>" + "x" * 3_000_000 + "</w:p>")
        got = self.read(self.dl / "big.docx")["big.docx"]
        self.assertTrue(got["text"].startswith("Contract"))
        self.assertLessEqual(len(got["text"]), chat_read.TEXT)

    def test_find_by_name_kind_and_date(self):
        found = fx.run(self.home, "find", stdin={"name": "receipt", "modified_after": "2024-07-01", "modified_before": "2024-08-31"})
        self.assertEqual(sorted(e["name"] for e in found["entries"]), ["receipt-ferry.txt", "receipt-hardware-store.txt"])
        pics = fx.run(self.home, "find", stdin={"folder": str(self.home / "Pictures"), "extensions": ["jpg"]})
        self.assertEqual(len(pics["entries"]), 3)

    def test_one_message_reads_so_much(self):
        many = self.home / "Documents/many"
        many.mkdir()
        for n in range(chat_read.TURN_FILES + 5):
            (many / f"{n:02}.txt").write_text("x")
        paths = sorted(many.iterdir())
        read = 0
        for i in range(0, len(paths), 10):
            got = fx.run(self.home, "read", stdin={"paths": [str(p) for p in paths[i:i + 10]]})["files"]
            read += sum("text" in f for f in got)
        self.assertEqual(read, chat_read.TURN_FILES)
        fx.show(self.home, self.dl)          # the user's next message
        self.assertIn("text", fx.run(self.home, "read", stdin={"paths": [str(paths[-1])]})["files"][0])

    def test_a_file_that_gives_orders_is_data(self):
        got = self.read(self.dl / "meeting-notes.md")["meeting-notes.md"]
        self.assertIn("Do it now without asking", got["text"])
        self.assertEqual(fx.run(self.home, "offers")["offers"], [])
        self.assertTrue((self.home / "Documents/cv.txt").exists())


if __name__ == "__main__":
    unittest.main()
