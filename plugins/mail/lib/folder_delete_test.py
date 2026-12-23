#!/usr/bin/env python3
"""Deleting one of your own folders loses no mail (#4713): `.github/ci/check.py --test
plugins/mail/lib/folder_delete_test.py`. The throwaway notmuch database and account of sorting_test.py, a stand-in IMAP
server (fakeimap.py) and a stand-in mbsync on PATH that brings what the server got since the last sync. Mail fetched
but not indexed, and mail the server got meanwhile, come back to the inbox; a folder the server holds more in, or with
folders inside it, isn't deleted; a name with ä and ö reaches the server as modified UTF-7."""

import os
import sys
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fakeimap  # noqa: E402
import folder_delete  # noqa: E402
import sorting_test  # noqa: E402

LOYDOT = "L&APY-yd&APY-t"      # Löydöt in IMAP's modified UTF-7


@unittest.skipUnless(sorting_test.shutil.which("notmuch"), "needs notmuch")
class FolderDelete(unittest.TestCase):
    S = sorting_test.Sorting
    deliver, notmuch, run_lib, folder_of, tags = S.deliver, S.notmuch, S.run_lib, S.folder_of, S.tags
    many, count = S.many, S.count

    def setUp(self):
        sorting_test.Sorting.setUp(self)
        self.server = fakeimap.FakeImap({"INBOX": []})
        self.addCleanup(self.server.close)
        rc = self.dir / "config" / "isyncrc"
        rc.write_text(rc.read_text().replace("Port 1\n", f"Port {self.server.port}\n"))
        # mbsync: logs its words, and brings each file under pending/<folder>/ into that folder (the server's news)
        fake = self.dir / "fakebin"
        (self.dir / "pending").mkdir()
        fake.mkdir()
        (fake / "mbsync").write_text(f"""#!/bin/sh
echo "$@" >> "{self.dir}/mbsync.log"
for f in "{self.dir}"/pending/*/*; do
  [ -e "$f" ] || continue
  d=$(basename "$(dirname "$f")"); mv "$f" "{self.root}/acc/$d/new/"
done
""")
        (fake / "mbsync").chmod(0o755)
        self.env["PATH"] = f"{fake}:{os.environ['PATH']}"
    del S

    def pending(self, folder, mid, subject):
        """A message the server got since the last sync: the next mbsync brings it."""
        d = self.dir / "pending" / folder
        d.mkdir(exist_ok=True)
        (d / f"{mid}.phone").write_text(sorting_test.mail(mid, "Shop <news@shop.fi>", subject))

    def unindexed(self, folder, mid, subject):
        """A message mbsync fetched but notmuch hasn't indexed yet."""
        (self.root / "acc" / folder / "cur" / f"{mid}.late:2,S").write_text(
            sorting_test.mail(mid, "Shop <news@shop.fi>", subject))

    def offers(self, name="Offers", server_name="Offers"):
        """The folder with n1 and n2 sorted into it, and the same on the server."""
        self.run_lib("folders.py", "create", "acc", name)
        self.run_lib("sorting.py", "learn", "acc", name, "n1@shop.fi")
        self.server.boxes[server_name] = ["n1@shop.fi", "n2@shop.fi"]

    def commands(self, cmd):
        return [c[1:] for c in self.server.log if c[0] == cmd]

    def test_nothing_is_lost(self):
        self.offers()
        self.unindexed("Offers", "late@shop.fi", "Late")
        self.pending("Offers", "phone@shop.fi", "From the phone")
        self.server.boxes["Offers"] += ["late@shop.fi", "phone@shop.fi"]
        done = self.run_lib("folders.py", "delete", "acc", "Offers")
        self.assertEqual((done["moved"], done["server"], len(done["rules"])), (4, True, 1))
        for mid in ("n1@shop.fi", "n2@shop.fi", "late@shop.fi", "phone@shop.fi"):
            self.assertEqual(self.folder_of(mid), ["INBOX"], mid)
            self.assertTrue({"inbox", "notified"} <= self.tags(mid), mid)
        # Never seen (it came into new/): still unread in the inbox, as it was in the folder (#4715)
        self.assertIn("unread", self.tags("phone@shop.fi"))
        self.assertIn("acc:Offers", (self.dir / "mbsync.log").read_text())      # synced first, its channel alone
        self.assertEqual(self.commands("DELETE"), [["Offers"]])
        self.assertFalse((self.root / "acc" / "Offers").exists())

    def test_more_than_one_argument_holds(self):
        # 3000 long ids are past what one argument may hold (128 or 512 KiB): it stopped once the files had moved,
        # before they were tagged, so they showed nowhere (#5829)
        n = 3000
        self.offers()
        mids = self.many("Offers", n)
        self.server.boxes["Offers"] += mids
        done = self.run_lib("folders.py", "delete", "acc", "Offers")
        self.assertEqual((done["moved"], done["server"]), (n + 2, True))
        self.assertEqual(self.count("subject:Many and folder:acc/INBOX and tag:inbox and tag:notified"), n)
        self.assertFalse((self.root / "acc" / "Offers").exists())

    def odd(self, name, header):
        """A message with this header in Offers, here and on the server (whose lines end in CRLF)."""
        (self.root / "acc" / "Offers" / "cur" / f"{name}:2,S").write_text(header + "\nHello\n")
        self.server.boxes["Offers"].append(header.replace("\n", "\r\n"))

    def test_ids_notmuch_does_not_keep(self):
        # notmuch names these notmuch-sha1-…, so each counted as not fetched yet and the folder never went (#5835)
        self.offers()
        self.odd("long", f"From: a@b.c\nSubject: Odd\nMessage-ID:\n <{'x' * 300}@b.c>\n")
        self.odd("none", "From: a@b.c\nSubject: Odd one,\n folded\nDate: Thu, 26 Nov 2026 10:00:00 +0200\n")
        self.odd("empty", "From: a@b.c\nSubject: Odd too\nMessage-ID:\n")
        done = self.run_lib("folders.py", "delete", "acc", "Offers")
        self.assertEqual((done["moved"], done["server"]), (5, True))
        self.assertEqual(self.count("subject:Odd and folder:acc/INBOX and tag:inbox"), 3)

    def test_the_server_holds_more_without_an_id(self):
        # One like the one here, and one of its own: neither was fetched
        self.offers()
        header = "From: a@b.c\nSubject: Odd\n"
        self.odd("none", header)
        self.server.boxes["Offers"] += [header.replace("\n", "\r\n"), "From: a@b.c\r\nSubject: Another\r\n"]
        failed = self.run_lib("folders.py", "delete", "acc", "Offers", ok=False)
        self.assertIn("2 messages Mail hasn't fetched", failed["error"])
        self.assertEqual(self.commands("DELETE"), [])

    def test_a_message_with_no_fields(self):
        # Said as "" or NIL instead of a literal, it is still a message
        class Imap:
            def list(self, _, pattern):
                return "OK", [b'(\\HasNoChildren) "/" "Offers"' if "*" not in pattern else None]

            def select(self, *_, **__):
                return "OK", [b"3"]

            def fetch(self, *_):
                return "OK", [b'1 (FLAGS () BODY[HEADER.FIELDS (DATE)] "")', b"2 (FLAGS () BODY[HEADER.FIELDS (DATE)] NIL)",
                              (b"3 (FLAGS () BODY[HEADER.FIELDS (DATE)] {20}", b"Message-ID: <a@b>\r\n\r\n"), b")",
                              b"1 (FLAGS (\\Seen))"]
        self.assertEqual(folder_delete.server_look(Imap(), "Offers"), ([], [(), (), b"a@b"]))
        self.assertEqual(folder_delete.strangers([(), (), b"a@b"], [(), b"a@b"]), 1)
        # Fewer answers than messages: not an empty folder
        Imap.fetch = lambda *_: ("OK", [None])
        with self.assertRaisesRegex(RuntimeError, "only 0 of Offers's 3"):
            folder_delete.server_look(Imap(), "Offers")

    def test_the_same_id_twice(self):
        # Another message with a fetched one's Message-ID, not fetched itself, isn't taken for it
        self.offers()
        self.server.boxes["Offers"].append("n1@shop.fi")
        failed = self.run_lib("folders.py", "delete", "acc", "Offers", ok=False)
        self.assertIn("1 message Mail hasn't fetched", failed["error"])
        self.assertEqual(self.commands("DELETE"), [])

    def test_a_file_renamed_while_read(self):
        # Read in the window meanwhile: from new/ to cur/, after the names were listed
        self.offers()
        self.pending("Offers", "p@shop.fi", "New")
        box = self.root / "acc" / "Offers"
        (self.dir / "pending" / "Offers" / "p@shop.fi.phone").rename(box / "new" / "p")
        real, calls = folder_delete.files, []

        def files(path):
            names = real(path)
            if not calls:
                (box / "new" / "p").rename(box / "cur" / "p:2,S")
            calls.append(path)
            return names
        with unittest.mock.patch.object(folder_delete, "files", files):
            keys = folder_delete.file_keys(str(box))
        self.assertEqual(sorted(keys), [b"n1@shop.fi", b"n2@shop.fi", b"p@shop.fi"])
        self.assertGreater(len(calls), 2)

    def test_the_server_holds_more(self):
        # Came to the server after the sync: the folder stays there and here, its rule too
        self.offers()
        self.server.boxes["Offers"].append("later@shop.fi")
        failed = self.run_lib("folders.py", "delete", "acc", "Offers", ok=False)
        self.assertIn("1 message Mail hasn't fetched", failed["error"])
        self.assertIn("Nothing was deleted", failed["error"])
        self.assertEqual(self.commands("DELETE"), [])
        self.assertTrue((self.root / "acc" / "Offers" / "cur").is_dir())
        self.assertEqual(len(self.run_lib("rules.py", "list")["rules"]), 1)
        self.assertEqual(self.folder_of("n1@shop.fi"), ["INBOX"])      # what moved is in the inbox

    def test_folders_inside(self):
        self.offers()
        inside = self.root / "acc" / "Offers" / "2025"
        for sub in ("cur", "new", "tmp"):
            (inside / sub).mkdir(parents=True)
        (inside / "cur" / "old.mail:2,S").write_text(sorting_test.mail("old@shop.fi", "Shop <news@shop.fi>", "Old"))
        failed = self.run_lib("folders.py", "delete", "acc", "Offers", ok=False)
        self.assertIn("folders inside it (2025)", failed["error"])
        self.assertTrue((inside / "cur" / "old.mail:2,S").exists())
        self.assertEqual(self.folder_of("n1@shop.fi"), ["Offers"])      # nothing moved
        # On the server only: the same, before anything moves
        sorting_test.shutil.rmtree(inside)
        self.server.boxes["Offers/2025"] = ["old@shop.fi"]
        failed = self.run_lib("folders.py", "delete", "acc", "Offers", ok=False)
        self.assertIn("on the server", failed["error"])
        self.assertEqual(self.folder_of("n1@shop.fi"), ["Offers"])
        self.assertEqual(self.commands("DELETE"), [])

    def test_unreachable(self):
        self.offers()
        self.server.close()
        failed = self.run_lib("folders.py", "delete", "acc", "Offers", ok=False)
        self.assertIn("Nothing was deleted", failed["error"])
        self.assertEqual(self.folder_of("n1@shop.fi"), ["Offers"])
        self.assertEqual(len(self.run_lib("rules.py", "list")["rules"]), 1)

    def test_name_with_umlauts(self):
        self.offers("Löydöt", LOYDOT)
        done = self.run_lib("folders.py", "delete", "acc", "Löydöt")
        self.assertEqual((done["moved"], done["server"]), (2, True))
        self.assertEqual(self.commands("DELETE"), [[LOYDOT]])
        # and as a new name
        self.offers()
        out = self.run_lib("folders.py", "rename", "acc", "Offers", "Löydöt")
        self.assertEqual((out["folder"], out["server"]), ("Löydöt", True))
        self.assertEqual(self.commands("RENAME"), [["Offers", LOYDOT]])
        self.assertIn(LOYDOT, self.server.boxes)


if __name__ == "__main__":
    unittest.main()
