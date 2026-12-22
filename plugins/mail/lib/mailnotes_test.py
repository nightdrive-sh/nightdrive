#!/usr/bin/env python3
"""Your own notes on messages (mailnotes.py, #5670), on a throwaway notmuch database: written, edited, deleted and
brought back, found by message and thread, kept when the message moves, and what must not reach the disk.
Run with `.github/ci/check.py --test plugins/mail/lib/mailnotes_test.py`."""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ODD = 'x"or*(tag:inbox)@example.com'      # a stranger's Message-ID may hold anything


@unittest.skipUnless(shutil.which("notmuch"), "needs notmuch")
class Notes(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.mail = self.tmp / "Mail"
        for f in ("INBOX", "Archive", "Drafts"):
            for sub in ("cur", "new", "tmp"):
                (self.mail / "me" / f / sub).mkdir(parents=True)
        (self.tmp / "config").write_text(f"[database]\npath={self.mail}\n[new]\ntags=inbox\n")
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.tmp), "NOTMUCH_CONFIG": str(self.tmp / "config"),
                    "LANG": "C.UTF-8"}
        self.notmuch("new", "--quiet")
        self.insert("a@example.com", 10)
        self.insert("b@example.com", 11, "In-Reply-To: <a@example.com>\n")
        self.insert("other@example.com", 12)

    def notmuch(self, *args, data=None):
        return subprocess.run(["notmuch", *args], env=self.env, check=True, capture_output=True, input=data).stdout.decode()

    def insert(self, mid, hour, head="", folder="INBOX", *tags):
        text = (f"From: Anna <anna@example.com>\nTo: me@example.org\nSubject: Invoice\nMessage-ID: <{mid}>\n{head}"
                f"Date: Mon, 07 Dec 2026 {hour}:00:00 +0200\n\nHello\n")
        self.notmuch("insert", f"--folder=me/{folder}", *tags, data=text.encode())

    def run_it(self, *args, data=None):
        return subprocess.run([sys.executable, HERE / "mailnotes.py", *args], env=self.env, capture_output=True, text=True, input=data)

    def ok(self, *args, data=None):
        r = self.run_it(args[0], "--json", *args[1:], data=data)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def fails(self, *args, data=None):
        r = self.run_it(args[0], "--json", *args[1:], data=data)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        return json.loads(r.stdout)["error"]

    def texts(self, *args):
        return [n["text"] for n in self.ok("list", *args)["notes"]]

    @property
    def folder(self):
        return self.tmp / ".local/share/nightdrive/mail-notes"

    def test_add_list_edit_delete_restore(self):
        self.assertEqual(self.texts(), [])
        n = self.ok("add", "a@example.com", "Paid 22.12.")
        self.assertEqual((n["message"], n["text"], n["created"]), ("a@example.com", "Paid 22.12.", n["updated"]))
        e = self.ok("edit", n["id"], "-", data="Paid 23.12.\nby card\n")
        self.assertEqual((e["id"], e["text"], e["created"]), (n["id"], "Paid 23.12.\nby card", n["created"]))
        gone = self.ok("delete", n["id"])
        self.assertEqual((gone, self.texts()), (e, []))
        self.assertIn("isn't there", self.fails("delete", n["id"]))
        self.assertIn("isn't there", self.fails("edit", n["id"], "x"))
        self.assertEqual(self.ok("restore", data=json.dumps(gone)), e)
        self.assertIn("already", self.fails("restore", data=json.dumps(gone)))
        self.assertEqual(self.ok("list")["notes"], [e])

    def test_change_only_what_was_seen(self):
        n = self.ok("add", "a@example.com", "one")
        ask = lambda **k: json.dumps({"note": n["id"], **k})  # noqa: E731
        self.assertEqual(self.ok("change", data=ask(was="one", text="two"))["id"], n["id"])
        self.assertIn("changed elsewhere", self.fails("change", data=ask(was="one", text="three")))
        self.assertIn("changed elsewhere", self.fails("change", data=ask(was="one", text=None)))
        self.assertEqual(self.texts(), ["two"])
        beside = self.ok("change", data=ask(was="one", text="three", message="a@example.com"))
        self.assertNotEqual(beside["id"], n["id"])
        self.assertEqual(sorted(self.texts()), ["three", "two"])
        self.ok("change", data=ask(was="two", text=None))
        self.assertEqual(self.ok("change", data=ask(was="two", text="four", message="a@example.com"))["text"], "four")
        self.assertIn("isn't there", self.fails("change", data=ask(was="two", text="four")))
        self.assertIn("change takes", self.fails("change", data="[]"))

    def test_by_message_and_thread(self):
        self.ok("add", "a@example.com", "on a")
        thread = self.notmuch("search", "--output=threads", "id:a@example.com").strip()
        self.assertEqual(self.ok("add", thread, "on the newest")["message"], "b@example.com")
        self.ok("add", "other@example.com", "elsewhere")
        self.assertEqual(sorted(self.texts(thread)), ["on a", "on the newest"])
        self.assertEqual(self.texts("a@example.com"), ["on a"])
        self.assertEqual(len(self.texts()), 3)

    def test_stays_with_a_moved_message(self):
        self.ok("add", "a@example.com", "stays")
        for p in (self.mail / "me/INBOX").glob("[cn]*/*"):
            shutil.move(p, self.mail / "me/Archive/cur" / p.name)
        self.notmuch("new", "--quiet")
        self.assertIn("/Archive/", self.notmuch("search", "--output=files", "id:a@example.com"))
        self.assertEqual(self.texts("a@example.com"), ["stays"])

    def test_the_message_must_be_one(self):
        self.assertIn("No message", self.fails("add", "none@example.com", "x"))
        self.assertIn("No message", self.fails("add", "tag:inbox", "x"))
        self.assertFalse(self.folder.exists())
        self.insert("draft@example.com", 13, "", "Drafts", "+draft")
        self.assertIn("draft", self.fails("add", "draft@example.com", "x"))

    def test_odd_message_id(self):
        self.insert(ODD, 14)
        mid = next(m for m in json.loads(self.notmuch("search", "--output=messages", "--format=json", "*")) if '"' in m)
        self.assertEqual(self.ok("add", "--", mid, "odd")["message"], mid)
        self.assertEqual(self.texts("--", mid), ["odd"])

    def test_text(self):
        self.assertIn("needs a text", self.fails("add", "a@example.com", " \n "))
        self.assertIn("at most", self.fails("add", "a@example.com", "-", data="x" * 10_001))
        self.assertEqual(self.ok("add", "a@example.com", "-", data="\r\nä\x00\x1b[31m\r\nb\t€ \n")["text"], "ä[31m\nb\t€")

    def test_no_path_from_an_id(self):
        victim = self.tmp / ".local/share/nightdrive/victim.json"
        self.ok("add", "a@example.com", "x")
        victim.write_text("{}")
        for bad in ("../victim", "victim", "", "20261222-120000-0000000g"):
            self.assertIn("isn't a note's id", self.fails("delete", "--", bad))
        self.assertIn("isn't a note", self.fails("restore", data=json.dumps({"id": "../victim", "message": "a", "text": "b",
                                                                            "created": "2026-12-22T12:00:00+02:00",
                                                                            "updated": "2026-12-22T12:00:00+02:00"})))
        self.assertEqual(victim.read_text(), "{}")

    def test_files(self):
        """One private file a note, a newer version's field kept, and a broken file neither shown nor touched."""
        n = self.ok("add", "a@example.com", "x")
        path = self.folder / f"{n['id']}.json"
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.folder.stat().st_mode), 0o700)
        path.write_text(json.dumps({**n, "pinned": True}))
        self.assertTrue(self.ok("edit", n["id"], "y")["pinned"])
        broken = self.folder / "20261222-120000-00000000.json"
        broken.write_text('{"id": "2026')
        (self.folder / "20261222-120000-00000001.json").write_text(path.read_text())     # another note's id in it
        self.assertEqual(self.texts(), ["y"])
        self.assertIn("can't be read", self.fails("edit", broken.stem, "z"))
        self.assertEqual(broken.read_text(), '{"id": "2026')
        self.assertEqual([p.name for p in self.folder.iterdir() if p.name.endswith(".tmp")], [])

    def test_terminal(self):
        r = self.run_it("add", "a@example.com", "Paid\nall")
        self.assertRegex(r.stdout, r"^\d{8}-\d{6}-[0-9a-f]{8}  \d{4}-\d\d-\d\d \d\d:\d\d  a@example.com\n  Paid\n  all\n$")
        r = self.run_it("add", "none@example.com", "x")
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertIn("No message", r.stderr)


if __name__ == "__main__":
    unittest.main()
