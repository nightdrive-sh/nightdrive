#!/usr/bin/env python3
"""Mail Access › Mail keeps from Claude, in the tools that act on mail (#4712): `.github/ci/check.py --test
plugins/mail/lib/blocked_tools_test.py`. The throwaway notmuch database and account of sorting_test.py, with Claude's
environment (NIGHTDRIVE_MCP=1 and a blocked list): archiving, deleting, sorting, an invitation and a draft treat a
blocked message as one that doesn't exist, leave a thread's blocked messages where they are and never name them; the
user's own calls (no NIGHTDRIVE_MCP) still reach everything."""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sorting_test  # noqa: E402

HERE = Path(__file__).resolve().parent
CLAUDE = {"NIGHTDRIVE_MCP": "1", "NIGHTDRIVE_MCP_OPTIONS": json.dumps({"blocked": ["shop.fi", "tag:health"]})}
GONE = "(it may have been deleted, or not synced yet)"


@unittest.skipUnless(sorting_test.shutil.which("notmuch"), "needs notmuch")
class Blocked(unittest.TestCase):
    S = sorting_test.Sorting
    deliver, notmuch, folder_of, thread = S.deliver, S.notmuch, S.folder_of, S.thread
    del S

    def setUp(self):
        sorting_test.Sorting.setUp(self)
        # A thread of a blocked message (n1, from shop.fi) and Anna's answer in it, and Anna's mail tagged health
        self.deliver("re1@b.c", "Anna <anna@b.c>", "About that", reply_to="n1@shop.fi")
        self.deliver("h1@b.c", "Anna <anna@b.c>", "Test results")
        self.deliver("dr1@x.y", "Me <me@x.y>", "Your order", folder="Drafts")
        self.notmuch("new", "--quiet")
        self.notmuch("tag", "+health", "--", "id:h1@b.c")
        self.notmuch("tag", "-inbox", "--", "folder:acc/Drafts")
        # The draft answers shop.fi: its To is theirs
        path = self.notmuch("search", "--output=files", "id:dr1@x.y").split()[0]
        text = Path(path).read_text().replace("To: Me <me@x.y>", "To: Shop <news@shop.fi>")
        Path(path).write_text(text)
        self.notmuch("reindex", "id:dr1@x.y")
        self.claude = {**self.env, **CLAUDE}

    def run_lib(self, script, *args, env=None, stdin=""):
        return subprocess.run([sys.executable, str(HERE / script), *args], env=env or self.claude, input=stdin,
                              capture_output=True, text=True)

    def assertNamesNothing(self, text):
        """Nothing of the blocked mail but the id Claude itself gave ("Re: Sale" is your own reply, not blocked)."""
        for s in (r"(?<!Re: )Sale", r"shop\.fi", "news@", "Test results", r"h1@b\.c", "Your order"):
            self.assertNotRegex(text.replace("n1@shop.fi", ""), s)

    def assertHidden(self, p):
        """Failed as if it weren't there, and named nothing of the blocked mail."""
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertNamesNothing((p.stdout + p.stderr).replace("h1@b.c " + GONE, ""))

    def test_archive_a_blocked_message(self):
        p = self.run_lib("inbox.py", "archive", "n1@shop.fi")
        self.assertHidden(p)
        self.assertIn(f"No message or thread n1@shop.fi {GONE}", p.stderr)
        self.assertEqual(self.folder_of("n1@shop.fi"), ["INBOX"])
        # Nothing done for any of them when one is blocked
        self.assertHidden(self.run_lib("inbox.py", "archive", "a1@b.c", "h1@b.c"))
        self.assertEqual(self.folder_of("a1@b.c"), ["INBOX"])

    def test_archive_a_mixed_thread(self):
        out = json.loads(self.run_lib("inbox.py", "archive", self.thread("n1@shop.fi")).stdout)
        self.assertEqual((out["ids"], out["subjects"]), (["re1@b.c"], "“About that”"))
        self.assertEqual(self.folder_of("n1@shop.fi"), ["INBOX"])
        self.assertEqual(self.folder_of("re1@b.c"), ["Archive"])

    def test_delete_check_names_nothing(self):
        p = self.run_lib("inbox.py", "delete", "--check", self.thread("n1@shop.fi"),
                         stdin=json.dumps({"subjects": ["Something else"]}))
        self.assertHidden(p)
        self.assertIn("subject is 'Re: Sale'", p.stderr)     # the oldest of the thread's that Claude may see
        self.assertHidden(self.run_lib("inbox.py", "delete", "--check", "h1@b.c",
                                       stdin=json.dumps({"subjects": ["Test results"]})))
        self.assertEqual(self.folder_of("h1@b.c"), ["INBOX"])

    def test_the_users_own_archive(self):
        out = json.loads(self.run_lib("inbox.py", "archive", "n1@shop.fi", env=self.env).stdout)
        self.assertEqual(out["subjects"], "“Sale”")
        self.assertEqual(self.folder_of("n1@shop.fi"), ["Archive"])

    def test_sorting_learn(self):
        (self.root / "acc/Friends/cur").mkdir(parents=True)
        self.assertHidden(self.run_lib("sorting.py", "learn", "acc", "Friends", "n1@shop.fi"))
        self.assertHidden(self.run_lib("sorting.py", "forget", "acc", "h1@b.c"))
        # Anna's thread with shop.fi in it: her mail goes, but neither shop.fi's nor her blocked one
        p = self.run_lib("sorting.py", "learn", "acc", "Friends", self.thread("n1@shop.fi"))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNamesNothing(p.stdout)
        out = json.loads(p.stdout)
        self.assertEqual((out["senders"], sorted(out["moved"])), (["anna@b.c"], ["a1@b.c", "re1@b.c"]))
        self.assertEqual(self.folder_of("h1@b.c"), ["INBOX"])
        self.assertEqual(self.folder_of("n1@shop.fi"), ["INBOX"])
        # Blocked since: Claude's undo brings back only the rest
        self.notmuch("tag", "+health", "--", "id:a1@b.c")
        self.assertEqual(self.run_lib("sorting.py", "undo", stdin=out["step"]).returncode, 0)
        self.assertEqual((self.folder_of("a1@b.c"), self.folder_of("re1@b.c")), (["Friends"], ["INBOX"]))

    def test_the_users_own_sorting(self):
        (self.root / "acc/Friends/cur").mkdir(parents=True)
        p = self.run_lib("sorting.py", "learn", "acc", "Friends", "a1@b.c", env=self.env)
        self.assertEqual(sorted(json.loads(p.stdout)["moved"]), ["a1@b.c", "h1@b.c", "re1@b.c"])

    def test_invitation(self):
        out = json.loads(self.run_lib("invitation.py", "n1@shop.fi").stdout)
        self.assertEqual(out, {"error": f"No message n1@shop.fi {GONE}"})
        # One that isn't blocked is read: it just has no invitation
        self.assertEqual(json.loads(self.run_lib("invitation.py", "a1@b.c").stdout).get("invitation"), False)
        out = json.loads(self.run_lib("invitation.py", "n1@shop.fi", env=self.env).stdout)
        self.assertEqual(out.get("invitation"), False)

    def test_draft_to_a_blocked_address(self):
        for args in (["show", "dr1@x.y"], ["card", "dr1@x.y"], ["discard", "dr1@x.y"]):
            p = self.run_lib("drafts.py", *args)
            self.assertHidden(p)
            self.assertIn("No draft dr1@x.y", p.stderr)
        for f in ({"draft": "dr1@x.y", "body": "Hi"}, {"draft": "dr1@x.y", "reply_to": "n1@shop.fi", "body": "Hi"}):
            self.assertHidden(self.run_lib("drafts.py", "draft", stdin=json.dumps(f)))
        self.assertEqual(self.folder_of("dr1@x.y"), ["Drafts"])
        p = self.run_lib("drafts.py", "show", "dr1@x.y", env=self.env)
        self.assertEqual(json.loads(p.stdout)["subject"], "Your order", p.stderr)


    def test_new_draft_to_a_blocked_address_is_said_saved(self):
        # Claude knows what it wrote: answered as missing, it wrote it again and again (#4712's review)
        p = self.run_lib("drafts.py", "draft", stdin=json.dumps({"to": "x@shop.fi", "subject": "Hello there", "body": "Hi"}))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        got = json.loads(p.stdout)
        self.assertEqual(got["subject"], "Hello there")
        # Once written, it is out of sight like the rest of their mail
        self.assertHidden(self.run_lib("drafts.py", "show", got["id"]))

if __name__ == "__main__":
    unittest.main()
