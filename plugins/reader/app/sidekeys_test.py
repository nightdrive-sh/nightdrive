#!/usr/bin/env python3
"""The keys between the page and the sidebar (#5664), the window itself (feedspage_test.py's harness): ← and h from the
list, or from the left edge of the front page's first page, go to the sidebar, where j k open the row below or above
and keep the keys, and → l come back; on a later page ← still turns back. ↓ ↑ turn the front page too (#6102). A hidden sidebar takes no keys, a panel
opened from the sidebar gives them back to it, and going through the feeds there marks no story read."""

import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import feedspage_test as base  # noqa: E402


class SideKeys(base.FeedsPage):
    # The harness only: its own tests run in their file
    test_1_sidebar_and_page = test_2_open_and_back = test_3_pick_follows_reorder = test_4_marks_and_remove = None

    def place(self):
        return json.loads(self.call("place"))

    def press(self, *names):
        for n in names:
            self.call("key", n)
        return self.place()

    def settle(self, test, seconds=5):
        end = time.time() + seconds
        while True:
            p = self.place()
            if test(p) or time.time() > end:
                return p
            time.sleep(0.05)

    def start(self, as_list, source=0):
        self.call("sidebar", "true")
        self.call("layout", "true" if as_list else "false")
        self.call("source", source)
        p = self.settle(lambda p: p["front"] and p["list"] == as_list and p["pages"] > 0)
        self.assertTrue(p["front"] and not p["side"], p)

    def test_list_to_the_sidebar_and_back(self):
        for left, right in (("Left", "Right"), ("h", "l")):
            self.start(True)
            self.press("j")
            p = self.press(left)
            self.assertTrue(p["side"], "%s: %s" % (left, p))
            p = self.press(right)
            self.assertTrue(p["front"] and not p["side"], "%s: %s" % (right, p))
            self.assertEqual(p["current"], 1, "the list is where it was")

    def test_front_page(self):
        for left in ("Left", "h"):
            self.start(False)
            p = self.settle(lambda p: p["pages"] > 1)
            self.assertGreater(p["pages"], 1, "a second page to come back from")
            for _ in range(8):
                if self.press("l")["page"] == 1:
                    break
            self.assertEqual(self.place()["page"], 1)
            p = self.press(left)
            self.assertEqual((p["page"], p["side"]), (0, False), "a later page: the page before")
            for _ in range(8):
                p = self.press(left)
                if p["side"]:
                    break
            self.assertTrue(p["side"], p)
            self.assertEqual(p["page"], 0)
            self.assertTrue(self.press("l")["front"])

    def test_down_and_up_turn_the_page(self):
        for down, up in (("Down", "Up"), ("j", "k")):
            self.start(False)
            last = self.settle(lambda p: p["pages"] > 1)["pages"] - 1
            self.assertGreater(last, 0, "a second page to go to")
            self.press("g", "g")
            top = self.place()
            self.assertEqual(self.press(up), top, "nothing over the first page's top row")
            for _ in range(8):
                p = self.press("held " + down)
            self.assertEqual((p["page"], p["side"]), (0, False), "a held one stops at the bottom")
            bottom = p["current"]
            p = self.press(down)
            self.assertEqual((p["page"], p["side"]), (1, False))
            self.assertEqual(self.press("held " + up)["page"], 1, "and at the top")
            p = self.press(up)
            self.assertEqual((p["page"], p["current"]), (0, bottom), "back where it left")
            for _ in range(8 * last + 8):
                p = self.press(down)
            self.assertEqual((p["page"], p["side"]), (last, False))
            self.assertEqual(self.press(down), p, "nothing under the last page's bottom row")

    def test_tab_between_the_sidebar_and_the_page(self):
        for as_list in (True, False):
            self.start(as_list)
            was = self.place()["current"]
            p = self.press("Tab")
            self.assertEqual((p["side"], p["current"]), (True, was), "to the sidebar, not to the next story")
            p = self.press("Tab")
            self.assertEqual((p["front"], p["current"]), (True, was))
        # An article open: to the sidebar and back to it
        self.call("openStory", 0)
        self.assertTrue(self.press("Tab")["side"])
        p = self.press("Tab")
        self.assertEqual((p["side"], p["front"]), (False, False), "back in the article")
        self.call("back")

    def test_through_the_sidebar(self):
        self.make(False)            # what the other tests read is unread again
        self.call("reload")
        self.settle(lambda p: False, 0.5)
        self.start(True)
        self.press("h")
        p = self.press("j")
        self.assertEqual((p["source"], p["side"]), ("Read later", True))
        # Past Feed 00, whose story New's list shows first and may have marked read
        p = self.press("j", "j", "j")
        self.assertEqual((p["source"], p["side"]), ("Feed 02", True))
        # Its story shows beside the list, unread until the keys come to it
        time.sleep(0.6)
        self.assertEqual(self.place()["unread"], 1)
        self.press("l")
        self.assertEqual(self.settle(lambda p: p["unread"] == 0)["unread"], 0)
        self.press("h")
        p = self.press("g", "g", "j", "j")
        self.assertEqual((p["source"], p["side"]), ("Saved", True))
        self.press("G")
        self.assertEqual(self.place()["source"], "Books")
        p = self.press("g", "g")
        self.assertEqual((p["source"], p["side"]), ("New", True))

    def test_hidden_sidebar(self):
        self.start(True)
        self.press("h")
        self.call("sidebar", "false")
        p = self.settle(lambda p: p["front"])
        self.assertTrue(p["front"] and not p["side"], "hidden, it gives the keys back")
        self.assertTrue(self.press("h")["front"])

    def test_a_panel_gives_the_keys_back(self):
        self.start(True, 4)
        self.press("h", "d")
        self.assertNotEqual(self.until(lambda s: s["asking"] != "")["asking"], "")
        time.sleep(0.2)
        self.call("answer", "false")
        p = self.settle(lambda p: p["side"])
        self.assertTrue(p["side"], p)

    def test_a_panel_opened_at_once_marks_nothing_read(self):
        self.start(True, 2)
        self.press("h", "j", "d")       # the preview's timer still runs as the question takes the keys
        time.sleep(0.8)
        self.assertEqual(self.place()["unread"], 1)
        self.call("answer", "false")
        self.assertTrue(self.settle(lambda p: p["side"])["side"])

    def test_esc_closes_the_key_sheet_first(self):
        self.start(True)
        self.press("h")
        self.assertTrue(self.press("?")["sheet"])
        p = self.press("Escape")
        self.assertEqual((p["sheet"], p["side"]), (False, True))
        self.assertTrue(self.press("Escape")["front"])


if __name__ == "__main__":
    unittest.main()
