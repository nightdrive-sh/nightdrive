#!/usr/bin/env python3
"""Reader's place (place_test.py, whose window and data this has) where it is easily missed (#5904): a tall picture at the
top of the page or the pane, and what the user does before it is all back."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2] / "config/quickshell/kit"), str(HERE)]
import place_test  # noqa: E402
from placeapp import until  # noqa: E402


class Portrait(place_test.Data):
    """A tall picture stands among the text's blocks, and may be what a page or the pane opens with"""
    go = "win.pickSource(win.sourceOf(store.feeds[1].id))"

    def make(self):
        super().make()
        (self.root / "home/tall.jpg").touch()
        self.data("""
import sys
sys.path.insert(0, sys.argv[1])
import store
items = store.load(store.ITEMS, {})
for x in items.values():
    x["image"] = {"path": sys.argv[2], "w": 600, "h": 900}
    # A first paragraph that leaves no room for the picture on the first page
    text = store.load(store.content_path(x["id"]), {})
    text["blocks"][0]["h"] *= 3
    store.save(store.content_path(x["id"]), text)
store.save(store.ITEMS, items)
""", str(self.root / "home/tall.jpg"))

    def there(self, now):
        return now["source"] == "Feed 1"

    def test_a_page_that_opens_with_it(self):
        self.went()
        self.ipc("open", "4")
        self.still()
        self.ipc("page", "1")
        was = self.still()
        self.assertEqual(was["at"][2:], [1, True], was)
        self.restart()
        self.back(was)

    def test_the_pane_in_the_middle_of_it(self):
        self.went()
        self.ipc("paneTo", "1", "150")
        was = self.still()
        self.assertEqual(was["pane"], [1, 150, True])
        self.restart()
        self.back(was)


class Meanwhile(place_test.Data):
    """What the user does before it is all back is where they are, and nothing is read on the way"""
    go = 'win.pickSource(win.sourceOf("books")); win.openBook(win.shelf[0])'

    def there(self, now):
        return now["book"] == "Winter"

    def loaded(self):
        """Started with a library that takes its time: the stories are there, the book isn't"""
        (self.root / "home/slow").touch()
        self.launch()
        self.assertTrue(until(lambda: self.read().get("count")), self.log())

    def test_a_slow_library_reads_nothing_on_the_way(self):
        was = self.went()
        self.restart()
        before = self.marks()
        self.loaded()
        self.assertEqual(self.read()["book"], "")
        self.assertTrue(until(lambda: self.read()["book"] == "Winter"), self.read())
        self.assertEqual(self.still()["book"], was["book"])
        self.assertEqual(self.marks(), before)

    def test_a_story_opened_before_the_book_is_back(self):
        self.went()
        self.restart()
        self.loaded()
        self.ipc("open", "3")
        now = self.still(3.5)
        self.assertTrue(now["open"].startswith("Story"), now)
        self.assertEqual((now["book"], now["source"]), ("", "New"))

    def test_another_feed_at_once_starts_at_its_top(self):
        self.start()
        self.ipc("source", "4", target="reader")
        self.still()
        self.ipc("scroll", "1500")
        self.assertTrue(until(lambda: self.read()["top"]["row"] > 8), self.read())
        self.restart()
        self.launch()
        self.assertTrue(until(lambda: (self.read().get("top") or {}).get("row", 0) > 8), self.log())
        self.ipc("source", "5", target="reader")
        now = self.still()
        self.assertEqual((now["source"], now["top"]["row"], now["top"]["dy"]), ("Feed 2", 0, 0))


class Scrolling(place_test.Data):
    go = "win.pickSource(win.sourceOf(store.feeds[1].id))"

    def there(self, now):
        return now["source"] == "Feed 1"

    def test_a_scroll_just_as_a_view_comes_stays(self):
        """The list is laid out a moment after a view: the pick, in sight until then, took a scroll in between back (#6167)"""
        self.went()
        self.ipc("scrollInAView", "1200")
        self.assertGreater(self.still()["top"]["row"], 8)


if __name__ == "__main__":
    unittest.main()
