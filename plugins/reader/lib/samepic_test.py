#!/usr/bin/env python3
"""The article's own picture again at the start of its text (#5413): fetch.article_text drops the copy, whether its
address is another size of it (WordPress's -300x200, ?w=, a resizing CDN) or only its pixels tell (a hero kept without
its address, another CDN's name), keeps the bigger of the two as the hero, and leaves the text's other pictures alone.
Pictures drawn with GdkPixbuf, no network, on a throwaway home."""

import os
import sys
import tempfile
import unittest
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="reader-samepic-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch  # noqa: E402
import images  # noqa: E402
import store  # noqa: E402

try:
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf, GLib
except (ImportError, ValueError):
    GdkPixbuf = None

WP = "https://example.com/wp-content/uploads/2026/12/"
PIC = Path(HOME) / "pics"


def draw(name, w, h, kind, fmt="jpeg"):
    """A picture of w×h whose look scales with it (one kind drawn at two sizes is one picture), saved as a file."""
    px = bytearray()
    for y in range(h):
        for x in range(w):
            u, v = x / w, y / h
            if kind == "sunset":
                px += bytes((int(255 * v), int(180 * (1 - u)), int(120 * u * v)))
            else:           # another picture of the same shape
                px += bytes((int(255 * (1 - v) * u), int(255 * v), int(255 * (1 - u))))
    pb = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(px)), GdkPixbuf.Colorspace.RGB, False, 8, w, h, w * 3)
    PIC.mkdir(exist_ok=True)
    path = str(PIC / name)
    pb.savev(path, fmt, ["quality"] if fmt == "jpeg" else [], ["40"] if fmt == "jpeg" else [])
    return {"path": path, "w": w, "h": h}


def para(n):
    return {"t": "p", "h": "Paragraph %d of the story, long enough to read as its text." % n}


@unittest.skipUnless(GdkPixbuf, "needs python3-gobject with GdkPixbuf")
class Hero(unittest.TestCase):
    def setUp(self):
        self.pics = {}          # address → the file images.fetch "fetched" for it
        self.real = images.fetch
        images.fetch = lambda url, referer="", local=False, strict=False: dict(self.pics[url], url=url) if url in self.pics else None

    def tearDown(self):
        images.fetch = self.real

    def article(self, iid, hero, blocks, imaged=False):
        """fetch.article_text of a story whose text (from its page) is blocks, its picture hero."""
        it = {"id": iid, "feed": "f", "title": "A story", "link": "https://example.com/a/", "image": hero}
        items = store.load(store.ITEMS, {})
        items[iid] = it
        store.save(store.ITEMS, items)
        store.save(store.content_path(iid), {"blocks": blocks, "source": "page", **({"imaged": True} if imaged else {})})
        return fetch.article_text(it), store.load(store.ITEMS, {})[iid]

    def srcs(self, blocks):
        return [b.get("src") for b in blocks if b["t"] == "img"]

    def test_a_smaller_wordpress_copy_goes_and_the_hero_stays(self):
        big = dict(draw("big.jpg", 480, 320, "sunset"), url=WP + "lake-at-dusk.jpg")
        self.pics[WP + "lake-at-dusk-300x200.jpg"] = draw("small.jpg", 300, 200, "sunset")
        self.pics[WP + "map.png"] = draw("map.png", 400, 300, "other", "png")
        data, it = self.article("a1", big, [{"t": "img", "src": WP + "lake-at-dusk-300x200.jpg", "cap": ""}, para(1),
                                            {"t": "img", "src": WP + "map.png", "cap": "The map"}, para(2)])
        self.assertEqual(self.srcs(data["blocks"]), [WP + "map.png"])
        self.assertEqual(it["image"]["path"], big["path"])

    def test_a_bigger_copy_in_the_text_becomes_the_hero(self):
        small = dict(draw("thumb.jpg", 240, 160, "sunset"), url="https://cdn.example.net/lake-at-dusk.jpg?w=240")
        self.pics["https://example.com/i/lake-at-dusk.jpg?w=1200"] = draw("full.jpg", 600, 400, "sunset")
        data, it = self.article("a2", small, [para(1), {"t": "img", "src": "https://example.com/i/lake-at-dusk.jpg?w=1200",
                                                        "cap": ""}, para(2)])
        self.assertEqual(self.srcs(data["blocks"]), [])
        self.assertEqual((it["image"]["w"], it["image"]["h"]), (600, 400))
        self.assertEqual(it["image"]["path"], self.pics["https://example.com/i/lake-at-dusk.jpg?w=1200"]["path"])

    def test_the_pixels_tell_when_the_addresses_dont(self):
        # A hero kept before it had its address, the text's copy from another CDN under another name
        hero = draw("hero.jpg", 450, 300, "sunset")
        self.pics["https://img.cdn.example.org/a8f3e1/large.webp"] = draw("cdn.png", 360, 240, "sunset", "png")
        self.pics["https://example.com/chart-of-it.png"] = draw("chart.png", 450, 300, "other", "png")
        data, it = self.article("a3", hero, [{"t": "img", "src": "https://img.cdn.example.org/a8f3e1/large.webp"},
                                             para(1), {"t": "img", "src": "https://example.com/chart-of-it.png"}])
        self.assertEqual(self.srcs(data["blocks"]), ["https://example.com/chart-of-it.png"])
        self.assertEqual(it["image"]["path"], hero["path"])

    def test_a_text_imaged_before_the_fix_loses_its_copy_too(self):
        big = dict(draw("big2.jpg", 480, 320, "sunset"), url=WP + "harbour.jpg")
        small = draw("small2.jpg", 300, 200, "sunset")
        block = {"t": "img", "src": WP + "harbour-300x200.jpg", "path": small["path"], "iw": 300, "ih": 200}
        data, _ = self.article("a4", big, [block, para(1)], imaged=True)
        self.assertEqual(self.srcs(data["blocks"]), [])
        self.assertTrue(store.load(store.content_path("a4"), {}).get("deduped"))


    def test_a_copy_further_on_is_the_texts_own(self):
        big = dict(draw("big3.jpg", 480, 320, "sunset"), url=WP + "quay.jpg")
        self.pics[WP + "quay-300x200.jpg"] = draw("small3.jpg", 300, 200, "sunset")
        blocks = [para(1), para(2), para(3), {"t": "img", "src": WP + "quay-300x200.jpg"}, para(4)]
        data, _ = self.article("a5", big, blocks)
        self.assertEqual(self.srcs(data["blocks"]), [WP + "quay-300x200.jpg"])

    def test_screenshots_of_one_app_are_not_one_picture(self):
        # Mostly flat and light, a dark toolbar, lines of text of other lengths: a 9×8 hash called these the same
        import random
        import samepic
        hashes = []
        for seed in range(3):
            rnd = random.Random(seed)
            lines = [(40 + 36 * i, rnd.randint(300, 1400)) for i in range(20)]
            w, h = 800, 450
            px = bytearray()
            for y in range(h):
                for x in range(w):
                    dark = y < 40 or any(y0 + 40 <= y * 2 < y0 + 52 and x * 2 < x1 for y0, x1 in lines)
                    px += bytes((40, 40, 48) if dark else (238, 238, 240))
            pb = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(px)), GdkPixbuf.Colorspace.RGB, False, 8, w, h,
                                                 w * 3)
            path = str(PIC / ("shot%d.png" % seed))
            PIC.mkdir(exist_ok=True)
            pb.savev(path, "png", [], [])
            hashes.append(samepic.dhash(path))
        for a in range(3):
            for b in range(a + 1, 3):
                self.assertGreater(bin(hashes[a] ^ hashes[b]).count("1"), samepic.HASH_BITS)


class Key(unittest.TestCase):
    def test_sizes_and_proxies_come_down_to_one_name(self):
        import samepic
        same = ["https://example.com/wp-content/uploads/2026/12/lake-at-dusk.jpg",
                "https://example.com/wp-content/uploads/2026/12/lake-at-dusk-300x200.jpg",
                "https://example.com/wp-content/uploads/2026/12/lake-at-dusk-scaled.jpg?resize=800%2C533",
                "https://i0.wp.com/example.com/wp-content/uploads/2026/12/lake-at-dusk.jpg?w=1200&ssl=1",
                "https://example.com/cdn-cgi/image/width=640,quality=75/uploads/lake-at-dusk.jpg.webp",
                "https://example.com/_next/image?url=%2Fuploads%2Flake-at-dusk%402x.png&w=1080&q=75"]
        self.assertEqual({samepic.key(u) for u in same}, {"lake-at-dusk"})
        self.assertNotEqual(samepic.key("https://a.com/x/1/image.jpg"), samepic.key("https://a.com/x/2/image.jpg"))

    def test_a_generic_name_needs_its_folder_and_query(self):
        import samepic
        sq = "https://images.squarespace-cdn.com/content/v1/5b1a/%s/image-asset.jpeg?format=%s"
        self.assertNotEqual(samepic.key(sq % ("1590000000000-ABC", "1500w")), samepic.key(sq % ("1590000099999-XYZ", "750w")))
        self.assertEqual(samepic.key(sq % ("1590000000000-ABC", "1500w")), samepic.key(sq % ("1590000000000-ABC", "300w")))
        self.assertNotEqual(samepic.key("https://a.com/photos/111/original.jpg"), samepic.key("https://a.com/photos/222/original.jpg"))
        self.assertNotEqual(samepic.key("https://a.com/getimage.ashx?id=1&w=300"), samepic.key("https://a.com/getimage.ashx?id=2&w=300"))
        self.assertEqual(samepic.key("https://a.com/getimage.ashx?id=1&w=300"), samepic.key("https://a.com/getimage.ashx?id=1&w=900"))


if __name__ == "__main__":
    unittest.main()
