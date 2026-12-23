#!/usr/bin/env python3
"""Moves and fetches that passed mail by (#4713): `.github/ci/check.py --test plugins/mail/lib/moves_test.py`. The
throwaway notmuch database and account of sorting_test.py; a file renamed by mbsync behind notmuch's back still moves,
and what didn't move keeps its inbox tag; an id that starts with "id:" is never another message's
(#5828); an id without an @ archives; unread leaves out the server's Spam; one account's failed mbsync still indexes
the rest. Reaches no server: mbsync and qs are stand-ins on PATH."""

import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sorting_test  # noqa: E402

HERE = Path(__file__).resolve().parent


@unittest.skipUnless(sorting_test.shutil.which("notmuch"), "needs notmuch")
class Moves(unittest.TestCase):
    S = sorting_test.Sorting
    setUp, deliver, notmuch, run_lib, folder_of, tags = S.setUp, S.deliver, S.notmuch, S.run_lib, S.folder_of, S.tags
    thread, many, count = S.thread, S.many, S.count
    del S

    def files(self, folder):
        return sorted(p.name for sub in ("cur", "new") for p in (self.root / "acc" / folder / sub).iterdir())

    def renamed_behind(self, mid):
        """The message's file renamed as mbsync does when a flag changes (read on a phone): notmuch has the old name."""
        old = Path(self.notmuch("search", "--output=files", f"id:{mid}").split()[0])
        new = old.parent.parent / "cur" / (old.name.split(":")[0] + ":2,S")
        old.rename(new)
        return new

    def inbox(self, *args, ok=True):
        p = subprocess.run([sys.executable, str(HERE / "inbox.py"), *args], env=self.env, capture_output=True,
                           text=True)
        if ok:
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return p

    def test_renamed_file_moves(self):
        self.renamed_behind("a1@b.c")
        out = self.run_lib("move.py", "Trash", "id:a1@b.c", "acc/INBOX")
        self.assertEqual(out, {"moved": 1, "ids": ["a1@b.c"]})
        self.assertEqual(self.folder_of("a1@b.c"), ["Trash"])
        self.assertNotIn("a1@b.c", "".join(self.files("INBOX")))      # nothing left behind in INBOX

    def test_one_renamed_of_many(self):
        # They are looked up in one run, which leaves out the renamed one: it moves all the same
        self.renamed_behind("a1@b.c")
        out = self.run_lib("move.py", "Trash", "id:a1@b.c or id:n1@shop.fi", "acc/INBOX")
        self.assertEqual((out["moved"], sorted(out["ids"])), (2, ["a1@b.c", "n1@shop.fi"]))
        self.assertEqual([self.folder_of(i) for i in out["ids"]], [["Trash"], ["Trash"]])

    def test_an_id_that_starts_with_id(self):
        # A stranger's Message-ID "id:a1@b.c" is not a1@b.c: alone or among others, only the mail asked for moves
        self.deliver("id:a1@b.c", "Mallory <m@evil.example>", "Crafted")
        self.notmuch("new", "--quiet")
        out = self.run_lib("move.py", "Trash", "subject:Crafted", "acc/INBOX")
        self.assertEqual(out, {"moved": 1, "ids": ["id:a1@b.c"]})
        self.assertEqual(self.folder_of("a1@b.c"), ["INBOX"])
        out = self.run_lib("move.py", "Archive", "subject:Crafted or id:n1@shop.fi", "acc/Trash", "acc/INBOX")
        self.assertEqual(sorted(out["ids"]), ["id:a1@b.c", "n1@shop.fi"])
        self.assertEqual(self.folder_of("a1@b.c"), ["INBOX"])

    def crafted(self, sender="Mallory <m@evil.example>"):
        """A stranger's mail whose Message-ID is another message's with "id:" before it, and the other's tags."""
        self.deliver("id:a1@b.c", sender, "Crafted")
        self.notmuch("new", "--quiet")
        self.notmuch("tag", "-notified", "--", "id:a1@b.c")
        return self.tags("a1@b.c")

    def test_archive_tags_only_the_message_asked_for(self):
        # #5828: archiving the stranger's took the inbox tag from the message its id names
        before = self.crafted()
        self.assertIn("inbox", before)
        out = json.loads(self.inbox("archive", self.thread("id:a1@b.c")).stdout)
        self.assertEqual((out["ids"], out["subjects"]), (["id:a1@b.c"], "“Crafted”"))
        self.assertEqual(self.folder_of("id:a1@b.c"), ["Archive"])
        self.assertNotIn("inbox", self.tags("id:a1@b.c"))
        self.assertEqual(self.tags("a1@b.c"), before)
        # and the undo, by the id it printed
        self.notmuch("tag", "-inbox", "--", "id:a1@b.c")
        self.inbox("unarchive", *out["ids"])
        self.assertIn("inbox", self.tags("id:a1@b.c"))
        self.assertNotIn("inbox", self.tags("a1@b.c"))

    def test_sorting_tags_only_the_message_asked_for(self):
        before = self.crafted()
        self.run_lib("folders.py", "create", "acc", "Offers")
        step = self.run_lib("sorting.py", "learn", "acc", "Offers", self.thread("id:a1@b.c"))
        self.assertEqual(step["moved"], ["id:a1@b.c"])
        self.assertEqual(self.folder_of("id:a1@b.c"), ["Offers"])
        self.assertNotIn("inbox", self.tags("id:a1@b.c"))
        self.assertEqual((self.folder_of("a1@b.c"), self.tags("a1@b.c")), (["INBOX"], before))

    def test_new_mail_sorted_tags_only_itself(self):
        self.run_lib("folders.py", "create", "acc", "Offers")
        self.run_lib("sorting.py", "learn", "acc", "Offers", self.thread("n1@shop.fi"))
        before = self.crafted("Shop <news@shop.fi>")
        self.assertEqual(self.run_lib("classify.py")["sorted"], 1)
        self.assertEqual(self.folder_of("id:a1@b.c"), ["Offers"])
        self.assertNotIn("inbox", self.tags("id:a1@b.c"))
        self.assertEqual((self.folder_of("a1@b.c"), self.tags("a1@b.c")), (["INBOX"], before))

    def test_an_id_with_another_after_a_separator(self):
        # Python's split() cuts at \x1f and a no-break space, notmuch doesn't: the rest was read as another's id
        for i, sep in enumerate(("\x1f", "\u00a0")):
            with self.subTest(sep=sep):
                mid = f"q{i}{sep}id:a1@b.c"
                self.deliver(mid, "Mallory <m@evil.example>", f"Split{i}")
                self.notmuch("new", "--quiet")
                before = self.tags("a1@b.c")
                thread = self.notmuch("search", "--output=threads", f"subject:Split{i}").strip()
                self.assertEqual(json.loads(self.inbox("archive", thread).stdout)["ids"], [mid])
                self.assertEqual((self.folder_of("a1@b.c"), self.tags("a1@b.c")), (["INBOX"], before))
                self.assertEqual(self.run_lib("move.py", "Trash", f"subject:Split{i}", "acc/Archive")["ids"], [mid])

    def test_more_than_one_argument_holds(self):
        # 3000 ids of ~180 characters are past what one argument may hold on any of our machines (128 or 512 KiB)
        n = 3000
        self.many("INBOX", n)
        self.assertEqual(self.run_lib("move.py", "Trash", "subject:Many", "acc/INBOX")["moved"], n)

    def test_ids_on_stdin(self):
        # The window's ⌘Z gives back every id that moved (#5834); an id is only itself, whatever it holds
        n = 3000
        self.many("INBOX", n)
        self.crafted()
        mids = self.run_lib("move.py", "Trash", "subject:Many or subject:Crafted", "acc/INBOX")["ids"]
        p = subprocess.run([sys.executable, str(HERE / "move.py"), "--ids", "INBOX", "acc/Trash"], env=self.env,
                           capture_output=True, text=True, input=json.dumps([*mids, 'x") (tag inbox', "* or *"]))
        out = json.loads(p.stdout)
        self.assertEqual((out["moved"], sorted(out["ids"])), (n + 1, sorted(mids)), p.stderr)
        self.assertEqual(self.count("folder:acc/Trash"), 0)

    def test_sorting_more_than_one_argument_holds(self):
        # Sorted into a folder, brought back, and sorted by the fetch: each moves and tags all of them (#5829)
        n = 3000
        self.run_lib("folders.py", "create", "acc", "Offers")
        self.many("INBOX", n)
        first = f"{'m' * 175}0@b.c"
        step = self.run_lib("sorting.py", "learn", "acc", "Offers", first)
        self.assertEqual(len(step["moved"]), n)
        self.assertEqual(self.count("folder:acc/Offers and tag:notified and not tag:inbox"), n)
        p = subprocess.run([sys.executable, str(HERE / "sorting.py"), "undo"], env=self.env, capture_output=True,
                           text=True, input=json.dumps(step))
        self.assertEqual(json.loads(p.stdout), {"undone": True}, p.stderr)
        self.assertEqual(self.count("subject:Many and folder:acc/INBOX and tag:inbox"), n)
        self.run_lib("rules.py", "add", "acc", "Offers", "sender", "l@b.c")
        self.notmuch("tag", "-notified", "--", "subject:Many")
        self.assertEqual(self.run_lib("classify.py")["sorted"], n)
        self.assertEqual(self.count("folder:acc/Offers and tag:notified and not tag:inbox"), n)

    def test_archive_tags_in_batches(self):
        # inbox.py asks each message's subject, so 3000 for real would take long: what notmuch is given is looked at
        import inbox
        mids = [f"{'m' * 175}{i}@b.c" for i in range(3000)]
        with mock.patch.object(inbox, "move_files", return_value=(len(mids), mids, "")), \
                mock.patch.object(inbox, "subject", return_value="Many"), mock.patch.object(inbox, "notmuch") as run:
            inbox.move("Archive", "(tag inbox)")
        given = [c.args[-1] for c in run.call_args_list]
        self.assertLess(max(map(len, given)), 128 * 1024)
        self.assertEqual([m for q in given for m in re.findall(r'\(id "([^"]*)"\)', q)], mids)

    def test_unarchive_asks_in_batches(self):
        # Archive's undo gives back every id it printed (each looked up first, so not 3000 for real here either)
        import inbox
        mids = [f"{'m' * 175}{i}@b.c" for i in range(3000)]
        with mock.patch.object(inbox.sorting, "to_inbox", return_value=(mids, "")) as moved, \
                mock.patch.object(inbox.ids, "exact", side_effect=inbox.ids.message), \
                mock.patch.object(inbox.blocked, "entries", return_value=[]), \
                mock.patch.object(inbox, "subject", return_value="Many"), \
                mock.patch.object(inbox, "notmuch", side_effect=lambda *a: "".join(
                    f"id:{m}\n" for m in re.findall(r'\(id "([^"]*)"\)', a[-1]))) as run, \
                mock.patch.object(sys, "argv", ["inbox.py", "unarchive", *mids]), mock.patch("builtins.print"):
            inbox.main()
        given = [c.args[-1] for c in run.call_args_list]
        self.assertLess(max(map(len, given)), 128 * 1024)
        self.assertTrue(all(q.endswith(f"{inbox.ARCHIVED} (not {inbox.SHOWN}))") for q in given))
        self.assertEqual(moved.call_args.args[0], mids)

    def test_delete_of_a_renamed_file(self):
        self.renamed_behind("a1@b.c")
        self.inbox("delete", "a1@b.c")
        self.assertEqual(self.folder_of("a1@b.c"), ["Trash"])
        self.assertEqual(len(self.files("INBOX")), 3)

    def test_a_file_gone_moves_nothing(self):
        # A file gone for good (another client took it) can't move: it isn't said to have, nor untagged
        Path(self.notmuch("search", "--output=files", "id:a1@b.c").split()[0]).unlink()
        self.assertEqual(self.run_lib("move.py", "Trash", "id:a1@b.c", "acc/INBOX"), {"moved": 0, "ids": []})
        p = self.inbox("archive", "a1@b.c", ok=False)
        self.assertEqual(p.returncode, 1)
        # (notmuch new found the file gone: the message is no more, so nothing shows a false inbox either)
        self.assertEqual(self.notmuch("count", "id:a1@b.c").strip(), "0")

    def test_ids_as_the_database_has_them(self):
        # A notification's Message-ID without an @, or with a * or parentheses, archives and deletes
        for mid in ("noatid", "odd*(id)"):
            self.deliver(mid, "Anna <anna@b.c>", f"Odd {mid}")
        self.notmuch("new", "--quiet")
        self.inbox("archive", "noatid")
        self.assertEqual(self.folder_of("noatid"), ["Archive"])
        self.inbox("delete", "odd*(id)")
        files = self.notmuch("search", "--output=files", "--query=sexp", '(id "odd*(id)")').split()
        self.assertEqual([Path(f).parent.parent.name for f in files], ["Trash"])
        # Still never a query: one that finds nothing, or a query, moves nothing
        for bad in ("tag:inbox", "thread:0 or tag:inbox", "*"):
            self.assertEqual(self.inbox("archive", bad, ok=False).returncode, 1, bad)
        self.assertEqual(self.folder_of("n1@shop.fi"), ["INBOX"])

    def test_sorted_in_one_account_stays_in_the_other(self):
        # Mailed to two of your accounts: sorted away in one, it is still in the other's inbox (#4714)
        other = self.root / "other/INBOX/cur"
        for sub in ("cur", "new", "tmp"):
            (other.parent / sub).mkdir(parents=True)
        src = Path(self.notmuch("search", "--output=files", "id:a1@b.c").split()[0])
        (other / "copy:2,S").write_bytes(src.read_bytes())
        self.notmuch("new", "--quiet")
        (self.root / "acc/Offers/cur").mkdir(parents=True, exist_ok=True)
        self.run_lib("sorting.py", "learn", "acc", "Offers", "a1@b.c")
        self.assertEqual(sorted(self.folder_of("a1@b.c")), ["INBOX", "Offers"])
        self.assertEqual(self.notmuch("count", 'path:"other/INBOX/**" and tag:inbox').strip(), "1")

    def test_unread_is_the_inboxes(self):
        # The server's filter put one in Spam: notmuch's new.tags gave it inbox all the same
        self.deliver("s1@spam.biz", "Spam <win@spam.biz>", "You won", folder="Spam")
        self.notmuch("new", "--quiet")
        self.notmuch("tag", "+unread", "+inbox", "--", "id:s1@spam.biz")
        out = self.run_lib("browse.py", "unread")
        subjects = {t["subject"] for t in out["threads"]}
        self.assertIn("Lunch?", subjects)
        self.assertNotIn("You won", subjects)

    def test_fetch_indexes_after_a_failed_account(self):
        fake = self.dir / "fakebin"
        fake.mkdir()
        # One account's mail came, the other's server refused: mbsync exits 1 after delivering what it could
        (fake / "mbsync").write_text(f"""#!/bin/sh
printf 'From: Bo <bo@b.c>\\nSubject: Works\\nMessage-ID: <w1@b.c>\\n\\nHi\\n' > "{self.root}/acc/INBOX/new/99.fetched"
echo "IMAP error: other account: login failed" >&2
exit 1
""")
        (fake / "qs").write_text("#!/bin/sh\nexit 1\n")          # no Mail open (never the desktop's)
        for f in ("mbsync", "qs"):
            (fake / f).chmod(0o755)
        env = {**self.env, "PATH": f"{fake}:{os.environ['PATH']}"}
        p = subprocess.run([str(HERE.parent / "bin" / "nightmail"), "fetch"], env=env, capture_output=True,
                           text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, 1, p.stderr)                  # mbsync's failure is still the status
        self.assertEqual(self.folder_of("w1@b.c"), ["INBOX"])        # but the working account's mail is in Mail


if __name__ == "__main__":
    unittest.main()
