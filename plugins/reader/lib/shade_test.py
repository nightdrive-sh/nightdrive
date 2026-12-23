#!/usr/bin/env python3
"""A picture's shade (#5651): how much darker the gradient under a cover's white headline is. images.light reads the
mean luminance of the picture's lower half, where the words sit, and images.shade turns it into 0 (the usual gradient:
a photo, a dark picture, one that can't be read) to 1 (the strongest: a white app's screenshot). A fetched picture has
it, and the stories fetched before get it once. On a throwaway home, with nothing fetched."""

import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HOME = tempfile.mkdtemp(prefix="reader-shade-test-")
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


class Rule(unittest.TestCase):
    def test_dark_and_ordinary_keep_the_usual(self):
        for lum in (0.0, 0.2, images.LIGHT_FROM):
            self.assertEqual(images.shade(lum), 0.0)

    def test_light_gets_the_strongest(self):
        for lum in (images.LIGHT_FULL, 0.9, 1.0):
            self.assertEqual(images.shade(lum), 1.0)

    def test_between_grows_with_the_light(self):
        mid = (images.LIGHT_FROM + images.LIGHT_FULL) / 2
        self.assertEqual(images.shade(mid), 0.5)
        steps = [images.shade(images.LIGHT_FROM + k * 0.05) for k in range(8)]
        self.assertEqual(steps, sorted(steps))

    def test_unread_keeps_the_usual(self):
        self.assertEqual(images.shade(None), 0.0)
        self.assertEqual(images.shade_of(os.path.join(HOME, "missing.jpg")), 0.0)


def picture(path, top, bottom, alpha=False):
    """A 200 × 160 picture: its upper half one colour, its lower half another (0xRRGGBBAA)."""
    pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, alpha, 8, 200, 160)
    pb.fill(top)
    pb.new_subpixbuf(0, 80, 200, 80).fill(bottom)
    pb.savev(path, "png", [], [])
    return path


@unittest.skipUnless(GdkPixbuf, "needs GdkPixbuf (python3-gobject)")
class Light(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HOME)

    def at(self, name):
        return os.path.join(self.dir, name)

    def test_lower_half_is_what_counts(self):
        # The words sit at the bottom: a white top over a dark bottom is a dark picture there, and the other way round
        self.assertLess(images.light(picture(self.at("a.png"), 0xFFFFFFFF, 0x101010FF)), 0.1)
        self.assertGreater(images.light(picture(self.at("b.png"), 0x101010FF, 0xF4F5F7FF)), 0.9)
        self.assertEqual(images.shade_of(self.at("a.png")), 0.0)
        self.assertEqual(images.shade_of(self.at("b.png")), 1.0)

    def test_green_looks_lighter_than_blue(self):
        # Luma, not the plain mean of the channels: pure green reads light, pure blue dark
        green = images.light(picture(self.at("g.png"), 0, 0x00FF00FF))
        blue = images.light(picture(self.at("u.png"), 0, 0x0000FFFF))
        self.assertGreater(green, 0.6)
        self.assertLess(blue, 0.1)

    def test_see_through_counts_as_the_dark_card(self):
        self.assertLess(images.light(picture(self.at("c.png"), 0, 0xFFFFFF00, alpha=True)), 0.05)

    def test_one_too_big_isnt_decoded(self):
        """A feed's 6 MB may claim gigabytes of pixels, and the scale asked for doesn't spare the decoding"""
        white = picture(self.at("big.png"), 0xFFFFFFFF, 0xFFFFFFFF)
        self.assertEqual(images.shade_of(white), 1.0)
        with mock.patch.object(images, "MAX_PIXELS", 200 * 160 - 1):
            self.assertIsNone(images.light(white))

    def test_a_jpegs_size_is_what_a_decoder_finds(self):
        """A filler byte before the frame's marker hid it behind a small one further on"""
        def sof(w, h):
            return b"\xff\xc0\x00\x11\x08" + struct.pack(">HH", h, w) + b"\x03" + bytes(9)
        data = b"\xff\xd8\xff" + sof(8000, 6000)
        data += bytes(2 + 2 + 0xC000 - len(data)) + sof(300, 200) + bytes(20)
        self.assertEqual(images.size(data), (8000, 6000))

    def test_fetched_picture_has_its_shade(self):
        white = picture(self.at("w.png"), 0xFFFFFFFF, 0xFFFFFFFF)
        with open(white, "rb") as f:
            data = f.read()
        url = "https://example.invalid/white.png"
        with mock.patch.object(images.net, "get", return_value=(data,)):
            got = images.fetch(url)
        self.assertEqual(got["shade"], 1.0)
        self.assertEqual(images.fetch(url), got)        # found in the cache after, with the same shade

    def test_stories_fetched_before_get_theirs_once(self):
        light = picture(self.at("l.png"), 0, 0xFFFFFFFF)
        dark = picture(self.at("d.png"), 0xFFFFFFFF, 0)
        store.save(store.ITEMS, {
            "a": {"id": "a", "feed": "f", "image": {"path": light, "w": 200, "h": 160}},
            "b": {"id": "b", "feed": "f", "image": {"path": dark, "w": 200, "h": 160}},
            "c": {"id": "c", "feed": "f", "image": {"path": dark, "w": 200, "h": 160, "shade": 0.3}},
            "d": {"id": "d", "feed": "f", "image": None}})
        fetch.turn_webps()
        got = store.load(store.ITEMS, {})
        self.assertEqual([got[k]["image"]["shade"] for k in "abc"], [1.0, 0.0, 0.3])    # one read before stays
        self.assertIsNone(got["d"]["image"])
        with mock.patch.object(images, "light") as read:
            fetch.turn_webps()
        read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
