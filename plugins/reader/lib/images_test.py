#!/usr/bin/env python3
"""images.py's WebP: Qt has no reader for it here (qt6-qtimageformats isn't installed, #5153), so a WebP goes into the
cache as a JPEG, or a PNG when it has see-through parts, decoded by GdkPixbuf's glycin loaders (#5453). One already
cached as .webp is turned when it is next asked for, and the stories that had it point at the new one; one GdkPixbuf
can't read is kept as it came, and other pictures are written as they came. On a throwaway home, with nothing fetched."""

import base64
import os
import sys
import tempfile
import unittest
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="reader-images-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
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
        self.assertEqual(got, {"path": base + ".jpg", "w": 200, "h": 180, "url": url})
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


class AsItCame(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HOME)

    def test_png_written_as_is(self):
        p = images.write(PNG, os.path.join(self.dir, "c"))
        self.assertEqual(p, os.path.join(self.dir, "c.png"))
        with open(p, "rb") as f:
            self.assertEqual(f.read(), PNG)

    def test_unreadable_webp_kept(self):
        bad = SOLID[:20] + b"\0" * 40
        p = images.write(bad, os.path.join(self.dir, "d"))
        self.assertEqual(p, os.path.join(self.dir, "d.webp"))
        with open(p, "rb") as f:
            self.assertEqual(f.read(), bad)


if __name__ == "__main__":
    unittest.main()
