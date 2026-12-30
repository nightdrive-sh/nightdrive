"""Reader between two devices through a Hub (reader_rule.py, #6375; the devices: readercase.py). What is read, saved, put in
Read later, subscribed to or removed on one is so on the other, also when both changed something before they synced; what
was taken away doesn't come back. A lost file: reader_lost_sync_test.py.

    .github/ci/check.py --test config/hub/lib/reader_sync_test.py
"""
import json
import os
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../quickshell/kit"))
from waituntil import until  # noqa: E402
from readercase import BLOG, NEWS, OLD, ONE, READER, TWO, Case, feed_id  # noqa: E402


class SyncTest(Case):
    def test_marks_go_over_and_back(self):
        self.start()
        self.ra("opened", ONE[0])
        self.ra("later", TWO[0])
        self.ra("save", TWO[0])
        self.round()
        self.assertEqual([self.rb.marked(k) for k in ("read", "later", "saved")], [["one"], ["two"], ["two"]])
        self.rb("unseen", ONE[0])
        self.rb("unlater", TWO[0])
        self.rb("unsave", TWO[0])
        self.round()
        for r in self.both():
            self.assertEqual([r.marked(k) for k in ("read", "later", "saved")], [[], [], []])
        self.assertEqual([p for p in self.hub.live("reader") if p.startswith(("stories/", "texts/"))], [])

    def test_a_feed_removed_doesnt_come_back(self):
        self.start()
        self.ra("save", ONE[0])
        self.round()
        self.rb("remove", feed_id(NEWS))
        self.ra("rename", feed_id(NEWS), "The News")        # meanwhile: a name isn't a subscription
        self.round()
        for r in self.both():
            self.assertEqual(r.names(), ["blog"])
            self.assertEqual(sorted(r.read(r.items)), [ONE[0]])         # what was saved stays

    def test_changed_on_both_before_they_synced(self):
        self.start()
        self.ra("seen", ONE[0])
        self.ra("rename", feed_id(BLOG), "My blog")
        self.ra("save", ONE[0])
        self.rb("seen", ONE[0])
        self.rb("unseen", ONE[0])                           # later than a's
        self.rb("later", TWO[0])
        self.rb("remove", feed_id(NEWS))
        self.round()
        for r in self.both():
            self.assertEqual(r.names(), ["My blog"])
            self.assertEqual([r.marked(k) for k in ("read", "later", "saved")], [[], ["two"], ["one"]])

    def test_what_each_had_before_joining_stays(self):
        self.ra.subscribed(NEWS)
        self.rb.subscribed(BLOG, NEWS)
        for r in self.both():
            r.has(ONE, TWO)
        old = int(time.time() - 3 * 86400)
        self.ra.write(self.ra.state, {"read": {ONE[0]: old}, "saved": {}, "later": {}, "opens": {feed_id(NEWS): 2}, "gone": {"x": "y"}})
        self.rb.write(self.rb.state, {"read": {}, "saved": {ONE[0]: old}, "later": {TWO[0]: old}, "opens": {feed_id(NEWS): 3}})
        self.join()
        self.round()
        for r in self.both():
            self.assertEqual(sorted(r.names()), ["blog", "news"])
            self.assertEqual([r.marked(k) for k in ("read", "later", "saved")], [["one"], ["two"], ["one"]])
        self.assertEqual(self.ra.names(), self.rb.names())
        self.assertEqual(self.ra.read(self.ra.state)["gone"], {"x": "y"})       # each device's own
        self.assertNotIn("x", json.dumps(self.rb.read(self.rb.state).get("gone", {})))
        self.assertEqual([r.read(r.state)["opens"] for r in self.both()], [{feed_id(NEWS): 2}, {feed_id(NEWS): 3}])
        self.assertEqual([list(r.read(r.state)["opens_elsewhere"].values()) for r in self.both()],
                         [[{feed_id(NEWS): 3}], [{feed_id(NEWS): 2}]])

    def test_a_saved_story_its_feed_no_longer_has(self):
        self.ra.subscribed(NEWS)
        self.ra.has(OLD)
        self.ra("save", OLD[0])
        self.ra.text(OLD[0], "The <b>whole</b> text.", "https://news.invalid/in.jpg")
        self.join()
        self.round()
        self.assertEqual(self.rb.listed("saved"), ["old"])
        it = self.rb.read(self.rb.items)[OLD[0]]
        self.assertEqual((it["image"], it["picture"], it["local"]), (None, OLD[1]["image"]["url"], False))
        kept = self.rb.read(os.path.join(self.rb.home, ".local/share/reader/saved/%s.json" % OLD[0]))
        self.assertEqual(kept, {"source": "page", "blocks": [{"t": "p", "h": "The <b>whole</b> text."},
                                                             {"t": "img", "src": "https://news.invalid/in.jpg", "cap": ""}]})
        self.assertNotIn(b"/nowhere", b"".join(f["body"] for f in self.hub.mem.files.values()))

    def test_a_mark_ahead_of_its_story(self):
        self.start()
        self.rb.write(self.rb.items, {})
        self.ra("seen", ONE[0])
        self.round()
        self.rb.has(ONE)            # fetched here only now
        self.assertEqual(self.rb.marked("read"), ["one"])

    def test_a_clock_behind(self):
        """b's clock is a day behind: what is done there after a's change still counts."""
        self.start()
        self.ra("seen", ONE[0])
        self.round()
        code = ("import sys,time; sys.path.insert(0, sys.argv[1]); import reader; now = time.time\n"
                "time.time = lambda: now() - 86400\nreader.main(['unseen', sys.argv[2]])")
        subprocess.run([sys.executable, "-I", "-c", code, os.path.dirname(READER), ONE[0]], env=self.b.env, check=True)
        self.round()
        self.assertEqual([r.marked("read") for r in self.both()], [[], []])

    def test_live_sends_a_mark_and_a_hand_edit_at_once(self):
        """`nightdrive hub live` sees a change in Reader's own files, which aren't in the folder it syncs."""
        self.start()
        live = subprocess.Popen([sys.executable, "-I", devices.CLI, "live"], env=self.a.env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, text=True)
        self.addCleanup(live.stderr.close)
        self.addCleanup(live.wait, 30)
        self.addCleanup(live.terminate)
        live.stderr.readline()              # "listening to …": its first sync is under way, its watch next
        shard = "marks/%s.json" % ONE[0][:2]
        self.ra("seen", ONE[0])
        until(lambda: ONE[0].encode() in self.hub.live("reader").get(shard, b""), "the mark on the Hub")
        self.ra.subscribed(NEWS)
        until(lambda: b'"on": false' in self.hub.live("reader")["feeds.json"], "the removed feed on the Hub")
        self.assertIsNone(live.poll())


if __name__ == "__main__":
    unittest.main()
