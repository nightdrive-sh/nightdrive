#!/usr/bin/env python3
"""The outbox on disk (outgoing.py, #4711): a message is begun once ever, one cut off isn't sent again by itself, and
what is kept nowhere else stays. Run it with `.github/ci/check.py --test`. The whole way, with Mail and a server, is
app/writing_test.py."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import compose  # noqa: E402
import outgoing  # noqa: E402


class Box(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.box = Path(tmp.name) / "box"
        p = mock.patch.object(outgoing, "BOX", str(self.box))
        p.start()
        self.addCleanup(p.stop)
        self.assertEqual(outgoing.listing(), [])

    def put(self, job, what="send"):
        outgoing.write(job, "json", {"what": what, "f": {"to": "a@example.com", "body": "x"}})

    def test_only_the_users(self):
        self.assertEqual(os.stat(self.box).st_mode & 0o777, 0o700)

    def test_begun_once(self):
        self.put("1-a")
        fd = outgoing.claim("1-a")
        self.assertIsNotNone(fd)
        self.assertIsNone(outgoing.claim("1-a"))
        os.close(fd)
        self.assertIsNone(outgoing.claim("1-a"))
        self.assertEqual(sorted(p.name for p in self.box.iterdir()), ["1-a.begun", "1-a.json"])

    def test_cut_off_is_not_sent_again(self):
        self.put("1-a")
        os.close(outgoing.claim("1-a"))         # its worker died
        with mock.patch.object(outgoing.subprocess, "Popen") as started:
            r = outgoing.run("1-a")
        started.assert_not_called()
        self.assertIn("may have gone", r["error"])
        self.assertEqual(r["kept"], "")
        self.assertEqual([j["done"]["error"] for j in outgoing.listing()], [r["error"]])

    def test_gone(self):
        self.assertEqual(outgoing.run("1-a"), {"gone": True})
        with self.assertRaises(ValueError):
            outgoing.run("../x")

    def test_draft_dealt_with_elsewhere(self):
        self.put("1-a")
        self.put("2-b")
        outgoing.write("1-a", "done", {"error": "no", "kept": "d@x.y"})
        outgoing.write("2-b", "done", {"error": "no", "kept": ""})
        with mock.patch.object(compose, "files_of", lambda m: []), mock.patch.object(compose, "reindexed", lambda m: []):
            self.assertEqual([j["id"] for j in outgoing.listing()], ["2-b"])
        self.assertFalse((self.box / "1-a.json").exists())

    def test_only_the_newest_counts(self):
        """Mail stopped between writing the new attempt and removing the ones before it (#5047)."""
        self.put("1-a")
        outgoing.write("1-a", "done", {"error": "no", "kept": ""})
        outgoing.write("2-b", "json", {"what": "send", "f": {"body": "newer"}, "was": ["0-z", "1-a"]})
        self.assertEqual([(j["id"], j["done"]) for j in outgoing.listing()], [("2-b", None)])
        self.assertEqual([p.name for p in self.box.iterdir()], ["2-b.json"])

    def test_removed_with_its_earlier_ones(self):
        self.put("1-a")
        outgoing.write("2-b", "json", {"what": "send", "f": {}, "was": ["1-a"]})
        outgoing.remove("2-b")
        self.assertEqual(list(self.box.iterdir()), [])

    def test_lock_left_by_a_killed_save(self):
        self.put("1-a")
        (self.box / "1-a.saving").touch()
        self.assertEqual([j["id"] for j in outgoing.listing()], ["1-a"])
        self.assertFalse((self.box / "1-a.saving").exists())

    def test_failed_save_leaves_the_message(self):
        self.put("1-a")
        with self.assertRaises(OSError), outgoing.saving("1-a"):
            raise OSError("disk full")
        self.assertEqual([p.name for p in self.box.iterdir()], ["1-a.json"])

    def test_open_is_never_started(self):
        """In the writing window when Mail stopped: shown as failed, though nothing says it was begun."""
        outgoing.write("1-a", "json", {"what": "send", "f": {}, "open": True, "error": "refused"})
        with mock.patch.object(outgoing.subprocess, "Popen") as started:
            [job] = outgoing.listing()
            self.assertEqual(outgoing.run("1-a"), {"kept": "", "error": "refused"})
        started.assert_not_called()
        self.assertEqual(job["done"]["error"], "refused\n" + outgoing.WAS_OPEN)

    def test_neither_sent_nor_saved(self):
        with mock.patch.object(compose, "send", lambda f: {"error": "refused"}), \
                mock.patch.object(compose, "draft", mock.Mock(side_effect=OSError("disk full"))):
            r = outgoing.outcome({"what": "send", "f": {}})
        self.assertEqual((r["error"], r["kept"]), ("refused", ""))
        self.assertIn("disk full", r["note"])
        json.dumps(r)


if __name__ == "__main__":
    unittest.main()
