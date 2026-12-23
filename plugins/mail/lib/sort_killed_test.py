#!/usr/bin/env python3
"""A sort, its undo, an unarchive or a folder's delete killed midway (#5843, #5847): `.github/ci/check.py --test
plugins/mail/lib/sort_killed_test.py`. A timeout on a notmuch lock ended it between moving the files and tagging them:
mail back in INBOX without the inbox tag isn't shown there, and the second try found nothing left to move. Here the
process is killed at a chosen point, on the throwaway notmuch database of sorting_test.py. Reaches no server."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sorting_test  # noqa: E402

HERE = Path(__file__).resolve().parent
SHOP = ("n1@shop.fi", "n2@shop.fi")
# Where it ends: with one of the files moved, with all moved and not indexed, and with all indexed
POINTS = {"one": "one = move.move_one\ndef first(*a):\n    one(*a)\n    die()\nmove.move_one = first",
          "moved": "move.index = die",
          "indexed": "index = move.index\ndef then():\n    index()\n    die()\nmove.index = then"}


@unittest.skipUnless(sorting_test.shutil.which("notmuch"), "needs notmuch")
class Killed(unittest.TestCase):
    S = sorting_test.Sorting
    deliver, notmuch, run_lib, folder_of, tags = S.deliver, S.notmuch, S.run_lib, S.folder_of, S.tags
    count = S.count
    del S

    def setUp(self):
        sorting_test.Sorting.setUp(self)
        self.run_lib("folders.py", "create", "acc", "Offers")

    def each_point(self):
        for point in POINTS:
            self.setUp()
            yield point

    def killed(self, point, call):
        """call (Python, with sorting, inbox and folder_delete imported) in a process that kills itself at the point."""
        code = (f"import os, signal, sys\nsys.path.insert(0, {str(HERE)!r})\nimport folder_delete, inbox, move, sorting\n"
                f"def die(*a):\n    os.kill(os.getpid(), signal.SIGKILL)\n{POINTS[point]}\n{call}\n")
        p = subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True, text=True)
        self.assertEqual(p.returncode, -9, p.stderr)

    def shown(self):
        """What the inbox shows of the shop's mail, once the folders have been read."""
        self.notmuch("new", "--quiet", "--no-hooks")
        return self.count("folder:acc/INBOX and tag:inbox and from:news@shop.fi")

    def test_undo(self):
        for point in self.each_point():
            step = self.run_lib("sorting.py", "learn", "acc", "Offers", SHOP[0])
            self.killed(point, f"sorting.undo({step!r})")
            # Before any second try: all that is in INBOX is shown there, and isn't new mail to announce or sort
            self.assertEqual(self.shown(), 1 if point == "one" else 2, point)
            self.assertEqual(self.count("tag:notified and from:news@shop.fi"), 2)
            self.assertEqual(self.run_lib("sorting.py", "undo", json.dumps(step)), {"undone": True})
            self.assertEqual(self.shown(), 2, point)

    def test_undo_again_at_once(self):
        for point in self.each_point():
            step = self.run_lib("sorting.py", "learn", "acc", "Offers", SHOP[0])
            self.killed(point, f"sorting.undo({step!r})")
            self.assertEqual(self.run_lib("sorting.py", "undo", json.dumps(step)), {"undone": True})
            self.assertEqual(self.shown(), 2, point)

    def test_learn_again(self):
        for synced in (False, True):
            for point in self.each_point():
                self.killed(point, f"sorting.learn('acc', 'Offers', ['{SHOP[0]}'], False)")
                if synced:
                    self.notmuch("new", "--quiet", "--no-hooks")
                out = self.run_lib("sorting.py", "learn", "acc", "Offers", SHOP[0])
                self.assertNotIn("failed", out)
                for mid in SHOP:
                    self.assertEqual(self.folder_of(mid), ["Offers"], point)
                    self.assertNotIn("inbox", self.tags(mid), point)
                self.assertIn("inbox", self.tags("a1@b.c"))

    def test_learn_again_by_another_message(self):
        # The one asked for now is still in the inbox: nothing tells at first that the index is behind on the other
        for mid in SHOP:
            self.setUp()
            self.killed("one", f"sorting.learn('acc', 'Offers', ['{SHOP[0]}'], False)")
            out = self.run_lib("sorting.py", "learn", "acc", "Offers", mid)
            self.assertEqual((sorted(out["moved"]), out["line"]),
                             (list(SHOP), "Mail from news@shop.fi goes to Offers from now on (2 from the inbox too)"))
            self.assertEqual(self.count("tag:inbox and from:news@shop.fi"), 0, mid)

    def test_learn_again_with_copies(self):
        # Each has a file in Archive too, by which notmuch reads it though the other has moved
        for i, mid in enumerate(SHOP):
            (self.root / f"acc/Archive/cur/copy{i}:2,S").write_text(
                sorting_test.mail(mid, "Shop <news@shop.fi>", "Sale"))
        self.notmuch("new", "--quiet", "--no-hooks")
        self.killed("moved", f"sorting.learn('acc', 'Offers', ['{SHOP[0]}'], False)")
        self.run_lib("sorting.py", "learn", "acc", "Offers", SHOP[0])
        self.assertEqual(self.count("folder:acc/Offers and from:news@shop.fi"), 2)
        self.assertEqual(self.count("tag:inbox and from:news@shop.fi"), 0)

    def rules(self):
        return [(r.get("sender"), r["folder"]) for r in self.run_lib("rules.py", "list")["rules"]]

    def learn(self, *ids, folder="Offers"):
        return self.run_lib("sorting.py", "learn", "acc", folder, *ids)

    def undone(self, step):
        self.assertEqual(self.run_lib("sorting.py", "undo", json.dumps(step)), {"undone": True})

    def test_undo_of_the_second_try(self):
        # The rule the first try made goes, the one it replaced comes back, and so does all the mail (#5846)
        for old in ([], [("news@shop.fi", "Other")]):
            for point in self.each_point():
                self.run_lib("folders.py", "create", "acc", "Other")
                if old:
                    self.run_lib("rules.py", "add", "acc", "Other", "sender", "news@shop.fi")
                # Killed twice: the third try takes over from both
                for _ in range(2 if point == "one" else 1):
                    self.killed(point, f"sorting.learn('acc', 'Offers', ['{SHOP[0]}'], False)")
                self.deliver("p1@shop.fi", "Shop <news@shop.fi>", "Filed on a phone", folder="Offers")
                self.notmuch("new", "--quiet", "--no-hooks")
                step = self.learn(SHOP[0])
                self.assertEqual(sorted(step["moved"]), list(SHOP), point)
                self.undone(step)
                self.assertEqual((self.rules(), self.shown()), (old, 2), point)
                self.assertEqual(self.folder_of("p1@shop.fi"), ["Offers"])

    def test_second_try_with_one_more_sender(self):
        self.killed("indexed", f"sorting.learn('acc', 'Offers', ['{SHOP[0]}'], False)")
        step = self.learn(SHOP[0], "a1@b.c")
        self.assertEqual(len(step["added"]), 2)
        self.undone(step)
        self.assertEqual((self.rules(), self.shown()), ([], 2))

    def test_second_try_with_fewer_senders(self):
        self.killed("indexed", f"sorting.learn('acc', 'Offers', ['{SHOP[0]}', 'a1@b.c'], False)")
        shop = self.learn(SHOP[0])
        self.assertEqual(sorted(shop["moved"]), list(SHOP))
        self.undone(shop)
        # Anna's part is untouched, and waits for a second try of its own
        self.assertEqual((self.rules(), self.shown(), self.folder_of("a1@b.c")), ([("anna@b.c", "Offers")], 2, ["Offers"]))
        anna = self.learn("a1@b.c")
        self.assertEqual(anna["moved"], ["a1@b.c"])
        self.undone(anna)
        self.assertEqual((self.rules(), self.folder_of("a1@b.c")), ([], ["INBOX"]))

    def test_second_try_when_the_thread_has_a_new_sender(self):
        thread = self.notmuch("search", "--output=threads", f"id:{SHOP[0]}").strip()
        self.killed("indexed", f"sorting.learn('acc', 'Offers', ['{thread}'], False)")
        (self.root / "acc/INBOX/cur/bob:2,S").write_text(sorting_test.mail(
            "bob@q.fi", "Bob <bob@q.fi>", "Re: Sale", reply_to=SHOP[0]).replace("10:00:00", "11:00:00"))
        self.notmuch("new", "--quiet", "--no-hooks")
        step = self.learn(thread)
        self.assertEqual(step["senders"], ["bob@q.fi"])
        self.undone(step)
        self.assertEqual((self.rules(), self.shown()), ([], 2))

    def test_an_error_in_the_second_try(self):
        for broken in ("tag", "arrived"):
            self.setUp()
            self.killed("indexed", f"sorting.learn('acc', 'Offers', ['{SHOP[0]}'], False)")
            code = (f"import subprocess, sys\nsys.path.insert(0, {str(HERE)!r})\nimport sorting\n"
                    "def fail(*a, **k):\n    raise subprocess.CalledProcessError(1, ['notmuch'])\n"
                    f"sorting.{broken} = fail\nsys.argv = ['x', 'learn', 'acc', 'Offers', '{SHOP[0]}']\nsorting.main()\n")
            step = json.loads(subprocess.run([sys.executable, "-c", code], env=self.env, capture_output=True,
                                             text=True, check=True).stdout)
            self.assertIn("failed", step)
            # The mail is in this undo, or in that of one more try
            self.undone(step if broken == "tag" else self.learn(SHOP[0]))
            self.assertEqual((self.rules(), self.shown()), ([], 2), broken)

    def test_nobody_reads_the_output(self):
        # The caller timed out, but the sort went on to its end: its output is as lost as a killed one's
        read, write = os.pipe()
        os.close(read)
        subprocess.run([sys.executable, str(HERE / "sorting.py"), "learn", "acc", "Offers", SHOP[0]], env=self.env,
                       stdout=write, stderr=subprocess.DEVNULL)
        os.close(write)
        self.assertEqual(self.rules(), [("news@shop.fi", "Offers")])
        self.undone(self.learn(SHOP[0]))
        self.assertEqual((self.rules(), self.shown()), ([], 2))

    def test_what_is_no_second_try(self):
        kept = self.dir / ".local/state/nightdrive/mail-sorts.json"
        # Finished: sorted again, there is nothing of the first in its undo
        self.learn(SHOP[0])
        self.assertEqual(json.loads(kept.read_text()), [])
        self.assertEqual([self.learn(SHOP[0])[k] for k in ("added", "removed", "moved")], [[], [], []])
        # Long ago, or the file broken
        for spoil in (lambda s: json.dumps([{**e, "time": e["time"] - 7200} for e in json.loads(s)]), lambda s: s[:9]):
            self.setUp()
            kept = self.dir / ".local/state/nightdrive/mail-sorts.json"
            self.killed("indexed", f"sorting.learn('acc', 'Offers', ['{SHOP[0]}'], False)")
            kept.write_text(spoil(kept.read_text()))
            self.assertEqual([self.learn(SHOP[0])[k] for k in ("added", "removed", "moved")], [[], [], []])
        # Into another folder: its undo goes back to the rule the first made, which stays there for its own retry
        self.setUp()
        self.run_lib("folders.py", "create", "acc", "Other")
        self.killed("indexed", f"sorting.learn('acc', 'Offers', ['{SHOP[0]}'], False)")
        self.undone(self.learn(SHOP[0], folder="Other"))
        self.assertEqual(self.rules(), [("news@shop.fi", "Offers")])

    @unittest.skipIf(os.geteuid() == 0, "root writes in a read-only folder too")
    def test_undo_that_moves_nothing(self):
        step = self.run_lib("sorting.py", "learn", "acc", "Offers", SHOP[0])
        box = self.root / "acc/INBOX/cur"
        box.chmod(0o500)
        self.addCleanup(box.chmod, 0o700)
        self.assertIn("Not all came back", self.run_lib("sorting.py", "undo", json.dumps(step), ok=False)["error"])
        self.assertEqual(self.count("tag:inbox and from:news@shop.fi"), 0)

    def test_unarchive(self):
        for synced in (False, True):
            for point in self.each_point():
                self.run_lib("inbox.py", "archive", *SHOP)
                self.killed(point, f"sys.argv = ['x', 'unarchive', *{SHOP}]\ninbox.main()")
                if synced:
                    # Before any second try: what is in INBOX is shown there
                    self.assertEqual(self.shown(), 1 if point == "one" else 2, point)
                out = self.run_lib("inbox.py", "unarchive", *SHOP)
                self.assertEqual(out["moved"], 1 if point == "one" else 0, point)
                self.assertEqual(self.shown(), 2, point)
                self.assertEqual([self.folder_of(i) for i in SHOP], [["INBOX"]] * 2)

    def test_unarchive_between_two_accounts(self):
        # One mailed to both accounts has a copy in each: the second's comes back on the second try
        rename = ("rename = os.rename\ndef first(*a):\n    rename(*a)\n    die()\nmove.os.rename = first\n")
        for synced in (False, True):
            self.setUp()
            for box in ("INBOX", "Archive"):
                for sub in ("cur", "new", "tmp"):
                    (self.root / "b" / box / sub).mkdir(parents=True)
            for acc in ("acc", "b"):
                (self.root / acc / "INBOX/cur/two:2,S").write_text(sorting_test.mail("two@b.c", "Bo <bo@b.c>", "Both"))
            self.notmuch("new", "--quiet", "--no-hooks")
            self.run_lib("inbox.py", "archive", "two@b.c")
            self.assertEqual(self.folder_of("two@b.c"), ["Archive"])
            self.killed("one", f"{rename}sys.argv = ['x', 'unarchive', 'two@b.c']\ninbox.main()")
            if synced:
                self.notmuch("new", "--quiet", "--no-hooks")
                self.assertEqual(self.folder_of("two@b.c"), ["Archive", "INBOX"])
            self.assertEqual(self.run_lib("inbox.py", "unarchive", "two@b.c")["moved"], 1)
            self.assertEqual(self.count("folder:acc/INBOX and folder:b/INBOX and tag:inbox and id:two@b.c"), 1)
            self.assertEqual(self.folder_of("two@b.c"), ["INBOX"])

    def test_unarchive_leaves_all_mail(self):
        # A copy in Archive beside one in the same account's inbox stays
        (self.root / "acc/Archive/cur/copy:2,S").write_text(sorting_test.mail(SHOP[0], "Shop <news@shop.fi>", "Sale"))
        self.notmuch("new", "--quiet", "--no-hooks")
        self.assertEqual(self.run_lib("inbox.py", "unarchive", SHOP[0])["moved"], 0)
        self.assertEqual(self.folder_of(SHOP[0]), ["Archive", "INBOX"])

    def test_unarchive_tagged_and_not_moved(self):
        self.run_lib("inbox.py", "archive", *SHOP)
        self.killed("one", f"move.moved_files = die\nsys.argv = ['x', 'unarchive', *{SHOP}]\ninbox.main()")
        self.assertEqual((self.shown(), self.folder_of(SHOP[0])), (0, ["Archive"]))
        self.assertEqual(sorted(self.run_lib("inbox.py", "unarchive", *SHOP)["ids"]), list(SHOP))
        self.assertEqual(self.shown(), 2)

    @unittest.skipIf(os.geteuid() == 0, "root writes in a read-only folder too")
    def test_unarchive_that_moves_nothing(self):
        self.run_lib("inbox.py", "archive", *SHOP)
        box = self.root / "acc/INBOX/cur"
        box.chmod(0o500)
        self.addCleanup(box.chmod, 0o700)
        p = subprocess.run([sys.executable, str(HERE / "inbox.py"), "unarchive", *SHOP], env=self.env,
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)
        self.assertIn("Permission denied", p.stderr)
        self.assertEqual(self.count("tag:inbox and from:news@shop.fi"), 0)

    def test_folder_delete(self):
        for point in self.each_point():
            self.run_lib("sorting.py", "learn", "acc", "Offers", SHOP[0])
            self.killed(point, "folder_delete.move_back('acc', 'Offers')")
            self.assertEqual(self.shown(), 1 if point == "one" else 2, point)


if __name__ == "__main__":
    unittest.main()
