#!/usr/bin/env python3
"""What the Hub's sync brought shows in an open window (#6375): the sync changes Reader's files and runs `reader synced`,
and a story read and a feed removed on another device are so here with nothing pressed. Run as mousenav_test.py runs
Reader (a copy in Quickshell offscreen on a throwaway home), with the reader command beside it."""

import os
import shutil
import subprocess
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mousenav_test  # noqa: E402  (its window, home and steps)
sys.path.append(str(mousenav_test.HERE.parents[2] / "config/quickshell/kit"))
from waituntil import until  # noqa: E402

# As a sync leaves them: another device's change in the Hub's folder, taken in by the exchange (reader_rule.py)
CHANGE = r"""
import sys
sys.path.insert(0, sys.argv[1])
import merge, store, synced
iid = store.item_id(store.feeds()[0]["id"], "story0")
synced.exchange()
d = synced._read(merge.FEEDS)
d["feeds"][store.feeds()[2]["id"]].update(on=False, at=9e14)
synced._write(merge.FEEDS, merge.dump(d))
synced._write(merge.marks_path(iid), merge.dump({"v": 1, "marks": {iid: {"read": [5, 9e14]}}}))
assert synced.exchange()["changed"]
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Synced(unittest.TestCase):
    setUp = mousenav_test.MouseNav.setUp
    play = mousenav_test.MouseNav.play

    def test_an_open_window_shows_what_came(self):
        shown = self.tmp / "shown"
        shutil.copytree(mousenav_test.HERE.parent / "bin", self.tmp / "reader/bin")
        said = []
        # The live service starts before the desktop and knows another display than the window's (none)
        service = {**self.env, "WAYLAND_DISPLAY": "wayland-other"}

        def sync():
            until(shown.exists)
            subprocess.run(["python3", "-I", "-c", CHANGE, str(mousenav_test.LIB)], env=self.env, check=True, timeout=30)
            said.append(subprocess.run([str(self.tmp / "reader/bin/reader"), "synced"], env=service, capture_output=True,
                                       text=True, timeout=30))
        other = threading.Thread(target=sync)
        other.start()
        out = self.play('''
            const read = () => store.items.filter(x => x.read).map(x => x.title)
            then(() => true, () => { out.before = [read(), store.feeds.length]; Quickshell.execDetached(["touch", "%s"]) })
            then(() => store.feeds.length === 2, () => { out.after = [read(), store.feeds.map(f => f.title)] })''' % shown)
        other.join(30)
        self.assertEqual((said[0].returncode, said[0].stderr), (0, ""))
        self.assertEqual(out, {"before": [[], 3], "after": [["Story 0.0"], ["Feed 0", "Feed 1"]]})


if __name__ == "__main__":
    unittest.main()
