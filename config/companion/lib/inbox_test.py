"""Nightdrive Inbox in Companion (inbox.py): the real inbox command on a throwaway store, read and changed as the page
does it, its files given only from their own message, message.json's own fields as the app's copy has them (#4075), a
button pressed through the command, and the made-up messages of the demo.

    python3 config/companion/lib/inbox_test.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inbox  # noqa: E402


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.old = os.environ.get("XDG_DATA_HOME")
        os.environ["XDG_DATA_HOME"] = os.path.join(self.tmp.name, "data")
        self.pic = os.path.join(self.tmp.name, "shot one.png")
        with open(self.pic, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"0" * 32)

    def tearDown(self):
        if self.old is None:
            os.environ.pop("XDG_DATA_HOME", None)
        else:
            os.environ["XDG_DATA_HOME"] = self.old
        self.tmp.cleanup()

    def post(self, title, *args):
        p = subprocess.run([sys.executable, inbox.CLI, "post", title, "--app", "Test", "--json", *args],
                           capture_output=True, text=True, check=True)
        return json.loads(p.stdout)["id"]

    def test_count_list_and_show(self):
        box = inbox.Inbox()
        self.assertEqual(box.state()["unread"], 0)
        mid = self.post("Have a look", "--body", "**Done**", "--attach", self.pic)
        self.post("Another")
        st = box.state()
        self.assertEqual((st["unread"], st["total"]), (2, 2))
        got = box.list()
        # newest first; posted within one second here, so either order
        self.assertEqual(sorted(m["title"] for m in got["messages"]), ["Another", "Have a look"])
        row = next(m for m in got["messages"] if m["id"] == mid)
        self.assertEqual(row["attachments"], 1)
        self.assertNotIn("folder", row)
        msg = box.show(mid)
        self.assertEqual(msg["body"], "**Done**")
        self.assertEqual(msg["attachments"][0]["url"], f"/api/inbox/{mid}/files/shot%20one.png")
        self.assertNotIn(self.tmp.name, str(msg))     # no path of the computer reaches the page

    def test_message_json_fields_and_since(self):
        box = inbox.Inbox()
        mid = self.post("Fields", "--action", "url", "Docs", "https://nightdrive.sh")
        got = box.list()
        row = got["messages"][0]
        # the page makes the sender's lines (inboxdata.js) from these, as from the app's copy
        self.assertEqual(row["from"], {"kind": "app", "app": "Test"})
        self.assertTrue(row["host"])
        for k in ("sender", "elsewhere", "archived", "folder"):
            self.assertNotIn(k, row)
        self.assertEqual((row["actions"], got["source"], got["sync"]), (1, "computer", None))
        self.assertEqual(box.list(got["version"]), {"version": got["version"], "same": True})
        msg = box.show(mid)
        self.assertEqual(msg["actions"], [{"kind": "url", "label": "Docs", "url": "https://nightdrive.sh"}])
        box.read(mid)
        self.assertNotIn("same", box.list(got["version"]))

    def test_archive_and_search(self):
        # the sidebar's Archive and the list's search (#4256): the window's own --archived and --search
        box = inbox.Inbox()
        old = self.post("Backup finished", "--body", "4 812 songs")
        self.post("Have a look")
        box.archive(old)
        got = box.list(archived=True)
        self.assertEqual(([m["title"] for m in got["messages"]], got["archived"], got["query"]),
                         (["Backup finished"], True, ""))
        self.assertEqual(got["unread"], 1)        # the inbox's, for the sidebar, whatever is shown
        self.assertEqual([m["title"] for m in box.list(query="  songs ")["messages"]], [])
        found = box.list(archived=True, query="SONGS 4")
        self.assertEqual(([m["title"] for m in found["messages"]], found["query"]), (["Backup finished"], "SONGS 4"))
        # a since= from another list never answers same
        self.assertNotIn("same", box.list(box.list()["version"], archived=True))
        self.assertEqual(box.list(got["version"], archived=True), {"version": got["version"], "same": True})

    def test_press_goes_through_the_command(self):
        box = inbox.Inbox()
        mid = self.post("Run", "--action", "run", "Go", "true", "--dir", self.tmp.name)
        with self.assertRaisesRegex(inbox.InboxError, "--yes"):
            box.press(mid, 0)                  # a run only once its card was seen
        with self.assertRaisesRegex(inbox.InboxError, "Claude session"):
            box.press(mid, "session")          # an app's message has no session
        for bad in ("make", "-1", "--yes", None, "²", "1\n", "12345"):
            with self.assertRaisesRegex(inbox.InboxError, "No such button"):
                box.press(mid, bad)
        # Left on another computer (the Hub brought it): its run works there alone
        path = os.path.join(os.environ["XDG_DATA_HOME"], "nightdrive/inbox", mid, "message.json")
        with open(path) as f:
            data = json.load(f)
        with open(path, "w") as f:
            json.dump({**data, "host": "elsewhere-pc"}, f)
        with self.assertRaisesRegex(inbox.InboxError, "elsewhere-pc"):
            box.press(mid, 0, yes=True)

    def test_press_refuses_a_button_changed_since_seen(self):
        # The page sends the button as show gave it: another in its place since (an update taken back and made again
        # while the card was open) is refused, and its command doesn't run (#4815)
        box = inbox.Inbox()
        mark = os.path.join(self.tmp.name, "ran")
        mid = self.post("Run", "--action", "run", "Go", "true", "--dir", self.tmp.name)
        seen = box.show(mid)["actions"][0]
        path = os.path.join(os.environ["XDG_DATA_HOME"], "nightdrive/inbox", mid, "message.json")
        with open(path) as f:
            data = json.load(f)
        data["actions"][0]["argv"] = ["touch", mark]
        with open(path, "w") as f:
            json.dump(data, f)
        with self.assertRaisesRegex(inbox.InboxError, "changed since you saw it"):
            box.press(mid, 0, yes=True, seen=seen)
        self.assertFalse(os.path.exists(mark))
        with self.assertRaisesRegex(inbox.InboxError, "as show gave it"):
            box.press(mid, 0, yes=True, seen="[]")
        # the button as it is now runs
        self.assertEqual(box.press(mid, 0, yes=True, seen=box.show(mid)["actions"][0])["kind"], "run")

    def test_read_and_archive_change_the_stamp(self):
        box = inbox.Inbox()
        mid = self.post("Read me")
        first = box.state()
        box.show(mid, mark_read=True)
        second = box.state()
        self.assertNotEqual(first["stamp"], second["stamp"])
        self.assertEqual(second["unread"], 0)
        box.read(mid, unread=True)
        self.assertEqual(box.state()["unread"], 1)
        box.archive(mid)
        self.assertEqual(box.state()["total"], 0)
        box.archive(mid, undo=True)
        self.assertEqual(box.state()["total"], 1)

    def test_files_only_its_own(self):
        box = inbox.Inbox()
        mid = self.post("Pic", "--attach", self.pic)
        path, ctype = box.file(mid, "shot one.png")
        self.assertTrue(path.startswith(os.environ["XDG_DATA_HOME"]))
        self.assertEqual(ctype, "image/png")
        for name in ("message.json", "../" + mid + "/message.json", "nope.png"):
            with self.assertRaises(inbox.InboxError):
                box.file(mid, name)

    def test_ids_are_checked_before_the_command(self):
        box = inbox.Inbox()
        for bad in ("--all", "../x", "a3f1", "", None, "20261120-101500-ffff\n"):
            with self.assertRaises(inbox.InboxError):
                box.read(bad)
        with self.assertRaises(inbox.InboxError):
            box.show("20261120-101500-ffff")       # well formed, not there: the command says so

    def test_a_landing_has_the_time_it_needs(self):
        """The command waits 150 s for one: given up on after 15 s it was said to have failed while it went on (#6199)"""
        done = subprocess.CompletedProcess([], 0, "{}", "")
        with mock.patch.object(inbox.subprocess, "run", return_value=done) as run:
            box = inbox.Inbox()
            box.press("20261120-101500-a3f1", 0)
            box.press("20261120-101500-a3f1", 0, yes=True)
        look, land = [c.kwargs["timeout"] for c in run.call_args_list]
        self.assertEqual(look, inbox.TIMEOUT)
        self.assertGreater(land, 150)


class DemoTest(unittest.TestCase):
    def test_read_and_archive_in_memory(self):
        box = inbox.Demo()
        st = box.state()
        self.assertEqual(st["unread"], 2)
        mid = box.list()["messages"][0]["id"]
        self.assertTrue(box.show(mid)["attachments"][0]["url"].endswith("icon.png"))
        box.show(mid, mark_read=True)
        self.assertEqual(box.state()["unread"], 1)
        box.archive(mid)
        self.assertEqual(len(box.list()["messages"]), 2)
        self.assertNotEqual(box.state()["stamp"], st["stamp"])
        path, _ = box.file(mid, "icon.png")
        self.assertTrue(os.path.isfile(path))

    def test_archive_and_search_in_memory(self):
        box = inbox.Demo()
        box.archive("20261120-091000-0c2d")
        arch = box.list(archived=True)
        self.assertEqual(([m["id"] for m in arch["messages"]], arch["unread"]), (["20261120-091000-0c2d"], 1))
        self.assertEqual([m["id"] for m in box.list(query="cold menus")["messages"]], ["20261119-213000-7e88"])
        self.assertEqual(box.list(archived=True, query="songs")["total"], 1)

    def test_buttons_only_say(self):
        box = inbox.Demo()
        here, away = "20261120-101500-a3f1", "20261119-213000-7e88"
        self.assertEqual(box.show(here)["actions"][1]["kind"], "run")
        with self.assertRaises(inbox.InboxError):
            box.press(here, 1)
        self.assertEqual(box.press(here, 1, yes=True)["ran"][0], "python3")
        seen = {**box.show(here)["actions"][1], "line": "shown"}
        self.assertEqual(box.press(here, 1, yes=True, seen=seen)["kind"], "run")
        with self.assertRaisesRegex(inbox.InboxError, "changed since"):
            box.press(here, 1, yes=True, seen={**seen, "argv": ["rm"]})
        with self.assertRaisesRegex(inbox.InboxError, "laptop"):
            box.press(away, 0, yes=True)
        self.assertEqual(box.list(box.list()["version"])["same"], True)


if __name__ == "__main__":
    unittest.main()
