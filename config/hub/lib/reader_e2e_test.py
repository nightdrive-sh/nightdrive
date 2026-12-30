"""Reader between two devices through the real Hub (#6375): what reader_sync_test.py does with the one in memory, for the
cases that make, merge and delete files. Shows that the Hub's server needs nothing for the collection.

Needs the Hub's checkout (~/Projects/nightdrive-hub, or NIGHTDRIVE_HUB_SRC); skips itself without (CI).

    .github/ci/check.py --test config/hub/lib/reader_e2e_test.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e2e_test  # noqa: E402
import readercase  # noqa: E402
from readercase import BLOG, NEWS, ONE, TWO, feed_id  # noqa: E402


@unittest.skipUnless(os.path.isdir(os.path.join(e2e_test.SRC, "hub")), "needs the Hub's checkout (%s)" % e2e_test.SRC)
class RealHubTest(readercase.Case):
    def start_hub(self):
        url, stop = e2e_test.start()
        self.addCleanup(stop)
        return url

    def test_changed_on_both_and_taken_back(self):
        self.start()
        self.ra("seen", ONE[0])
        self.ra("save", TWO[0])
        self.ra.text(TWO[0], "Its text.")
        self.ra("rename", feed_id(BLOG), "My blog")
        self.rb("later", TWO[0])
        self.rb("remove", feed_id(NEWS))
        self.round()
        for r in (self.ra, self.rb):
            self.assertEqual(r.names(), ["My blog"])
            self.assertEqual([r.listed("saved"), r.listed("read-later")], [["two"], ["two"]])
        self.rb("unsave", TWO[0])
        self.ra("unlater", TWO[0])
        self.round()
        for r in (self.ra, self.rb):
            self.assertEqual([r.listed("saved"), r.listed("read-later")], [[], []])
            self.assertEqual([f for _, _, names in os.walk(r.folder) for f in names if f.startswith(TWO[0])], [])


if __name__ == "__main__":
    unittest.main()
