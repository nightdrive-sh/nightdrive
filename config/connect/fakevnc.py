#!/usr/bin/env python3
"""A stand-in for wayvnc, for view.py's tests and its speed (#5074): the parts of neatvnc 0.9 that rfb.py meets, tile for
tile. JPEG or lossless by the encodings last asked for, its four zlib streams, updates only when asked, fences, a size
that changes, the pointer's shape and the extended clipboard.

  fakevnc.py SOCKET [WxH [FPS [SECONDS]]]   a page of text scrolling, then still; for `view.py SOCKET --stats`, and
                                            SOCKET.zst packed as farpack.py does, for `--packed`
"""
import ctypes
import os
import random
import select
import socket
import struct
import sys
import threading
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import farpack  # noqa: E402
import turbo  # noqa: E402

TILE = 64
_tj = turbo._tj
if _tj:
    _tj.tjInitCompress.restype = ctypes.c_void_p
    _tj.tjCompress2.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_ulong)] + [ctypes.c_int] * 3
    _tj.tjFree.argtypes = [ctypes.c_void_p]


def text_page(w, h, seed=1):
    """BGRX pixels of a page of coloured text: hard for JPEG, as a terminal is."""
    import cairo
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    cr, rnd = cairo.Context(s), random.Random(seed)
    cr.set_source_rgb(0.09, 0.09, 0.11)
    cr.paint()
    cr.select_font_face("monospace")
    cr.set_font_size(26)
    for y in range(26, h + 26, 34):
        x = 0
        while x < w:
            word = "".join(rnd.choice("abcdefghijklmnop_(){}") for _ in range(rnd.randint(2, 9)))
            cr.set_source_rgb(*rnd.choice([(.9, .9, .9), (.5, .8, 1), (1, .6, .5), (.6, .9, .6)]))
            cr.move_to(x, y)
            cr.show_text(word)
            x += (len(word) + 1) * 16
    s.flush()
    return bytearray(s.get_data())


class Server(threading.Thread):
    """One viewer on a Unix socket. show(pixels, boxes) is the screen's new picture; what the viewer sent is in got."""

    def __init__(self, path, w, h, pixels):
        super().__init__(daemon=True)
        self.w, self.h, self.pixels = w, h, bytes(pixels)
        self.listener = socket.socket(socket.AF_UNIX)
        self.listener.bind(path)
        self.listener.listen(1)
        self.lock = threading.RLock()
        self.encodings, self.pending, self.damage = [], 0, set()
        self.streams = [zlib.compressobj(1) for _ in range(4)]
        self.cache, self.page = {}, 0       # JPEG tiles of a page shown again (page: its key)
        self.got, self.sent = [], []        # (what, …) from the viewer; (kind, boxes) of the updates sent
        self.told_size, self.told_keys, self.cursor = None, False, None
        self.clipboard = ""
        self.c = None
        self.start()

    def level(self):
        return next((e + 32 for e in self.encodings if -32 <= e <= -23), None)

    def show(self, pixels, box=None, page=0, size=None):
        with self.lock:
            if size:
                self.w, self.h = size
                self.told_size = None
            self.pixels, self.page = bytes(pixels), page
            self.hurt(box or (0, 0, self.w, self.h))
            self.update()

    def hurt(self, box):
        x, y, w, h = box
        for ty in range(y // TILE, (min(self.h, y + h) + TILE - 1) // TILE):
            for tx in range(x // TILE, (min(self.w, x + w) + TILE - 1) // TILE):
                self.damage.add((ty, tx))

    def update(self):
        if not self.c or not self.pending:
            return
        if -258 in self.encodings and not self.told_keys:
            self.told_keys = True
            self.pending -= 1
            self.c.sendall(struct.pack(">BxH", 0, 1) + struct.pack(">HHHHi", 0, 0, 0, 0, -258))
        if self.cursor and self.pending:
            w, h, x, y, body = self.cursor
            self.cursor = None
            self.pending -= 1
            self.c.sendall(struct.pack(">BxH", 0, 1) + struct.pack(">HHHHi", x, y, w, h, -239) + body)
        if not self.damage or not self.pending:
            return
        self.pending -= 1
        tiles, self.damage = sorted(self.damage), set()
        tiles = [(y, x) for y, x in tiles if y * TILE < self.h and x * TILE < self.w]
        raw = self.encodings[:1] == [0]
        level, out, n = None if raw else self.level(), [], len(tiles)
        if self.told_size != (self.w, self.h):
            self.told_size = (self.w, self.h)
            out.append(struct.pack(">HHHHi", 0, 0, self.w, self.h, -223))
            n += 1
        if raw:      # wayvnc sends the areas that changed whole, not tile by tile
            parts = [(0, 0, self.w, self.h)] if len(tiles) == -(-self.w // TILE) * -(-self.h // TILE) else [
                (x * TILE, y * TILE, min(TILE, self.w - x * TILE), min(TILE, self.h - y * TILE)) for y, x in tiles]
            n += len(parts) - len(tiles)
            out += [struct.pack(">HHHHi", *p, 0) + self.cut(*p) for p in parts]
        for ty, tx in () if raw else tiles:
            x, y = tx * TILE, ty * TILE
            w, h = min(TILE, self.w - x), min(TILE, self.h - y)
            data = self.jpeg(x, y, w, h, level) if level is not None else self.packed(tx % 4, x, y, w, h)
            out.append(struct.pack(">HHHHi", x, y, w, h, 7) + bytes([0x90 if level is not None else tx % 4 << 4])
                       + self.length(len(data)) + data)
        self.sent.append(("raw" if raw else "lossless" if level is None else level, [(x * TILE, y * TILE) for y, x in tiles]))
        self.c.sendall(struct.pack(">BxH", 0, n) + b"".join(out))
        if -312 in self.encodings:
            self.c.sendall(struct.pack(">BxxxIB", 248, 1 << 31 | 1, 4) + b"ping")

    @staticmethod
    def length(n):
        out = bytes([n & 127 | (n >= 128) << 7])
        if n >= 128:
            out += bytes([n >> 7 & 127 | (n >= 16384) << 7])
        return out + (bytes([n >> 14]) if n >= 16384 else b"")

    def jpeg(self, x, y, w, h, level):
        key = (self.page, level, x, y)
        if self.page and key in self.cache:
            return self.cache[key]
        handle, buf, size = _tj.tjInitCompress(), ctypes.c_void_p(), ctypes.c_ulong()
        src = ctypes.cast(ctypes.c_char_p(self.pixels), ctypes.c_void_p).value
        _tj.tjCompress2(handle, src + (y * self.w + x) * 4, w, self.w * 4, h, turbo.BGRX, ctypes.byref(buf),
                        ctypes.byref(size), 2, 11 * level + 1, 2048)
        data = ctypes.string_at(buf, size.value)
        _tj.tjFree(buf)
        _tj.tjDestroy(ctypes.c_void_p(handle))
        self.cache[key] = data
        return data

    def cut(self, x, y, w, h):
        row = self.w * 4
        if w == self.w:
            return self.pixels[y * row:(y + h) * row]
        return b"".join(self.pixels[(y + i) * row + x * 4:(y + i) * row + (x + w) * 4] for i in range(h))

    def packed(self, stream, x, y, w, h):
        z, raw = self.streams[stream], self.cut(x, y, w, h)
        rgb = bytearray(w * h * 3)        # Tight's pixels at depth 24
        rgb[0::3], rgb[1::3], rgb[2::3] = raw[2::4], raw[1::4], raw[0::4]
        return z.compress(bytes(rgb)) + z.flush(zlib.Z_SYNC_FLUSH)

    def copy(self, text):
        """Copied on this side: the viewer is told, and asks for it."""
        self.clipboard = text
        with self.lock:
            self.c.sendall(struct.pack(">BxxxiI", 3, -4, 1 << 27 | 1))

    def run(self):
        c, _ = self.listener.accept()
        f = c.makefile("rb")
        c.sendall(b"RFB 003.008\n")
        f.read(12)
        c.sendall(b"\x01\x01")
        f.read(1)
        c.sendall(b"\0\0\0\0")
        f.read(1)
        c.sendall(struct.pack(">HH16xI", self.w, self.h, 4) + b"fake")
        self.told_size = (self.w, self.h)
        self.c = c
        try:
            while self.message(f):
                pass
        except (OSError, struct.error):
            pass

    def message(self, f):
        kind = f.read(1)
        if not kind:
            return False
        kind = kind[0]
        if kind == 0:
            self.got.append(("pixels", f.read(19)[3:]))
        elif kind == 2:
            n = struct.unpack(">xH", f.read(3))[0]
            with self.lock:
                self.encodings = list(struct.unpack(f">{n}i", f.read(4 * n)))
                if -1063131698 in self.encodings:
                    self.c.sendall(struct.pack(">BxxxiII", 3, -8, 0x1F000001, 0))
        elif kind == 3:
            inc, x, y, w, h = struct.unpack(">BHHHH", f.read(9))
            with self.lock:
                self.pending += 1
                if not inc:
                    self.got.append(("box", x, y, w, h))
                    self.hurt((x, y, w, h))
                self.update()
        elif kind == 4:
            self.got.append(("key", *struct.unpack(">BxxI", f.read(7))))
        elif kind == 5:
            self.got.append(("pointer", *struct.unpack(">BHH", f.read(5))))
        elif kind == 6:
            n = struct.unpack(">xxxi", f.read(7))[0]
            self.clip(n, f.read(abs(n)))
        elif kind == 248:
            flags, n = struct.unpack(">xxxIB", f.read(8))
            self.got.append(("fence", flags, f.read(n)))
        elif kind == 255:
            self.got.append(("qemu", *struct.unpack(">xHII", f.read(11))))
        return True

    def clip(self, n, data):
        if n >= 0:
            self.got.append(("text", data.decode("latin-1")))
            return
        flags = struct.unpack(">I", data[:4])[0]
        with self.lock:
            if flags & 1 << 24:
                self.got.append(("caps", flags))
            elif flags & 1 << 25:
                raw = self.clipboard.encode() + b"\0"
                body = zlib.compress(struct.pack(">I", len(raw)) + raw)
                self.c.sendall(struct.pack(">BxxxiI", 3, -4 - len(body), 1 << 28 | 1) + body)
            elif flags & 1 << 27:
                self.c.sendall(struct.pack(">BxxxiI", 3, -4, 1 << 25 | 1))
            elif flags & 1 << 28:
                self.got.append(("text", zlib.decompress(data[4:])[4:-1].decode().replace("\r\n", "\n")))


def main(path, size="3000x1800", fps="60", seconds="10"):
    w, h = map(int, size.split("x"))
    row, pages = w * 4, 24
    tall = text_page(w, h + pages * 34)
    shots = [bytes(tall[i * 34 * row:(i * 34 + h * 1) * row]) for i in range(pages)]
    s = Server(path, w, h, shots[0])
    farpack.serve(path + ".zst", path)
    for level in (8, 7, 6, 5, 4, 3):     # packed beforehand: this measures the viewer, not this program
        for i, p in enumerate(shots):
            s.pixels, s.page = p, i + 1
            for ty in range(0, h, TILE):
                for tx in range(0, w, TILE):
                    s.jpeg(tx, ty, min(TILE, w - tx), min(TILE, h - ty), level)
    print("ready", flush=True)
    while not s.c:
        time.sleep(0.05)
    time.sleep(1)
    end, i, step = time.monotonic() + float(seconds), 0, 1 / float(fps)
    while time.monotonic() < end:
        began = time.monotonic()
        i += 1
        s.show(shots[i % pages], page=i % pages + 1)
        time.sleep(max(0, step - (time.monotonic() - began)))
    sent = [k for k, _ in s.sent]
    print(f"{len(sent)} updates, levels {sorted({str(k) for k in sent})}", flush=True)
    time.sleep(3)
    print("after it stopped:", [(k, len(b)) for k, b in s.sent[len(sent):]], flush=True)
    select.select([s.c], [], [], 600)


if __name__ == "__main__":
    main(*sys.argv[1:])
