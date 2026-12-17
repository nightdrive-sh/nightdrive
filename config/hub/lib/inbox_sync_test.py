"""Inbox between two devices through a Hub (inbox_rule.py, #3513): each device a throwaway home with an inbox, the Hub
in memory (testhub.py). A message and its files travel, read and archived meet, an update is news again, an undone
message goes, even when marked or updated elsewhere in any order and in the moment between a sync's fetch and its send
(#4680), an old archive folder is migrated. The same scenarios run against the real Hub in e2e_test.py.

    .github/ci/check.py --test config/hub/lib/inbox_sync_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402

READ = "2026-12-02T13:00:00+02:00"

# A device's sync with another device's whole sync run between its fetch and its send (OTHER: that one's environment)
OTHER_BETWEEN = """
import json, os, subprocess, sys
sys.path.insert(0, sys.argv[1])
import cli, sync
was = sync.Sync.pull
def pull(self):
    was(self)
    subprocess.run([sys.executable, "-I", os.path.join(sys.argv[1], "cli.py"), "sync"], check=True,
                   env=json.loads(os.environ["OTHER"]), capture_output=True)
sync.Sync.pull = pull
sys.exit(cli.main(["sync", "--json"]))
"""


class Inbox:
    """A device's inbox, written as config/inbox/store.py writes it (the store's own code runs in the device's sync)."""

    def __init__(self, device):
        self.root = os.path.join(device.home, ".local/share/nightdrive/inbox")
        os.makedirs(self.root, exist_ok=True)       # an inbox folder: this computer syncs Inbox (inbox_rule.wanted)

    def post(self, mid, title, files=None, host="a", **kw):
        d = os.path.join(self.root, mid)
        os.makedirs(d)
        atts = []
        for name, data in (files or {}).items():
            with open(os.path.join(d, name), "wb") as f:
                f.write(data)
            atts.append({"name": name, "type": "application/octet-stream", "size": len(data)})
        stamp = "2026-12-02T12:00:00+02:00"
        self.write(mid, {"v": 1, "id": mid, "title": title, "body": "", "at": stamp, "updated": stamp, "read": None,
                         "archived_at": None, "host": host, "from": {"kind": "app", "app": "Test"}, "task": None,
                         "attachments": atts, "actions": [], **kw})

    def msg(self, mid):
        try:
            with open(os.path.join(self.root, mid, "message.json")) as f:
                return json.load(f)
        except FileNotFoundError:
            return None

    def write(self, mid, msg):
        with open(os.path.join(self.root, mid, "message.json"), "w") as f:
            json.dump(msg, f, indent=1)

    def change(self, mid, **kw):
        self.write(mid, {**self.msg(mid), **kw})

    def files(self, mid):
        d = os.path.join(self.root, mid)
        return sorted(os.listdir(d)) if os.path.isdir(d) else None


M1 = "20261202-120000-aaaa"


class Scenarios:
    """The scenarios, for any Hub: a subclass gives start_hub() -> (url, stop)."""

    def setUp(self):
        self.url, self.stop_hub = self.start_hub()
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.ia, self.ib = Inbox(self.a), Inbox(self.b)

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def join_both(self):
        self.a.run("join", self.url)
        self.b.run("join", self.url)

    def on_hub(self):
        hub = hubclient.Client(self.url)
        live = {}
        try:
            for changes, _ in hub.changes("inbox", 0):
                for c in changes:
                    live[c["path"]] = not c["deleted"]
        finally:
            hub.close()
        return sorted(p for p, alive in live.items() if alive)

    def test_a_message_and_its_files_travel_but_not_its_history(self):
        self.ia.post(M1, "Build done", {"shot.png": b"\x89PNG"})
        os.makedirs(os.path.join(self.ia.root, M1, "history"))
        with open(os.path.join(self.ia.root, M1, "history", "1.json"), "w") as f:
            f.write("{}")
        self.join_both()
        self.assertEqual(self.ib.files(M1), ["message.json", "shot.png"])
        self.assertEqual(self.ib.msg(M1)["host"], "a")
        self.assertEqual(self.on_hub(), [M1 + "/message.json", M1 + "/shot.png"])

    def test_read_here_archived_there_meet(self):
        self.ia.post(M1, "Build done")
        self.join_both()
        self.ia.change(M1, read=READ)
        self.ib.change(M1, archived_at=READ)
        self.a.sync()
        self.b.sync()
        self.a.sync()
        for i in (self.ia, self.ib):
            self.assertEqual((i.msg(M1)["read"], i.msg(M1)["archived_at"]), (READ, READ))

    def test_an_update_is_news_again_on_both(self):
        self.ia.post(M1, "Build done")
        self.join_both()
        self.ib.change(M1, read=READ)
        self.b.sync()
        self.ia.change(M1, body="Failed after all", updated="2026-12-02T14:00:00+02:00", read=None)
        self.a.sync()
        self.b.sync()
        self.a.sync()
        for i in (self.ia, self.ib):
            self.assertEqual((i.msg(M1)["body"], i.msg(M1)["read"]), ("Failed after all", None))

    def test_a_message_deleted_elsewhere_goes_with_its_folder(self):
        self.ia.post(M1, "Oops", {"log.txt": b"x"})
        self.join_both()
        os.makedirs(os.path.join(self.ib.root, M1, "history"))
        shutil.rmtree(os.path.join(self.ia.root, M1))
        self.a.sync()
        self.b.sync()
        self.assertIsNone(self.ib.files(M1))
        self.assertEqual(self.on_hub(), [])

    # Taken back by its sender on A while B marked it (#4680): gone with its folder from both and the Hub, in any order

    def take_back(self):
        shutil.rmtree(os.path.join(self.ia.root, M1))

    def gone_everywhere(self):
        for _ in range(2):
            self.a.sync()
            self.b.sync()
        self.assertIsNone(self.ia.files(M1))
        self.assertIsNone(self.ib.files(M1))
        self.assertEqual(self.on_hub(), [])

    def posted_and_shared(self):
        self.ia.post(M1, "Oops", {"p.png": b"\x89PNG"})
        self.join_both()

    def test_taken_back_after_the_mark_reached_the_hub(self):
        self.posted_and_shared()
        self.ib.change(M1, read=READ)
        self.b.sync()
        self.take_back()
        self.assertEqual(self.a.sync()["collections"]["inbox"]["revived"], [])
        self.gone_everywhere()

    def test_marked_before_the_deletion_reached_it(self):
        self.posted_and_shared()
        self.ib.change(M1, read=READ, archived_at=READ)
        self.take_back()
        self.a.sync()
        r = self.b.sync()["collections"]["inbox"]
        self.assertEqual(r["revived"], [])
        self.assertIsNone(self.ib.files(M1))
        self.gone_everywhere()

    def test_taken_back_while_updated_elsewhere(self):
        self.posted_and_shared()
        self.ib.change(M1, body="Still running", updated="2026-12-02T14:00:00+02:00")
        self.b.sync()
        self.take_back()
        self.gone_everywhere()

    def test_taken_back_while_an_update_added_a_file(self):
        # The file the update added isn't fetched into the folder taken back, and goes from the Hub with the rest
        self.posted_and_shared()
        with open(os.path.join(self.ib.root, M1, "q.png"), "wb") as f:
            f.write(b"\x89PNG2")
        self.ib.change(M1, updated="2026-12-02T14:00:00+02:00")
        self.b.sync()
        self.take_back()
        self.a.sync()
        self.assertIsNone(self.ia.files(M1))
        self.assertEqual(self.on_hub(), [])
        self.gone_everywhere()

    def sync_with_other_between(self, dev, other):
        r = subprocess.run([sys.executable, "-I", "-c", OTHER_BETWEEN, devices.LIB], env=dict(dev.env, OTHER=json.dumps(
            other.env)), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["collections"]["inbox"]

    def test_taken_back_between_the_marks_fetch_and_send(self):
        # B's send of its mark finds the message deleted on the Hub: put away, not sent back
        self.posted_and_shared()
        self.ib.change(M1, read=READ)
        self.take_back()
        r = self.sync_with_other_between(self.b, self.a)
        self.assertEqual(r["revived"], [])
        self.assertIsNone(self.ib.files(M1))
        self.gone_everywhere()

    def test_marked_between_the_deletions_fetch_and_send(self):
        # A's deletion finds the mark on the Hub: made again on the mark's version, nothing comes back
        self.posted_and_shared()
        self.ib.change(M1, read=READ)
        self.take_back()
        r = self.sync_with_other_between(self.a, self.b)
        self.assertEqual(r["revived"], [])
        self.assertIsNone(self.ia.files(M1))
        self.gone_everywhere()

    def test_an_old_archive_folder_is_migrated_before_the_first_sync(self):
        old = os.path.join(self.ia.root, "archive")
        os.makedirs(old)
        self.ia.root, root = old, self.ia.root
        self.ia.post(M1, "Archived long ago", {"a.png": b"png"})
        self.ia.root = root
        self.join_both()
        self.assertFalse(os.path.exists(old))
        msg = self.ib.msg(M1)
        self.assertTrue(msg["archived_at"])
        self.assertEqual(self.ib.files(M1), ["a.png", "message.json"])
        self.assertEqual(self.on_hub(), [M1 + "/a.png", M1 + "/message.json"])


class MemoryHubTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        hub = testhub.TestHub()
        return hub.url, hub.stop


if __name__ == "__main__":
    unittest.main()
