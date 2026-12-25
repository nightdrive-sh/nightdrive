#!/usr/bin/env python3
"""Podcasts' place over a crash, a restart and the user's close (PodKeep.qml, #5906; kit/placeapp.py runs it): an episode
opened from its podcast's page with the way back, the page's scroll, and a search that isn't asked of the directory again. The podcasts command is
a stand-in: no feed, no sound, no network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

CLI = r'''
import json, os, select, sys
a = sys.argv[1:]
with open(os.path.expanduser("~/asked"), "a") as f:
    f.write(" ".join(a) + "\n")
gone = os.path.exists(os.path.expanduser("~/gone"))
def episode(p, i):
    return {"id": f"p{p}/{i}", "podcast": f"Podcast {p}", "title": f"Episode {p}-{i:02}", "about": "Words.\n\n" * 60, "url": "", "secs": 600,
            "published": 1700000000 - i * 90000, "image": "", "place": 0, "played": False, "queued": False, "by": "", "at": 0}
def podcast(p):
    return {"id": f"p{p}", "title": f"Podcast {p}", "author": "", "about": "About it. " * 30, "image": "", "feed": f"http://127.0.0.1:9/{p}", "subscribed": True,
            "episodes": 60, "latest": 1700000000, "error": ""}
if a[0] == "watch":
    out = select.poll()         # until the window that reads it has gone, or each start leaves one running (#5963)
    out.register(1, 0)
    out.poll()
elif a[0] == "search":
    print(json.dumps([dict(podcast(i), id=f"f{i}", title=f"Found {i}", subscribed=False) for i in range(40)]))
elif "--view" in a:
    shown = a[a.index("--view") + 1] if a.index("--view") + 1 < len(a) else ""
    ps = [podcast(p) for p in range(3) if not (gone and p == 1)]
    page = next((dict(p, items=[episode(p["id"][1:], i) for i in range(60)]) for p in ps if p["id"] == shown), None)
    print(json.dumps({"host": "desk", "podcasts": ps, "new": [episode(0, i) for i in range(5)], "queue": [], "downloads": {}, "also": {}, "page": page, "now": None}))
else:
    print("{}")
'''


class Data(placeapp.Base):
    name = "podcasts"
    go = ""

    @property
    def fields(self):
        return """
            function read(): string {
                const l = win.finder ? win.finder.list : list_
                return JSON.stringify({ ready: keep.live && store_.ready, view: win.view, podcast: win.view === "podcast" ? win.podcast.title || "" : "",
                    episode: win.view === "episode" ? win.episode.title : "", trail: places.trail.map(t => t.view), count: win.rows.length, index: win.index,
                    top: win.view === "episode" ? -1 : l.indexAt(60, l.contentY + 3), y: win.view === "episode" ? Math.round(page_.contentY) : 0, words: search_.field.text }) }
            function go(): void { """ + self.go + """ }
            function row(i: int, top: int): void { win.pickRow(i); (win.finder ? win.finder.list : list_).positionViewAtIndex(top, ListView.Beginning) }
            function open(i: int): void { win.openRow(win.rows[i]) }
            function scroll(y: int): void { page_.contentY = y }
            function back(): void { win.back() }
            function shut(): void { win.closed() }"""

    def make(self):
        top = self.plugin("podcasts")
        (top / "lib").unlink()
        (top / "lib").mkdir()
        (top / "lib/cli.py").write_text(CLI)
        (top / "lib/mpris.py").write_text("")
        self.probe()


class Podcast(Data, placeapp.Case):
    """A podcast's page, a row picked and scrolled to"""
    go = "win.openPodcastOf({ id: 'p1/0' }); places.trail = []"

    def there(self, now):
        return (now.get("view"), now.get("podcast"), now.get("count")) == ("podcast", "Podcast 1", 60)

    def went(self):
        super().went()
        self.ipc("row", "30", "27")
        now = self.still()
        self.assertEqual((now["index"], now["top"]), (30, 27))
        return now

    def rest(self, now):
        return (now["view"], now["podcast"], now["index"], now["top"]) == ("podcast", "Podcast 1", -1, -1)

    def test_an_episode_and_the_way_back(self):
        self.went()
        self.ipc("open", "30")
        self.assertTrue(until(lambda: self.read()["episode"] == "Episode 1-30"))
        self.ipc("scroll", "300")
        was = self.still()
        self.assertEqual((was["y"], was["trail"]), (300, ["podcast"]))
        self.restart()
        self.back(was)
        self.ipc("back")
        now = self.still()
        self.assertEqual((now["view"], now["podcast"], now["index"]), ("podcast", "Podcast 1", 30))
        self.assertNotIn("show ", (self.root / "home/asked").read_text(), "from the files, not its feed")

    def test_unsubscribed_on_another_device_meanwhile(self):
        self.went()
        self.ipc("shut")
        self.ended()
        (self.root / "home/gone").touch()
        self.start()
        now = self.still()
        self.assertEqual((now["view"], now["count"]), ("new", 5))

    def test_a_page_asked_for_at_the_start(self):
        self.went()
        self.restart()
        self.launch()
        self.assertTrue(until(lambda: self.read() and (self.ipc("go", "0", target="podcasts"), True)[1]))
        self.assertNotEqual(self.still()["view"], "podcast")


class Search(Data, placeapp.Round):
    go = "win.search(); search_.field.text = 'boats'; search_.look()"

    def there(self, now):
        return (now.get("view"), now.get("count")) == ("search", 40)

    def went(self):
        super().went()
        self.ipc("row", "20", "15")
        now = self.still()
        self.assertEqual((now["index"], now["top"]), (20, 15))
        return now

    def back(self, was):
        super().back(was)
        self.assertEqual((self.root / "home/asked").read_text().count("search "), 1)

    def rest(self, now):
        return (now["view"], now["count"], now["words"]) == ("search", 0, "")


if __name__ == "__main__":
    unittest.main()
