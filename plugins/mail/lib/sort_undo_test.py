#!/usr/bin/env python3
"""Undo of Claude's mail_sort and mail_rule_remove, the whole way (#5833): `.github/ci/check.py --test
plugins/mail/lib/sort_undo_test.py`. The tools as mcp.json has them, through the MCP server's own code (registry.py,
undo.py) and `nightmail sort --undo`, on the throwaway notmuch database and account of sorting_test.py: the undo said
{"undone": true} while the rule and the moved mail stayed as they were, as nightmail dropped the step on the way. The
log, Access and the notification are stand-ins."""

import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
MAIL = HERE.parent
sys.path[:0] = [str(HERE), str(MAIL.parents[1] / "config/mcp")]
sys.dont_write_bytecode = True

import changes  # noqa: E402
import registry  # noqa: E402
import run  # noqa: E402
import sorting_test  # noqa: E402
import undo  # noqa: E402

ARGUMENT_MAX = 128 * 1024     # what one argument holds on x86 (with 16k pages: 512 KiB)


@unittest.skipUnless(sorting_test.shutil.which("notmuch"), "needs notmuch")
class SortUndo(unittest.TestCase):
    S = sorting_test.Sorting
    deliver, many, count, notmuch, run_lib = S.deliver, S.many, S.count, S.notmuch, S.run_lib
    folder_of, tags, thread = S.folder_of, S.tags, S.thread
    del S

    def setUp(self):
        sorting_test.Sorting.setUp(self)
        self.env["HOME"] = str(self.dir)
        # No Mail is open: nightmail asks qs, which must not find the user's
        stub = self.dir / "stub"
        stub.mkdir()
        (stub / "qs").write_text("#!/bin/sh\nexit 1\n")
        (stub / "qs").chmod(0o755)
        self.env["PATH"] = f"{stub}:{self.env['PATH']}"
        self.tools = {t.name: t for t in registry.read_file(MAIL / "mcp.json", MAIL, "mail")[0]}
        for p in (mock.patch.dict(os.environ, self.env, clear=True),
                  mock.patch.object(changes, "FILE", self.dir / "claude-changes.jsonl"),
                  mock.patch.object(registry.Registry, "load", return_value=(self.tools, [])),
                  mock.patch.object(undo.access, "load", side_effect=lambda *a: undo.access.Access("normal")),
                  mock.patch.object(undo, "show")):
            p.start()
            self.addCleanup(p.stop)
        self.run_lib("folders.py", "create", "acc", "Offers")

    def call(self, name, **arguments):
        """The tool's call as registry.py makes it; the id of its change in the log."""
        tool = self.tools[name]
        run.check(tool, arguments)
        undo.offer(tool, arguments, run.run(tool, arguments), undo.before(tool, arguments))
        return changes.read()[-1]["id"]

    def rules(self):
        return [(r.get("sender"), r["folder"]) for r in self.run_lib("rules.py", "list")["rules"]]

    def nightmail(self, *args, stdin=""):
        return subprocess.run([str(MAIL / "bin/nightmail"), "sort", "--undo", *args], env=self.env, input=stdin,
                              capture_output=True, text=True)

    def test_mail_sort_undo_redo_undo(self):
        change = self.call("mail_sort", account="acc", folder="Offers", ids=[self.thread("n1@shop.fi")])
        self.assertEqual((self.rules(), self.folder_of("n2@shop.fi")), ([("news@shop.fi", "Offers")], ["Offers"]))
        undo.perform(change, "undo", claude=True)
        self.assertEqual((self.rules(), self.folder_of("n2@shop.fi")), ([], ["INBOX"]))
        self.assertIn("inbox", self.tags("n2@shop.fi"))
        # The redo's own output is what the next undo takes back: a message come since is in it
        self.deliver("n3@shop.fi", "Shop <news@shop.fi>", "Late sale")
        self.notmuch("new", "--quiet", "--no-hooks")
        undo.perform(change, "redo")
        self.assertEqual(self.folder_of("n3@shop.fi"), ["Offers"])
        undo.perform(change, "undo")
        self.assertEqual((self.rules(), self.folder_of("n3@shop.fi")), ([], ["INBOX"]))

    def test_mail_rule_remove(self):
        self.run_lib("sorting.py", "learn", "acc", "Offers", "n1@shop.fi")
        change = self.call("mail_rule_remove", account="acc", kind="sender", value="news@shop.fi")
        self.assertEqual(self.rules(), [])
        undo.perform(change, "undo")
        self.assertEqual(self.rules(), [("news@shop.fi", "Offers")])
        self.assertEqual(self.folder_of("n1@shop.fi"), ["Offers"])     # the mail stayed, and stays

    def test_more_than_an_argument_holds(self):
        n = 800
        first = self.many("INBOX", n)[0]
        change = self.call("mail_sort", account="acc", folder="Offers", ids=[first])
        self.assertGreater(len(changes.get(change)["undo_stdin"]), ARGUMENT_MAX)
        self.assertEqual(self.count("folder:acc/Offers"), n)
        undo.perform(change, "undo")
        self.assertEqual((self.count("folder:acc/Offers"), self.count("folder:acc/INBOX and tag:inbox and subject:Many")),
                         (0, n))

    def test_the_command_by_hand(self):
        for how in ("argument", "stdin"):
            with self.subTest(how=how):
                step = json.dumps(self.run_lib("sorting.py", "learn", "acc", "Offers", "n1@shop.fi"))
                p = self.nightmail(step) if how == "argument" else self.nightmail(stdin=step)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertEqual((self.rules(), self.folder_of("n1@shop.fi")), ([], ["INBOX"]))

    def test_a_window_that_hangs_holds_up_no_output(self):
        qs = self.dir / "stub/qs"
        qs.write_text(f"#!/bin/sh\n[ $1 = list ] && echo 'Process ID: 1' && exit\ntouch {self.dir}/asked\nexec sleep 20\n")
        p = subprocess.run([str(MAIL / "bin/nightmail"), "sort", "acc", "Offers", "n1@shop.fi"], env=self.env,
                           capture_output=True, text=True, timeout=15)
        self.assertEqual(len(json.loads(p.stdout)["moved"]), 2)
        for _ in range(100):
            if (self.dir / "asked").exists():
                break
            time.sleep(0.05)
        self.assertTrue((self.dir / "asked").exists())          # the window is still told

    def test_nothing_to_undo_is_an_error(self):
        self.run_lib("sorting.py", "learn", "acc", "Offers", "n1@shop.fi")
        for given in ("", "\n", "{}", "[]", '{"undone": true}', '{"error": "No folder"}', "not json"):
            with self.subTest(given=given):
                p = self.nightmail(stdin=given)
                self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
                self.assertIn("error", json.loads(p.stdout))
        self.assertEqual(self.rules(), [("news@shop.fi", "Offers")])

    def test_a_call_that_changed_nothing_holds_up_no_batch(self):
        # Sorted there already: its step is empty, and its undo has nothing to do, which is no failure
        self.run_lib("sorting.py", "learn", "acc", "Offers", "n1@shop.fi")
        change = self.call("mail_sort", account="acc", folder="Offers", ids=["n1@shop.fi"])
        undo.perform(change, "undo")
        self.assertEqual(self.rules(), [("news@shop.fi", "Offers")])

    def test_a_rule_made_since_stays(self):
        self.run_lib("folders.py", "create", "acc", "Other")
        sort = self.call("mail_sort", account="acc", folder="Offers", ids=["n1@shop.fi"])
        remove = self.call("mail_rule_remove", account="acc", kind="sender", value="news@shop.fi")
        self.run_lib("sorting.py", "learn", "acc", "Other", "n1@shop.fi")     # the user's own drag, later
        for change in (remove, sort):
            with self.assertRaisesRegex(run.ToolError, "sorted into Other since"):
                undo.perform(change, "undo")
            self.assertEqual(changes.get(change)["state"], "done")
        self.assertEqual((self.rules(), self.folder_of("n2@shop.fi")), ([("news@shop.fi", "Other")], ["Offers"]))

    def test_an_account_that_is_gone_changes_no_rules(self):
        step = self.run_lib("sorting.py", "learn", "acc", "Offers", "n1@shop.fi")
        p = self.nightmail(stdin=json.dumps({**step, "account": "gone"}))
        self.assertEqual((p.returncode, json.loads(p.stdout)), (1, {"error": "No account gone"}))
        self.assertEqual(self.rules(), [("news@shop.fi", "Offers")])


if __name__ == "__main__":
    unittest.main()
