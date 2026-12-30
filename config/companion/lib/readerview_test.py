"""The Reader view's server side (readerview.py, #5420): the stories as Reader's own `reader.py view` gives them, cut to
what the page draws (a summary shortened, a picture's path the page's address for it); an article's markup made the
page's HTML with only <b> <i> <br> and http(s) links; a picture only as a plain file of Reader's cache; a mark only a
known one on a story's id, through `reader`. Run on made-up Reader data in a throwaway XDG home (`fixture`, which
webreader_test.py uses too).

    .github/ci/check.py --test config/companion/lib/readerview_test.py
"""
import importlib.util
import json
import os
import struct
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import readerview  # noqa: E402

# Reader's store.py, for its ids: by another name, as Tasks has a store of its own that the server imports (tasklive.py)
sys.path.append(str(readerview.REPO / "plugins/reader/lib"))      # the store's own imports; last, as names meet
_spec = importlib.util.spec_from_file_location("reader_store", readerview.REPO / "plugins/reader/lib/store.py")
store = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(store)


def png(w, h, rgb):
    """A PNG of one colour, made by hand: no PIL in CI"""
    raw = b"".join(b"\0" + bytes(rgb) * w for _ in range(h))
    chunk = lambda kind, data: (struct.pack(">I", len(data)) + kind + data
                                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


FEEDS = [("https://news.example/feed", "Night Desk"), ("https://notes.example/rss", "Field Notes")]
# (key, feed, title, hours ago, picture (w, h, colour) or None, read)
STORIES = [("lead", 0, "City lights switch to amber at night", 2, (800, 400, (200, 120, 60)), False),
           ("walk", 1, "A walk along the old railway", 4, (400, 600, (60, 120, 90)), False),
           ("clock", 0, "Building a clock from a strip of LEDs", 6, None, False),
           ("ferry", 1, "The night ferry gets a new timetable", 9, (600, 400, (70, 90, 160)), False),
           ("old", 0, "Libraries stay open late", 30, None, True)]
TEXT = [{"t": "p", "h": "The first lines, with <b>bold</b>, <i>italics</i> and a <a href=\"https://news.example/x\">link</a>."},
        {"t": "h", "h": "A heading"},
        {"t": "q", "h": "A quote <a href=\"javascript:alert(1)\">bad</a> <img src=x onerror=alert(1)>"},
        {"t": "li", "h": "An item", "n": "•"},
        {"t": "img", "src": "https://news.example/pic.png", "cap": "Its caption"}]


def fixture(root, now=None):
    """Made-up Reader data under root as an XDG home: {"env": XDG variables, "ids": {key: story id}}"""
    now = now or time.time()
    env = {"XDG_CONFIG_HOME": f"{root}/config", "XDG_DATA_HOME": f"{root}/data", "XDG_CACHE_HOME": f"{root}/cache"}
    data, images = Path(env["XDG_DATA_HOME"]) / "reader", Path(env["XDG_CACHE_HOME"]) / "reader/images"
    conf = Path(env["XDG_CONFIG_HOME"]) / "reader"
    for d in (data / "content", images, conf):
        d.mkdir(parents=True, exist_ok=True)
    (conf / "feeds.json").write_text(json.dumps({"feeds": [{"url": u, "title": t} for u, t in FEEDS]}))
    fids = [store.feed_id(u) for u, _ in FEEDS]
    items, ids, read = {}, {}, {}
    for n, (key, f, title, hours, pic, was_read) in enumerate(STORIES):
        iid = store.item_id(fids[f], key)
        ids[key] = iid
        image = None
        if pic:
            path = images / ("%020x.png" % (n + 1))
            path.write_bytes(png(*pic))
            image = {"path": str(path), "w": pic[0], "h": pic[1], "url": "https://news.example/%s.png" % key}
        items[iid] = {"id": iid, "feed": fids[f], "title": title, "link": "https://news.example/" + key,
                      "author": "A. Writer", "published": int(now - hours * 3600), "summary": "Summary of " + title + ". " * 3,
                      "fetched": int(now - hours * 3600), "image": image, "words": 400, "partial": False, "local": False}
        blocks = json.loads(json.dumps(TEXT))
        inner = images / ("%020x.png" % (n + 50))
        inner.write_bytes(png(300, 200, (90, 90, 90)))
        blocks[-1].update(path=str(inner), iw=300, ih=200)
        (data / "content" / (iid + ".json")).write_text(json.dumps({"blocks": blocks, "source": "feed", "imaged": True,
                                                                    "deduped": True}))
        if was_read:
            read[iid] = int(now)
    (data / "items.json").write_text(json.dumps(items))
    (data / "state.json").write_text(json.dumps({"read": read, "saved": {}, "later": {}, "opens": {}}))
    (data / "feeds-state.json").write_text(json.dumps({fid: {"fetched": int(now - 600)} for fid in fids}))
    return {"env": env, "ids": ids}


class ReaderView(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fx = fixture(self.tmp.name)
        self.env = mock.patch.dict(os.environ, self.fx["env"])
        self.env.start()
        # `reader`'s marks without the window: Reader's own commands, with nothing to reload
        fake = Path(self.tmp.name) / "reader"
        fake.write_text('#!/bin/sh\nexec python3 "%s" "$@"\n' % readerview.HELPER)
        fake.chmod(0o755)
        self.cmd = mock.patch.object(readerview, "COMMAND", fake)
        self.cmd.start()

    def tearDown(self):
        self.cmd.stop()
        self.env.stop()
        self.tmp.cleanup()

    def test_view_is_readers_own_cut_to_the_page(self):
        got = readerview.view()
        ids = self.fx["ids"]
        self.assertEqual(["Field Notes", "Night Desk"], sorted(f["title"] for f in got["feeds"]))
        by = {x["id"]: x for x in got["items"]}
        self.assertEqual(len(STORIES), len(by))
        # rank.py's scores: the unread ones of the last three days; the read one none
        self.assertGreater(by[ids["lead"]]["score"], 0)
        self.assertEqual(0, by[ids["old"]]["score"])
        self.assertTrue(by[ids["old"]]["read"])
        self.assertEqual("/api/reader/img/%020x.png" % 1, by[ids["lead"]]["image"]["url"])
        self.assertEqual((800, 400), (by[ids["lead"]]["image"]["w"], by[ids["lead"]]["image"]["h"]))
        self.assertIsNone(by[ids["clock"]]["image"])
        self.assertNotIn("path", json.dumps(got))                          # no path of the computer's in it
        self.assertFalse(got["fetching"])

    def test_since_answers_same_until_a_change(self):
        first = readerview.view()
        same = readerview.view(first["version"])
        self.assertEqual({"same", "version", "now", "fetching"}, set(same))
        self.assertEqual((True, first["version"], False), (same["same"], same["version"], same["fetching"]))
        self.assertGreaterEqual(same["now"], first["now"])          # the page's stale() reads the time from it
        readerview.mark("later", self.fx["ids"]["walk"])
        again = readerview.view(first["version"])
        self.assertNotIn("same", again)
        self.assertTrue(next(x for x in again["items"] if x["id"] == self.fx["ids"]["walk"])["later"])

    def test_marks(self):
        ids = self.fx["ids"]
        readerview.mark("opened", ids["lead"])
        readerview.mark("save", ids["clock"])
        by = {x["id"]: x for x in readerview.view()["items"]}
        self.assertTrue(by[ids["lead"]]["read"])
        self.assertEqual(0, by[ids["lead"]]["score"])
        self.assertTrue(by[ids["clock"]]["saved"])
        state = json.loads((Path(self.fx["env"]["XDG_DATA_HOME"]) / "reader/state.json").read_text())
        self.assertEqual(1, sum(state["opens"].values()))                  # the open counts for the feed's rank
        for what, iid in (("delete", ids["lead"]), ("seen", "../../etc"), ("seen", ""), ("later", "zz" * 8)):
            with self.assertRaises(readerview.Error):
                readerview.mark(what, iid)
        self.assertEqual(400, readerview.post("delete", {"id": ids["lead"]})[0])
        self.assertEqual(409, readerview.post("save", {"id": ids["lead"]}, demo=True)[0])

    def test_article_markup_is_the_pages_own(self):
        got = readerview.article(self.fx["ids"]["lead"])
        b = got["blocks"]
        self.assertEqual(["p", "h", "q", "li", "img"], [x["t"] for x in b])
        self.assertEqual('The first lines, with <b>bold</b>, <i>italics</i> and a <a href="https://news.example/x" '
                         'target="_blank" rel="noopener noreferrer">link</a>.', b[0]["h"])
        # a javascript: link keeps its words, not its link; any other tag is text
        self.assertEqual("A quote bad ", b[2]["h"])
        self.assertEqual({"t": "img", "src": "/api/reader/img/%020x.png" % 50, "w": 300, "h": 200, "cap": "Its caption"}, b[4])
        self.assertEqual("/api/reader/img/%020x.png" % 1, got["image"]["url"])
        with self.assertRaises(readerview.Error):
            readerview.article("../items")

    def test_inline(self):
        self.assertEqual("&lt;script&gt;x", readerview.inline("&lt;script&gt;x"))
        self.assertEqual("a<b>b<i>c</i></b>", readerview.inline("a<b>b<i>c</b>"))        # closed whole
        self.assertEqual("x<br>y", readerview.inline("x<br/>y"))
        self.assertTrue(readerview.inline('<a href=\'https://e.x/?a=1&b="\'>l</a>').startswith('<a href="https://e.x/?a=1&amp;b=&quot;"'))
        self.assertEqual("<b>x</b>", readerview.inline("<strong onclick=y>x</strong>"))

    def test_pictures_only_from_the_cache(self):
        folder = readerview.image_dir()
        path, ctype = readerview.image_file("%020x.png" % 1)
        self.assertEqual((str(folder / ("%020x.png" % 1)), "image/png"), (path, ctype))
        secret = Path(self.tmp.name) / "secret.png"
        secret.write_bytes(b"secret")
        os.symlink(secret, folder / ("%020x.png" % 99))
        for name in ("%020x.png" % 99, "../../secret.png", "%020x.svg" % 1, "%020x.png" % 77, "", ".png"):
            self.assertIsNone(readerview.image_file(name), name)
        self.assertIsNone(readerview.image_url(str(secret)))
        self.assertIsNone(readerview.image_url(None))

    def test_get_routes(self):
        ids = self.fx["ids"]
        self.assertEqual(200, readerview.get([], {})[0])
        code, (path, ctype) = readerview.get(["img", "%020x.png" % 1], {})
        self.assertEqual((200, "image/png"), (code, ctype))
        self.assertEqual(404, readerview.get(["img", "nope.png"], {})[0])
        self.assertEqual(200, readerview.get(["article", ids["clock"]], {})[0])
        self.assertEqual(404, readerview.get(["article", "../x"], {})[0])
        self.assertEqual(404, readerview.get(["what"], {})[0])

    def test_demo(self):
        got = readerview.get([], {}, demo=True, now=time.time())[1]
        self.assertEqual(7, len(got["items"]))
        self.assertTrue(all(x["image"] is None for x in got["items"]))
        self.assertEqual(200, readerview.get(["article", "a1"], {}, demo=True)[0])
        self.assertEqual(409, readerview.post("fetch", None, demo=True)[0])


if __name__ == "__main__":
    unittest.main()
