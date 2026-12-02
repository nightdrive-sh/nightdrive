#!/usr/bin/env python3
"""Tests for hub_merge.py: two computers' edits of one message merged field by field (#3513)."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import hub_merge  # noqa: E402

BASE = {"v": 1, "id": "20261202-120000-abcd", "title": "Build", "body": "Done", "at": "2026-12-02T12:00:00+02:00",
        "updated": "2026-12-02T12:00:00+02:00", "read": None, "archived_at": None, "host": "laptop",
        "from": {"kind": "app", "app": "Test"}, "task": None, "attachments": [], "actions": []}


def edit(**kw):
    return {**BASE, **kw}


def merged(mine, theirs, base=BASE):
    return hub_merge.merge_msg(dict(base), mine, theirs)


class MergeTest(unittest.TestCase):
    def test_read_here_archived_there_is_both(self):
        out = merged(edit(read="2026-12-02T13:00:00+02:00"), edit(archived_at="2026-12-02T13:05:00+02:00"))
        self.assertEqual((out["read"], out["archived_at"]),
                         ("2026-12-02T13:00:00+02:00", "2026-12-02T13:05:00+02:00"))

    def test_read_on_both_keeps_the_first_time(self):
        out = merged(edit(read="2026-12-02T13:10:00+02:00"), edit(read="2026-12-02T13:00:00+02:00"))
        self.assertEqual(out["read"], "2026-12-02T13:00:00+02:00")

    def test_read_wins_over_unread(self):
        base = edit(read="2026-12-02T12:30:00+02:00")
        out = merged(edit(read="2026-12-02T12:30:00+02:00", archived_at="2026-12-02T14:00:00+02:00"),
                     edit(read=None), base)
        self.assertIsNone(out["read"], "unread on one side only is that side's")
        out = merged(edit(read="2026-12-02T13:00:00+02:00"), edit(read=None, title="x"), edit(read="2026-12-02T12:00"))
        self.assertEqual(out["read"], "2026-12-02T13:00:00+02:00", "both changed: read wins")

    def test_unarchived_on_one_side_only_comes_back(self):
        base = edit(archived_at="2026-12-02T13:00:00+02:00")
        out = merged(edit(archived_at=None), base, base)
        self.assertIsNone(out["archived_at"])

    def test_an_update_is_news_again_over_a_read_elsewhere(self):
        update = edit(body="Failed after all", updated="2026-12-02T14:00:00+02:00",
                      attachments=[{"name": "log.txt", "type": "text/plain", "size": 3}])
        out = merged(edit(read="2026-12-02T13:00:00+02:00"), update)
        self.assertEqual((out["body"], out["read"]), ("Failed after all", None))
        self.assertEqual(out["attachments"][0]["name"], "log.txt")

    def test_two_updates_newer_whole(self):
        a = edit(title="A", body="a", updated="2026-12-02T14:00:00+02:00")
        b = edit(title="B", body="b", updated="2026-12-02T15:00:00+02:00")
        out = merged(a, b)
        self.assertEqual((out["title"], out["body"]), ("B", "b"))
        self.assertEqual(merged(b, a)["title"], "B", "the same answer on either computer")

    def test_made_number_wins(self):
        out = merged(edit(made=4100), edit(read="2026-12-02T13:00:00+02:00"))
        self.assertEqual(out["made"], 4100)

    def test_same_answer_on_both_computers(self):
        a = edit(read="2026-12-02T13:00:00+02:00", archived_at="2026-12-02T13:01:00+02:00")
        b = edit(read="2026-12-02T12:59:00+02:00", made=7)
        self.assertEqual(merged(a, b), merged(b, a))

    def test_bytes_and_a_broken_side(self):
        enc = lambda m: json.dumps(m).encode()      # noqa: E731
        out = hub_merge.merge(enc(BASE), enc(edit(read="r")), enc(edit(archived_at="x")))
        self.assertEqual(json.loads(out)["read"], "r")
        self.assertEqual(list(json.loads(out))[:3], ["v", "id", "title"], "the file's order is kept")
        self.assertIsNone(hub_merge.merge(enc(BASE), b"{", enc(BASE)))


if __name__ == "__main__":
    unittest.main()
