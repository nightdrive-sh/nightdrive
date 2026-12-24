#!/usr/bin/env python3
"""Reader's place over a crash, a restart and the user's close (ReaderPlace.qml, #5904; kit/placeapp.py runs it): the
feed, the story picked, the list's scroll away from it, and the article open at a page in its middle; the pane beside
the list; the Feeds page; a book. An article or a feed gone meanwhile leaves the list, or New."""
import json
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(HERE)]
import mousenav_test  # noqa: E402
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

STORIES = 40
# Three feeds of forty stories, their titles of one line and of two, each story's text kept as a fetch keeps it
MAKE = r"""
import json, os, sys, time
sys.path.insert(0, sys.argv[1])
import store
store.save_feeds([{"url": "https://feed%d.example/rss" % i, "title": "Feed %d" % i} for i in range(3)])
now, items = int(time.time()), {}
for i, f in enumerate(store.feeds()):
    for n in range(int(sys.argv[2])):
        iid = store.item_id(f["id"], "story%d" % n)
        pub = now - 3600 * (i + 3 * n) - 1800      # not on the hour: none leaves New's three days as a test runs
        items[iid] = {"id": iid, "feed": f["id"], "title": "Story %d.%d" % (i, n) + " and more of its long headline" * (n % 3),
                      "link": "https://feed%d.example/%d" % (i, n), "author": "", "published": pub, "added": pub,
                      "summary": "Words.", "image": None, "words": 3000, "partial": False}
        store.save(store.content_path(iid), {"blocks": [{"t": "p", "h": ("Paragraph %d. " % b) + "Some words of it. " * 30} for b in range(60)], "partial": False})
store.save(store.ITEMS, items)
store.save(store.STATE, {"read": {}})
"""
# reader.py's commands that go to the network do nothing; with ~/slow there the library takes its time
STUB = """#!/bin/sh
for a in "$@"; do case "$a" in fetch|offline|add) exit 0;; library) [ -e "$HOME/slow" ] && sleep 3;; esac; done
exec %s "$@"
"""


class Data(placeapp.Base):
    name = "reader"
    layout = "list"
    go = ""

    @property
    def fields(self):
        return """
            function read(): string {
                const a = article.place(), p = front.preview.place()
                return JSON.stringify({ ready: store.loaded && library.loaded && !lastPlace.kept && store.lastFetch > 0 && !store.keeping, source: win.sourceName, count: win.stories.length,
                    story: (win.stories[front.current] || {}).title || "", top: front.listTop(), page: front.listMode ? 0 : front.page,
                    open: win.reading ? win.reading.title : "", index: win.readingIndex, at: win.reading && a ? [a.b, a.start, article.page, a.pic] : null,
                    pane: front.split && p ? [p.b, p.dy, p.pic] : null, feeds: win.feedsPage ? feedsView.current : -1, fromFeeds: win.fromFeeds,
                    book: win.book ? win.book.title : "", loading: article.loading, sideKeys: win.sideKeyed })
            }
            function go(): void { """ + self.go + """ }
            function page(n: int): void { for (let i = 0; i < n; i++) article.turn(1) }
            function scroll(y: real): void { front.listAt(y) }
            function pane(n: int): void { for (let i = 0; i < n; i++) front.preview.forth(1) }
            function paneTo(b: int, dy: int): void { front.preview.scrollTo(b, dy) }
            function next(): void { win.openNext(1) }
            function open(i: int): void { win.open(i) }
            function closeAll(): void { win.closeAll() }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("reader")
        self.probe()
        # The list's own scroll, as the wheel gives it: the keys' story stays behind
        self.put_in("Front.qml", "    function listTop()", "    function listAt(y) { storyList.contentY = y }\n")
        self.put_in("ArticleView.qml", "    function place()", "    function scrollTo(b, dy) { scroller.toAnchor({ b: b, dy: dy }) }\n")
        stub = self.root / "stub/python3"
        stub.parent.mkdir()
        stub.write_text(STUB % shutil.which("python3"))
        stub.chmod(0o755)
        self.env.update(PATH=f"{stub.parent}:{self.env['PATH']}", XDG_CACHE_HOME=str(self.root / "home/cache"))
        (self.root / "home/config/reader").mkdir(parents=True)
        (self.root / "home/config/reader/settings.json").write_text(json.dumps({"scale": 1.0, "layout": self.layout}))
        books = self.root / "home/Documents/Books"
        books.mkdir(parents=True)
        mousenav_test.make_epub(books / "winter.epub")
        self.data(MAKE, str(STORIES))

    def data(self, code, *args):
        subprocess.run([shutil.which("python3"), "-I", "-c", code, str(ROOT / "plugins/reader/lib"), *args],
                       env=self.env, check=True, timeout=60)

    def there(self, now):
        return True

    def went(self):
        super().went()
        self.settle()
        return self.still()

    def settle(self):
        pass

    def marks(self):
        """The stories read, on the disk"""
        return set(json.loads((self.root / "home/data/reader/state.json").read_text())["read"])

    def back(self, was):
        before = self.marks()
        super().back(was)
        self.assertEqual(self.marks(), before, "putting the place back read a story")


class Article(Data, placeapp.Case):
    """The list scrolled away from its story, an article open at its fourth page"""
    go = "win.pickSource(win.sourceOf(store.feeds[1].id)); win.open(5)"

    def there(self, now):
        return now["open"].startswith("Story 1.5") and not now["loading"]

    def settle(self):
        self.ipc("scroll", "1200")
        self.assertTrue(until(lambda: self.read()["top"]["row"] > 8), self.read())
        self.ipc("page", "3")
        self.assertTrue(until(lambda: self.read()["at"][2] == 3), self.read())

    def rest(self, now):
        return (now["source"], now["open"], now["top"]["row"], now["top"]["dy"], now["count"]) == ("Feed 1", "", 0, 0, STORIES) \
            and now["story"].startswith("Story 1.0")

    def test_a_restart(self):
        was = self.went()
        self.restart()
        self.back(was)
        # And the list under it
        self.ipc("closeAll")
        now = self.still()
        self.assertEqual((now["open"], now["top"], now["story"]), ("", was["top"], was["story"]))

    def test_the_next_story_and_back_to_the_list(self):
        """] in the article that came back moves the list's pick, which is in sight once the list shows"""
        self.went()
        self.restart()
        self.start()
        self.still()
        self.ipc("next")
        self.still()
        self.ipc("closeAll")
        now = self.still()
        self.assertTrue(now["story"].startswith("Story 1.6"), now)
        self.assertLessEqual(now["top"]["row"], 6)

    def test_a_removed_article_leaves_its_list(self):
        was = self.went()
        self.restart()
        self.data("""
import sys
sys.path.insert(0, sys.argv[1])
import store
items = store.load(store.ITEMS, {})
store.save(store.ITEMS, {i: x for i, x in items.items() if not x["title"].startswith("Story 1.5")})
""")
        self.start()
        now = self.still()
        self.assertEqual((now["source"], now["open"], now["count"]), ("Feed 1", "", STORIES - 1))
        self.assertTrue(now["story"].startswith("Story 1.6"), now)      # the one at its row
        self.assertEqual((now["top"]["id"], now["top"]["dy"]), (was["top"]["id"], was["top"]["dy"]))

    def test_a_removed_feed_leaves_new(self):
        self.went()
        self.restart()
        self.data("""
import sys
sys.path.insert(0, sys.argv[1])
import store
store.save_feeds([f for f in store.feeds() if f["title"] != "Feed 1"])
items = store.load(store.ITEMS, {})
store.save(store.ITEMS, {i: x for i, x in items.items() if not x["title"].startswith("Story 1.")})
""")
        self.start()
        now = self.still()
        self.assertEqual((now["source"], now["open"], now["top"]["row"]), ("New", "", 0))


class Portrait(Data, placeapp.Base):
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


class Pane(Data, placeapp.Round):
    """New, its list with the story beside it scrolled down: what was read this time stays in it, dimmed"""
    go = "front.step(7)"

    def there(self, now):
        return now["source"] == "New" and now["pane"] is None and until(lambda: self.kept().get("place", {}).get("read"))

    def settle(self):
        time.sleep(0.5)
        self.ipc("pane", "2")
        self.assertTrue(until(lambda: (self.read()["pane"] or [0])[0] > 1), self.read())
        self.ipc("scroll", "1500")
        self.assertTrue(until(lambda: self.read()["top"]["row"] > 8), self.read())

    def test_what_was_read_keeps_its_row(self):
        """The list at its top, its first stories read: a read one has no score any more, and went to New's end, and
        the list's scroll and the pick after it"""
        self.start()
        self.ipc("source", "0", target="reader")
        self.assertTrue(until(lambda: self.kept().get("place", {}).get("read")), self.kept())
        was = self.still()
        self.assertEqual(was["top"]["row"], 0)
        self.restart()
        self.start()
        self.assertEqual(self.still(), was)

    def rest(self, now):
        return now["source"] == "New" and now["top"]["row"] == 0 and now["pane"] is None


class Cards(Data, placeapp.Round):
    """The front page's cards, turned on"""
    layout = "front"
    go = "win.pickSource(win.sourceOf(store.feeds[2].id)); front.turn(1); front.turn(1)"

    def there(self, now):
        return now["source"] == "Feed 2" and now["page"] == 2

    def went(self):
        self.start()
        self.ipc("source", "5", target="reader")        # its pages are laid out a moment after the feed is picked
        until(lambda: self.read()["source"] == "Feed 2")
        time.sleep(0.5)
        self.ipc("go")
        time.sleep(0.5)
        for _ in range(2):
            if self.read()["page"] < 2:
                self.ipc("turn", "1", target="reader")
        self.assertTrue(until(lambda: self.there(self.read())), self.read())
        return self.still()

    def rest(self, now):
        return (now["source"], now["page"]) == ("Feed 2", 0) and now["story"].startswith("Story 2.0")


class Feeds(Data, placeapp.Round):
    """The Feeds page, its second feed picked: the sidebar's More, which stays after the user's close too"""
    go = "win.openFeeds(); feedsView.pick(1)"

    def there(self, now):
        return now["feeds"] == 1

    def rest(self, now):
        return now["feeds"] == 0


class Meanwhile(Data, placeapp.Base):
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


class Book(Data, placeapp.Round):
    """A book from the shelf, which comes once the library has been read"""
    go = 'win.pickSource(win.sourceOf("books")); win.openBook(win.shelf[0])'

    def there(self, now):
        return now["book"] == "Winter"

    def rest(self, now):
        return (now["source"], now["book"]) == ("Books", "")


if __name__ == "__main__":
    unittest.main()
