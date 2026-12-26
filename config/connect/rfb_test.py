#!/usr/bin/env python3
"""nightdrive connect's own VNC client (#5074): `.github/ci/check.py --test config/connect/rfb_test.py`. rfb.py against
fakevnc.py's stand-in for wayvnc over a Unix socket, with no window: the picture comes as JPEG and is exact once still,
no more updates than asked for, a new size, keys, the pointer and its shape, the clipboard both ways, and a server that
sends nonsense ends it with a reason. And sharpness.py's choices alone."""

import os
import random
import signal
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
import farpack  # noqa: E402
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

    def connect(self, jpeg=None, before=None, packed=False):
        self.server = fakevnc.Server(self.path, W, H, picture(W, H, 1))
        if before:
            before(self.server)
        s = socket.socket(socket.AF_UNIX)
        if packed:
            self.addCleanup(farpack.serve(self.path + ".zst", self.path).close)
        s.connect(self.path + (".zst" if packed else ""))
        self.client = rfb.Client(s, self.post, jpeg, packed)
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

    @unittest.skipUnless(farpack.zstd, "no zstd (Python 3.14)")
    def test_packed_it_is_exact_at_once(self):
        self.connect(packed=True)
        self.exact(picture(W, H, 1))
        text = picture(W, H, 2)
        self.server.show(text)
        self.exact(text)
        before = self.client.inflow.total
        for i in range(1, 6):      # scrolled a row at a time: little but what is new comes
            moved = text[i * W * 4:] + picture(W, i, i)
            self.server.show(moved)
            self.exact(moved)
        self.server.show(text, (70, 70, 20, 20))
        self.exact(moved[:64 * W * 4] + b"".join(
            moved[y * W * 4:(y * W + 64) * 4] + text[(y * W + 64) * 4:(y * W + 128) * 4] + moved[(y * W + 128) * 4:(y + 1) * W * 4]
            for y in range(64, 128)) + moved[128 * W * 4:])
        self.assertLess(self.client.inflow.total - before, len(text) // 4)
        self.assertEqual({k for k, _ in self.server.sent}, {"raw"})

    @unittest.skipUnless(farpack.zstd and turbo.has_jpeg(), "no zstd (Python 3.14) or libturbojpeg")
    def test_packed_what_doesnt_pack_comes_as_jpeg_and_then_exact(self):
        self.nothing_packs()
        shots = [picture(W, H, seed) for seed in range(2, 5)]   # made beforehand: they come faster than it settles
        self.connect(packed=True)
        end, i = time.monotonic() + 15, 0
        while i < 7 or sharpness.BEST not in [k for k, _ in self.server.sent]:
            self.assertLess(time.monotonic(), end, "no JPEG came")
            n, i = len(self.frames()), i + 1
            self.server.show(shots[i % 3])
            self.until(lambda n=n: len(self.frames()) > n, "a picture")
        sharpness.LIGHT = 1 << 30
        self.exact(shots[i % 3])
        self.exact_again()

    @unittest.skipUnless(farpack.zstd and turbo.has_jpeg(), "no zstd (Python 3.14) or libturbojpeg")
    def test_the_last_exact_one_too_slow_and_then_still(self):
        """It turns to JPEG with nothing lossy to ask for again and no more pictures: the next is asked for exact
        all the same (#6045)."""
        self.nothing_packs()
        text = picture(W, H, 2)
        self.connect(packed=True)
        self.server.show(text)          # the second slow one in a row
        self.until(lambda: self.client.pace.since, "JPEG asked for")
        self.exact_again()
        self.exact(text)
        self.assertEqual({k for k, _ in self.server.sent}, {"raw"})

    def nothing_packs(self):
        """Any exact picture is too much for the link."""
        for name in ("HEAVY", "LIGHT", "SLOW"):
            self.addCleanup(setattr, sharpness, name, getattr(sharpness, name))
            setattr(sharpness, name, 0)

    def exact_again(self):
        self.until(lambda: self.client.pace.exact and self.server.encodings[0] == rfb.RAW, "exact again")

    @unittest.skipUnless(farpack.zstd, "no zstd (Python 3.14)")
    def test_a_photo_scrolled_packs_against_the_last_picture(self):
        w, h = 1600, 1000
        tall = random.Random(1).randbytes(w * (h + 40) * 4)
        pack = farpack.packer()
        sizes = [sum(len(pack(shot[i:i + farpack.ROOM])) for i in range(0, len(shot), farpack.ROOM))
                 for shot in (tall[i * 10 * w * 4:(i * 10 + h) * w * 4] for i in range(4))]
        self.assertLess(sizes[-1], sizes[0] // 20, sizes)

    @unittest.skipUnless(farpack.zstd, "no zstd (Python 3.14)")
    def test_what_cant_be_unpacked_is_said(self):
        a, b = socket.socketpair()
        told = []
        rfb.Client(a, lambda *t: told.append(t), packed=True).start()
        b.sendall(b"Z" + b"not zstd at all")
        end = time.monotonic() + 5
        while not told and time.monotonic() < end:
            time.sleep(0.01)
        self.assertIn("couldn't be unpacked", told[0][1])

    def test_a_viewer_gone_is_no_signal_there(self):
        """far.py takes SIGPIPE as ssh's end, and would stop the share without saying why."""
        hit = []
        old = signal.signal(signal.SIGPIPE, lambda *_: hit.append(1))
        self.addCleanup(signal.signal, signal.SIGPIPE, old)
        a, b = socket.socketpair()
        c, d = socket.socketpair()
        b.close()
        d.sendall(b"x" * 100)
        farpack.pump(c, a)
        self.assertEqual((hit, d.recv(1)), ([], b""))

    def test_packing_that_isnt_there(self):
        """An older Python there sends it as it is; what isn't packed as said ends it with a reason."""
        self.addCleanup(setattr, farpack, "zstd", farpack.zstd)
        farpack.zstd = None
        self.connect(packed=True)
        self.exact(picture(W, H, 1))
        self.assertFalse(self.client.inflow.packed)
        a, b = socket.socketpair()
        told = []
        rfb.Client(a, lambda *t: told.append(t), packed=True).start()
        b.sendall(b"?")
        self.until(lambda: told, "its end")
        self.assertEqual(told, [("closed", "it isn't packed as this viewer knows")])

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

    @unittest.skipUnless(turbo.has_jpeg(), "no libturbojpeg")
    def test_a_pointers_shape_between_two_pictures_keeps_their_order(self):
        self.addCleanup(setattr, sharpness, "QUIET", sharpness.QUIET)
        sharpness.QUIET = 99   # nothing is sharpened: what is there is what came last
        self.draws = False     # so each picture waits for the one before to be drawn, until UNDRAWN
        self.connect()
        for _ in range(5):
            n = len(self.frames())
            self.server.show(bytes(W * H * 4))
            self.server.cursor = (1, 1, 0, 0, b"\x01\x02\x03\0\x80")
            self.server.show(b"\xff" * (W * H * 4))
            self.until(lambda n=n: len(self.frames()) >= n + 2, "both")
            self.assertGreater(min(colours(bytes(self.client.canvas.data))[0::4]), 250)

    def test_a_long_text_on_a_slow_link_holds_nothing(self):
        self.connect()
        self.until(lambda: self.client.ext_clip, "its clipboard")
        with self.server.lock:     # it reads nothing meanwhile: its messages need the lock
            text = random.Random(1).randbytes(6 << 20).hex()
            self.client.copy(text)
            self.client._clip(rfb.PROVIDE | rfb.TEXT, text.encode())
            began = time.monotonic()
            self.client.pointer(1, 2, 0)
            self.assertLess(time.monotonic() - began, 0.5)

    def test_keys_without_a_number(self):
        self.assertEqual([xtkeys.qnum(k) for k in (1, 30, 88, 103, 125)], [1, 30, 88, 200, 219])
        self.assertEqual([xtkeys.qnum(k) for k in (0, 84, 248, 464)], [0] * 4)   # mic mute would be Copy there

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
                ([struct.pack(">BxH", 0, 2), struct.pack(">HHHHi", 0, 128, 64, 64, 7), b"\x80abc",
                  struct.pack(">HHHHi", 0, 0, 64, 64, -223)], "a new size in the middle of a picture"),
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
        s.came_exact([(0, 0, 320, 32), (0, 32, 300, 32)])   # cut by what changed beside it: four tiles whole in the two
        self.assertEqual([b for b in s.lossy if b[1] == 0], [(256, 0, 64, 64)])
        for x in range(0, 5 * 64, 64):
            s.came((x, 0, 64, 64), 10.0, False)
        band = sharpness.BAND * 64
        self.assertEqual(s.due(10.3), (0, 0, 320, band))
        self.assertEqual(s.due(10.31), (0, band, 320, band))   # the first has only just been asked for
        for y in range(band, 2 * band, 64):
            for x in range(0, 5 * 64, 64):
                s.came((x, y, 64, 64), 10.0, False)
        for y in range(0, band, 64):
            for x in range(0, 5 * 64, 64):
                s.came((x, y, 64, 64), 10.4, True)
        self.assertEqual(s.due(10.5), (0, band, 320, band))
        s.moved(10.5)   # much else moves: only what has waited long
        self.assertIsNone(s.due(10.6))
        s.moved(12.1)
        self.assertEqual(s.due(12.6), (0, band, 320, band))   # asked for at 10.5: LATE from then

    def test_the_level_follows_the_link(self):
        p = sharpness.Pace()
        self.assertFalse(p.arrived(1000, 9, 0))   # a small one says nothing of it
        for _ in range(20):
            p.arrived(2_000_000, 0.05, 0)
        self.assertEqual(p.level, sharpness.LEAST)
        ups = [p.arrived(1_000_000, 0.005, 0) for _ in range(sharpness.STEADY * 9)]
        self.assertEqual((p.level, sum(ups)), (sharpness.BEST, sharpness.BEST - sharpness.LEAST))

    def test_exact_until_the_link_cant_carry_it(self):
        p = sharpness.Pace(packed=True)
        screen = 3000 * 1800
        def exact(size, seconds, now=0, area=screen):
            return p.arrived(size, seconds, now, True, area)
        self.assertFalse(any(exact(700_000, 0.3) for _ in range(9)))   # text on a slow link: JPEG is no smaller
        self.assertFalse(exact(9_000_000, 0.3))                        # a picture opened once
        self.assertFalse(exact(90_000, 0.01))
        self.assertEqual([exact(9_000_000, 0.3) for _ in range(2)], [False, True])
        self.assertFalse(p.exact)
        self.assertFalse(exact(9_000_000, 0.3))            # asked for before: nothing of JPEG's level
        self.assertEqual(p.level, sharpness.BEST)
        self.assertFalse(p.arrived(1_000_000, 0.015, 4))
        self.assertTrue(p.arrived(1_000_000, 0.015, 6))    # a try while it goes on
        self.assertTrue(p.exact)
        self.assertFalse(p.arrived(1_000_000, 0.3, 6))     # a JPEG asked for before it: not the try's answer
        self.assertTrue(exact(9_000_000, 0.3, 6))          # one is enough to see, and the next try is later
        self.assertFalse(p.arrived(1_000_000, 0.015, 12))
        self.assertTrue(p.settled())
        self.assertTrue(p.exact)
        small = sharpness.Pace(packed=True)                # a small video on a slow link
        self.assertEqual([small.arrived(400_000, 0.16, 0, True, 480 * 270) for _ in range(2)], [False, True])
        self.assertFalse(sharpness.Pace().settled())       # without farpack.py: always JPEG for what moves


if __name__ == "__main__":
    unittest.main()
