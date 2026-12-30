"""Reader's files lost, broken or edited by hand on one of two devices (reader_rule.py, #6375; the devices: readercase.py):
nothing goes from the other, and what was lost comes back from it.

    .github/ci/check.py --test config/hub/lib/reader_lost_sync_test.py
"""
import hashlib
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from readercase import NEWS, ONE, TWO, Case, feed_id  # noqa: E402


class LostTest(Case):
    def lose(self, r, what):
        for path in what:
            (shutil.rmtree if os.path.isdir(path) else os.unlink)(path)

    def test_a_lost_file_takes_nothing_from_the_other(self):
        self.start()
        self.ra("seen", ONE[0])
        self.ra("save", TWO[0])
        self.ra.text(TWO[0], "Its text.")
        self.round()
        r = self.rb
        data = os.path.dirname(r.state)
        for what in ([r.feeds], [r.state], [r.items], [r.folder], [r.feeds, r.state], [r.state, r.folder],
                     [r.feeds, data, r.folder]):
            with self.subTest(lost=[os.path.basename(p) for p in what]):
                self.lose(r, what)
                self.round()
                for x in self.both():
                    self.assertEqual(x.names(), ["news", "blog"])
                    self.assertEqual(x.listed("saved"), ["two"])
                    self.assertIn(ONE[0], x.read(x.state)["read"])

    def test_files_cut_off_come_back(self):
        """Left empty by a power cut, the sync's own and Reader's: as if lost."""
        self.start()
        self.ra("seen", ONE[0])
        self.ra("save", TWO[0])
        self.ra.text(TWO[0], "Its text.")
        self.round()
        r, saved = self.rb, os.path.join(self.rb.home, ".local/share/reader/saved/%s.json" % TWO[0])
        folder = [os.path.join(d, n) for d, _, names in os.walk(r.folder) for n in names if n.endswith(".json")]
        self.assertEqual(len(folder), 5)            # the feeds, two stories' marks, a story and its text
        for path in folder + [r.feeds, r.state, r.items, saved]:
            r.write(path, "")
        self.round()
        for x in self.both():
            self.assertEqual((x.names(), x.listed("saved")), (["news", "blog"], ["two"]))
            self.assertIn(ONE[0], x.read(x.state)["read"])
        self.assertEqual(r.read(saved)["blocks"], [{"t": "p", "h": "Its text."}])

    def test_a_change_after_the_loss_keeps_the_others(self):
        """The lost file made again by a command, before any sync has mended it."""
        self.start()
        self.ra("seen", ONE[0])
        self.ra("save", ONE[0])
        self.round()
        self.lose(self.rb, [self.rb.feeds, self.rb.state, self.rb.folder])
        self.rb("save", TWO[0])
        self.rb.write(self.rb.feeds, {"feeds": [{"url": "https://third.invalid/feed", "title": "third"}]})
        self.round()
        for x in self.both():
            self.assertEqual(sorted(x.names()), ["blog", "news", "third"])
            self.assertEqual([x.marked("read"), x.marked("saved")], [["one"], ["one", "two"]])

    def test_the_feeds_file_edited_by_hand(self):
        self.start()
        self.rb.subscribed("https://third.invalid/feed", NEWS)      # one in, one out
        self.round()
        for r in self.both():
            self.assertEqual(sorted(r.names()), ["news", "third"])
        self.rb.write(self.rb.feeds, '{"feeds": [half')             # being written
        self.ra("remove", feed_id(NEWS))
        self.round()
        with open(self.rb.feeds) as f:
            self.assertEqual(f.read(), '{"feeds": [half')
        self.assertEqual(self.ra.names(), ["third"])
        self.rb.subscribed("https://third.invalid/feed", NEWS)      # mended, as it was
        self.round()
        for r in self.both():
            self.assertEqual(r.names(), ["third"])

    def test_a_file_that_isnt_one_goes_nowhere(self):
        self.start()
        self.ra("seen", ONE[0])
        self.round()
        shard = "marks/%s.json" % ONE[0][:2]
        with self.hub.mem.lock:         # as another client, a broken one, would have left it
            body = b'{"marks": {"../x": {"read": [1, 1]}}}'
            self.hub.mem.version += 1
            self.hub.mem.files[("reader", shard)] = {"version": self.hub.mem.version, "deleted": False, "body": body,
                                                     "hash": hashlib.sha256(body).hexdigest()}
        r = self.b.sync()["collections"]["reader"]
        self.assertIn(shard, r["skipped"])
        self.assertEqual(self.rb.marked("read"), ["one"])


if __name__ == "__main__":
    unittest.main()
