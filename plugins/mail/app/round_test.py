#!/usr/bin/env python3
"""The timer's round reads the mail again only when something may have changed (Reading.qml's round, #5777): the app
itself, offscreen (writing_app.py), with every notmuch run written down. Run it with `.github/ci/check.py --test`."""

import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from acting_test import Base  # noqa: E402

STATE = "count --lastmod"


@unittest.skipUnless(all(map(shutil.which, ("qs", "notmuch", "openssl", "jq"))), "needs qs, notmuch, openssl and jq")
class Round(Base):
    def setUp(self):
        super().setUp()
        self.calls = self.m.dir / "calls"
        self.fail = self.m.dir / "fail"         # a pattern in it: such a run prints nothing
        self.m.stub("notmuch", f'#!/bin/bash\nprintf "%s\\n" "$*" >> {self.calls}\n'
                               f'[[ -s {self.fail} && "$*" == *"$(<{self.fail})"* ]] && exit 1\n'
                               f'exec {shutil.which("notmuch")} "$@"\n')
        self.inbox("abc")
        self.round()

    def round(self):
        """The notmuch runs of one round, once all it asked for has come"""
        self.calls.write_text("")
        self.m.js("reading.round(); 0")
        self.m.wait(lambda: STATE in self.calls.read_text(), "no round")
        time.sleep(0.5)
        self.still()
        return self.calls.read_text().splitlines()

    def test_nothing_new(self):
        calls = self.round()
        self.assertEqual(len(calls), 1, calls)
        self.assertTrue(calls[0].startswith(STATE))

    def test_what_came_and_went(self):
        self.mail("d", minute=50, tags=("+inbox", "+unread"))
        self.assertGreater(len(self.round()), 1)
        self.assertEqual(self.rows(), "dabc")
        self.assertEqual(self.m.js("[win.unreadCounts[0], win.inboxUnread.two, win.inboxUnread.one]"), [1, 1, 0])
        self.assertEqual(len(self.round()), 1)
        # Deleted on a phone: notmuch's revision stays the same, only the number of messages changes
        for p in (self.m.root / "two/INBOX").glob("*/*"):
            if "Subject: c" in p.read_text():
                p.unlink()
        self.m.notmuch("new", "--quiet")
        self.assertGreater(len(self.round()), 1)
        self.assertEqual(self.rows(), "dab")

    def test_a_read_that_failed_is_tried_again(self):
        for run in ("search --format=json", "count --batch"):
            self.m.notmuch("tag", "+x", "--", "*")
            self.m.notmuch("tag", "-x", "--", "*")
            self.fail.write_text(run)
            self.round()
            self.m.until("reading.stamp === ''")
            self.fail.write_text("")
            self.assertEqual(self.rows(), "abc")
            self.assertGreater(len(self.round()), 1, run)
            self.assertEqual(len(self.round()), 1, run)

    def test_what_else_failed_is_tried_again(self):
        # The folder a search of all folders found a thread in
        self.m.js("win.search.text = 'subject:b'; win.searchAgain(); 0")
        self.still()
        self.round()
        self.assertNotEqual(self.m.js("reading.stamp"), "")
        self.fail.write_text("search --format=json --output=threads")
        self.m.js("win.reload(true); 0")
        self.m.until("reading.stamp === ''")
        self.still()
        self.fail.write_text("")
        self.round()
        self.assertEqual(self.m.js("win.threads.map(t => t.home)"), ["INBOX"])
        # A message window's count
        self.m.js("win.openWindow(0); 0")
        time.sleep(1)
        self.fail.write_text("count --output=messages thread:")
        self.m.js("reading.stamp = 'x'; win.reloaded(); 0")
        self.m.until("reading.stamp === ''")

    def test_a_search_by_date_is_always_read(self):
        self.m.js("win.search.text = 'date:2020..'; win.searchAgain(); 0")
        self.still()
        self.assertGreater(len(self.round()), 1)
        self.assertGreater(len(self.round()), 1)

    def test_the_day_changes_the_rows(self):
        self.m.js("reading.stamp = reading.stamp.replace(/\\n[^\\n]*/, '\\nyesterday'); 0")
        self.assertGreater(len(self.round()), 1)
        # The same rows make no new model; a new day under their dates does
        self.assertTrue(self.m.js("(() => { const t = win.threads; win.setThreads(JSON.parse(JSON.stringify(t)), true); return win.threads === t })()"))
        self.assertFalse(self.m.js("(() => { const t = win.threads; win.listDay = 'x'; win.setThreads(JSON.parse(JSON.stringify(t)), true); return win.threads === t })()"))

    def test_a_search_asks_for_no_counts_and_drops_none(self):
        self.m.notmuch("tag", "+unread", "--", "subject:b")
        self.m.stub("notmuch", (self.m.bin / "notmuch").read_text().replace("exec ", '[[ $1 == count ]] && sleep 1\nexec '))
        self.calls.write_text("")
        self.m.js("win.reload(true); win.search.text = 'a'; win.searchAgain(); 0")
        self.m.until("win.unreadCounts[0] === 1")
        self.assertEqual(self.calls.read_text().count("count --batch"), 2)

    def test_the_bars_buttons_stay(self):
        # Another thread of the same folder makes none of the bar's buttons anew
        same = "(() => { const b = reader.barActions; win.open(%d); return b === reader.barActions })()"
        self.assertTrue(self.m.js(same % 1))
        self.m.until("win.messages.length && win.messages[0].subject === 'b'")
        self.assertTrue(self.m.js(same % 2))
        self.m.js("win.pickFolder(3); 0")
        self.still()
        self.assertFalse(self.m.js("reader.actions.some(a => a.id === 'archive')"))


if __name__ == "__main__":
    unittest.main()
