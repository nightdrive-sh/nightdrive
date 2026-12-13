#!/usr/bin/env python3
"""nightdrive connect's own VNC client (#5074): `.github/ci/check.py --test config/connect/rfb_test.py`. rfb.py against
fakevnc.py's stand-in for wayvnc over a Unix socket, with no window: the picture comes as JPEG and is exact once still,
no more updates than asked for, a new size, keys, the pointer and its shape, the clipboard both ways, and a server that
sends nonsense ends it with a reason. And sharpness.py's choices alone."""

import os
import random
import socket
import struct
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import fakevnc  # noqa: E402
import rfb  # noqa: E402
import sharpness  # noqa: E402
import turbo  # noqa: E402
import xtkeys  # noqa: E402

W, H = 333, 201   # no whole tiles at either edge


def picture(w, h, seed):
    rnd = random.Random(seed)
    return b"".join(bytes((x * 2 + seed * 40 & 255, y + x & 255, rnd.randrange(256), 0)) for y in range(h) for x in range(w))


def colours(data):
    """Without the fourth byte, which is nobody's."""
    out = bytearray(data)
    out[3::4] = bytes(len(out) // 4)
    return bytes(out)


class Client(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "s")
        self.told, self.draws = [], True
        self.client = None

    def tearDown(self):
        if self.client:
            self.client.close()
            self.client.join(5)
        self.tmp.cleanup()

    def post(self, what, *args):
        self.told.append((what, *args))
        if what == "frame" and self.draws:
            args[0].drawn.set()

    def connect(self, jpeg=None, before=None):
        self.server = fakevnc.Server(self.path, W, H, picture(W, H, 1))
        if before:
            before(self.server)
        s = socket.socket(socket.AF_UNIX)
        s.connect(self.path)
        self.client = rfb.Client(s, self.post, jpeg)
        self.client.start()
        self.until(lambda: self.frames(), "the first picture")

    def until(self, true, what, secs=15):
        end = time.monotonic() + secs
        while not true():
            self.assertLess(time.monotonic(), end, f"{what}: {[t[:2] for t in self.told]} {self.server.got[-5:]}")
            time.sleep(0.01)

    def frames(self):
        return [t[1] for t in self.told if t[0] == "frame"]

    def exact(self, pixels):
        # A copy, as a thread may be writing
        self.until(lambda: colours(bytes(self.client.canvas.data)) == colours(pixels), "the exact picture")

    @unittest.skipUnless(turbo.has_jpeg(), "no libturbojpeg")
    def test_a_picture_comes_fast_and_is_exact_once_still(self):
        self.connect()
        self.exact(picture(W, H, 1))
        self.assertEqual(self.server.sent[0][0], sharpness.BEST)
        self.assertEqual(self.server.sent[-1][0], "lossless")
        self.until(lambda: self.server.level() == sharpness.BEST, "JPEG again for what moves next")
        n = len(self.server.sent)
        new = bytearray(picture(W, H, 1))
        for y in range(70, 90):
            new[(y * W + 70) * 4:(y * W + 90) * 4] = b"\x20\x90\xf0\0" * 20
        self.server.show(new, (70, 70, 20, 20))
        self.exact(bytes(new))
        self.assertEqual([t for _, t in self.server.sent[n:]], [[(64, 64)]] * 2, "only its tile, twice")

    def test_without_jpeg_all_is_lossless(self):
        self.connect(jpeg=False)
        self.exact(picture(W, H, 1))
        for seed in (2, 3, 4):   # the zlib streams go on from one update to the next
            self.server.show(picture(W, H, seed))
            self.exact(picture(W, H, seed))
        self.assertEqual({k for k, _ in self.server.sent}, {"lossless"})

    def test_never_more_updates_on_the_way_than_asked(self):
        self.draws = False   # a window that isn't drawn: each picture waits UNDRAWN for the one before
        self.connect(jpeg=False)
        worst = 0
        for i in range(30):
            self.server.show(picture(W, H, i % 3), (0, 0, 64, 64))
            time.sleep(0.01)
            worst = max(worst, len(self.server.sent) - len(self.frames()))
        self.assertLessEqual(worst, rfb.AHEAD)
        self.server.show(picture(W, H, 5))
        self.exact(picture(W, H, 5))

    def test_a_new_size(self):
        self.connect()
        for seed, (w, h) in enumerate(((500, 120), (64, 64), (1, 1), (W, H))):
            self.server.show(picture(w, h, seed), size=(w, h))
            self.until(lambda w=w, h=h: ("size", w, h) in self.told, "the size")
            self.exact(picture(w, h, seed))
            self.assertEqual((self.client.canvas.w, self.client.canvas.h), (w, h))

    def test_keys_pointer_and_fences(self):
        self.connect()
        self.until(lambda: self.client.qemu, "keys by their place")
        self.client.key(0xFF52, xtkeys.qnum(103), True)   # the up arrow
        self.client.key(0x61, xtkeys.qnum(30), False)
        self.client.pointer(5, 6, 1)
        self.until(lambda: ("pointer", 1, 5, 6) in self.server.got, "the pointer")
        self.assertIn(("qemu", 1, 0xFF52, 0xC8), self.server.got)
        self.assertIn(("qemu", 0, 0x61, 30), self.server.got)
        # Without the fences wayvnc throws away the update it packs while the quality changes
        self.assertIn(("fence", 1, b"ping"), self.server.got)

    def test_the_pointers_shape(self):
        def shape(s):
            s.cursor = (9, 2, 3, 1, b"\x01\x02\x03\0" * 18 + b"\x80\x80" + b"\0\0")
        self.connect(before=shape)
        self.until(lambda: any(t[0] == "cursor" for t in self.told), "the pointer's shape")
        pixels, *rest = next(t[1:] for t in self.told if t[0] == "cursor")
        self.assertEqual(rest, [3, 1, 9, 2])
        self.assertEqual(pixels, b"\x01\x02\x03\xff" + bytes(28) + b"\x01\x02\x03\xff" + bytes(36))

    def test_the_clipboard_both_ways(self):
        self.connect()
        self.client.copy("ä € 漢\nb")
        self.until(lambda: ("text", "ä € 漢\nb") in self.server.got, "the text there")
        self.server.copy("takaisin €")
        self.until(lambda: ("text", "takaisin €") in self.told, "the text here")
        self.assertEqual(len([g for g in self.server.got if g[0] == "caps"]), 1)

    def test_what_was_copied_before_it_opened(self):
        self.server = fakevnc.Server(self.path, W, H, picture(W, H, 1))
        s = socket.socket(socket.AF_UNIX)
        s.connect(self.path)
        self.client = rfb.Client(s, lambda what, *a: (what == "ready" and self.client.copy("€"), self.post(what, *a)))
        self.client.start()
        self.until(lambda: ("text", "€") in self.server.got, "the text there")

    def broken(self, *messages):
        """What the window is told when a server sends these after a good start."""
        self.connect()
        self.server.c.sendall(b"".join(messages))
        self.until(lambda: any(t[0] == "closed" for t in self.told), "its end")
        time.sleep(0.1)
        (_, why), = [t for t in self.told if t[0] == "closed"]
        return why

    def test_nonsense_ends_it_with_a_reason(self):
        tile = struct.pack(">BxH", 0, 1)
        for what, want in (
                ([b"\x63"], "a message this viewer doesn't know (99)"),
                ([tile, struct.pack(">HHHHi", 300, 0, 64, 64, 7), b"\x90\x01x"], "a part of the picture outside it"),
                ([tile, struct.pack(">HHHHi", 0, 0, 64, 64, 7), b"\x00\x03abc"], "couldn't be read"),
                ([tile, struct.pack(">HHHHi", 0, 0, 60000, 60000, -223)], "a screen of 60000x60000"),
                ([struct.pack(">BxxxI", 3, 1 << 30)], "a text too long to copy")):
            with self.subTest(want):
                self.assertIn(want, self.broken(*what))
                self.tearDown()
                self.setUp()

    def test_the_other_sides_end_is_said(self):
        self.connect()
        self.server.c.shutdown(socket.SHUT_RDWR)
        self.until(lambda: self.told[-1][0] == "closed", "its end")
        self.assertEqual(self.told[-1][1], "the connection closed")


class Choices(unittest.TestCase):
    def test_what_stands_still_is_asked_for_a_band_at_a_time(self):
        s = sharpness.Sharpness()
        for y in range(0, 20 * 64, 64):
            for x in range(0, 5 * 64, 64):
                s.came((x, y, 64, 64), 10.0, False)
        self.assertIsNone(s.due(10.1))
        self.assertEqual(s.due(10.3), (0, 0, 320, 640))
        for y in range(0, 10 * 64, 64):
            for x in range(0, 5 * 64, 64):
                s.came((x, y, 64, 64), 10.4, True)
        self.assertEqual(s.due(10.5), (0, 640, 320, 640))
        s.moved(10.5)   # much else moves: only what has waited long
        self.assertIsNone(s.due(10.6))
        s.moved(12.1)
        self.assertEqual(s.due(12.1), (0, 640, 320, 640))

    def test_the_level_follows_the_link(self):
        p = sharpness.Pace()
        self.assertFalse(p.arrived(1000, 9))   # a small one says nothing of it
        for _ in range(20):
            p.arrived(2_000_000, 0.05)
        self.assertEqual(p.level, sharpness.LEAST)
        ups = [p.arrived(1_000_000, 0.005) for _ in range(sharpness.STEADY * 9)]
        self.assertEqual((p.level, sum(ups)), (sharpness.BEST, sharpness.BEST - sharpness.LEAST))


if __name__ == "__main__":
    unittest.main()
