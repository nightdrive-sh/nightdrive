#!/usr/bin/env python3
"""images.py's WebP: Qt has no reader for it here (qt6-qtimageformats isn't installed, #5153), so a WebP goes into the
cache as a JPEG, or a PNG when it has see-through parts, decoded by GdkPixbuf's glycin loaders (#5453). One already
cached as .webp is turned when it is next asked for, and the stories that had it point at the new one; one GdkPixbuf
can't read is kept as it came, and other pictures are written as they came. On a throwaway home, with nothing fetched."""

import base64
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HOME = tempfile.mkdtemp(prefix="reader-images-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import books  # noqa: E402
import fetch  # noqa: E402
import images  # noqa: E402
import store  # noqa: E402

try:
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
except (ImportError, ValueError):
    GdkPixbuf = None

# 200 × 180, lossless, written by ImageMagick: one colour, and the same half see-through
SOLID = base64.b64decode("UklGRiYAAABXRUJQVlA4TBkAAAAvx8AsAAdQs86Uuf8BIUHC//cmI/qf9r8JAA==")
CLEAR = base64.b64decode("UklGRiYAAABXRUJQVlA4TBkAAAAvx8AsEAdQmSJXpoABIUHC//cmI/qf9r8JAA==")
# Only a header: a lossless WebP of a few KB may claim 16383 × 16383, a GB of pixels decoded
HUGE = b"RIFF\0\0\0\0WEBPVP8X" + (10).to_bytes(4, "little") + b"\0" * 4 + (16382).to_bytes(3, "little") * 2 + b"\0" * 32
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def can_decode_webp():
    if GdkPixbuf is None:
        return False
    try:
        loader = GdkPixbuf.PixbufLoader()
        loader.write(SOLID)
        loader.close()
        return loader.get_pixbuf() is not None
    except Exception:
        return False


def info(path):
    _, w, h = GdkPixbuf.Pixbuf.get_file_info(path)
    return w, h


@unittest.skipUnless(can_decode_webp(), "needs GdkPixbuf with a WebP loader (glycin-loaders)")
class WebP(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HOME)

    def test_opaque_becomes_jpeg(self):
        p = images.write(SOLID, os.path.join(self.dir, "a"))
        self.assertTrue(p.endswith(".jpg"), p)
        with open(p, "rb") as f:
            self.assertEqual(f.read(2), b"\xff\xd8")
        self.assertEqual(info(p), (200, 180))
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.jpg"])      # no part file left behind

    def test_see_through_becomes_png(self):
        p = images.write(CLEAR, os.path.join(self.dir, "b"))
        self.assertTrue(p.endswith(".png"), p)
        self.assertEqual(info(p), (200, 180))

    def test_cached_webp_turned_when_asked(self):
        url = "https://example.invalid/tagline.webp"
        base = images.path_for(url)
        os.makedirs(store.IMAGE_DIR, exist_ok=True)
        with open(base + ".webp", "wb") as f:
            f.write(SOLID)
        got = images.fetch(url)
        self.assertEqual(got, {"path": base + ".jpg", "w": 200, "h": 180, "url": url, "shade": 0.0})
        self.assertFalse(os.path.exists(base + ".webp"))
        self.assertEqual(images.fetch(url), got)        # and found as the JPEG after

    def test_stories_fetched_before_get_the_new_path(self):
        # Two stories with the same picture, and one with a PNG: the WebP is turned once, both point at the JPEG
        os.makedirs(store.IMAGE_DIR, exist_ok=True)
        webp = images.path_for("https://example.invalid/shared.webp") + ".webp"
        png = images.path_for("https://example.invalid/p.png") + ".png"
        for path, data in ((webp, SOLID), (png, PNG)):
            with open(path, "wb") as f:
                f.write(data)
        items = {k: {"id": k, "feed": "f", "image": {"path": p, "w": 200, "h": 180}}
                 for k, p in (("a", webp), ("b", webp), ("c", png))}
        items["d"] = {"id": "d", "feed": "f", "image": None}
        store.save(store.ITEMS, items)
        fetch.turn_webps()
        got = store.load(store.ITEMS, {})
        jpg = webp[:-len(".webp")] + ".jpg"
        self.assertEqual([got[k]["image"]["path"] for k in "abc"], [jpg, jpg, png])
        self.assertIsNone(got["d"]["image"])
        self.assertFalse(os.path.exists(webp))
        self.assertEqual(info(jpg), (200, 180))

    def test_turned_meanwhile_by_another(self):
        # The window turned it while a fetch was at it: the same JPEG, no error
        base = os.path.join(self.dir, "e")
        with open(base + ".webp", "wb") as f:
            f.write(SOLID)
        real = images.write

        def racing(data, b):
            out = real(data, b)
            os.unlink(base + ".webp")
            return out
        with mock.patch.object(images, "write", racing):
            self.assertEqual(images.turned(base + ".webp"), base + ".jpg")
        self.assertEqual(images.turned(base + ".webp"), base + ".jpg")     # found, though the WebP is gone

    def test_sweep_keeps_what_an_old_text_names(self):
        # Story A's picture was turned; B's text, not opened since, still names the WebP: its JPEG stays
        os.makedirs(store.IMAGE_DIR, exist_ok=True)
        os.makedirs(store.CONTENT_DIR, exist_ok=True)
        base = images.path_for("https://example.invalid/in-text.webp")
        with open(base + ".webp", "wb") as f:
            f.write(SOLID)
        jpg = images.turned(base + ".webp")
        os.utime(jpg, (0, 0))
        store.save(store.ITEMS, {"b": {"id": "b", "feed": "f", "image": None}})
        store.save(store.content_path("b"), {"blocks": [{"t": "img", "path": base + ".webp"}]})
        if os.path.exists(store.SWEPT):
            os.remove(store.SWEPT)
        store.sweep()
        self.assertTrue(os.path.exists(jpg))

    def test_book_read_before(self):
        # A book's WebP cover and a part's WebP, cached before: turned when the library and the part are read
        lib = os.path.join(HOME, "Books")
        shutil.rmtree(lib, ignore_errors=True)
        os.makedirs(lib)
        epub = os.path.join(lib, "w.epub")
        with mock.patch.object(books, "library_dir", return_value=lib):
            import zipfile
            with zipfile.ZipFile(epub, "w") as z:
                z.writestr("mimetype", "application/epub+zip")
                z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="c.opf"/></rootfiles>'
                           '</container>')
                z.writestr("c.opf", '<package xmlns="http://www.idpf.org/2007/opf"><metadata/><manifest>'
                           '<item id="p" href="p.xhtml" media-type="application/xhtml+xml"/></manifest>'
                           '<spine><itemref idref="p"/></spine></package>')
                z.writestr("p.xhtml", "<html><body><h1>One</h1><p>%s</p></body></html>" % ("Words here. " * 50))
            bid = books.scan()["books"][0]["id"]
            d = books.cache_dir(bid)
            meta = os.path.join(d, "meta.json")
            entry = store.load(meta, {})
            with open(os.path.join(d, "cover.webp"), "wb") as f:
                f.write(SOLID)
            entry["cover"] = {"path": os.path.join(d, "cover.webp"), "w": 200, "h": 180}
            store.save(meta, entry)
            self.assertEqual(books.scan()["books"][0]["cover"]["path"], os.path.join(d, "cover.jpg"))
            self.assertEqual(json.load(open(meta))["cover"]["path"], os.path.join(d, "cover.jpg"))
            books.chapter(bid, 0)
            part = os.path.join(d, "parts", "0.json")
            pic = os.path.join(d, "img", "x.webp")
            with open(pic, "wb") as f:
                f.write(SOLID)
            store.save(part, store.load(part, []) + [{"t": "img", "path": pic, "iw": 200, "ih": 180}])
            img = [b for b in books.chapter(bid, 0)["blocks"] if b["t"] == "img"]
            self.assertEqual(img[-1]["path"], os.path.join(d, "img", "x.jpg"))


class AsItCame(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HOME)

    def test_png_written_as_is(self):
        p = images.write(PNG, os.path.join(self.dir, "c"))
        self.assertEqual(p, os.path.join(self.dir, "c.png"))
        with open(p, "rb") as f:
            self.assertEqual(f.read(), PNG)

    def test_huge_webp_not_decoded(self):
        with mock.patch.object(images, "_pixbuf") as decode:
            p = images.write(HUGE, os.path.join(self.dir, "h"))
        decode.assert_not_called()
        self.assertEqual(p, os.path.join(self.dir, "h.webp"))

    def test_unreadable_webp_kept(self):
        bad = SOLID[:20] + b"\0" * 40
        p = images.write(bad, os.path.join(self.dir, "d"))
        self.assertEqual(p, os.path.join(self.dir, "d.webp"))
        with open(p, "rb") as f:
            self.assertEqual(f.read(), bad)


if __name__ == "__main__":
    unittest.main()
