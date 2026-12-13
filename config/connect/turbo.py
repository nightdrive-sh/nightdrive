"""Pixels for nightdrive connect's window (#5074): the picture's memory, and what fills it.

libturbojpeg takes wayvnc's JPEG tiles apart, through ctypes: each call lets the other threads run, so a few of them
share a picture (decoder.py). gtk-vnc did all of it in one thread, and JPEG through gdk-pixbuf, which starts a program
for each picture: wayvnc sends one per 64x64 tile. Lossless tiles take Python's own slices (about 20 us each), as only
what stands still comes so. Without libturbojpeg the other computer is asked for lossless tiles only.
"""
import ctypes
import threading

BGRX = 3                        # TJPF_BGRX: cairo's RGB24 in memory on a little-endian computer
FLAGS = 2048 | 256              # TJFLAG_FASTDCT, TJFLAG_FASTUPSAMPLE
MOST = 16384                    # px on a side: far past any screen, so a broken size never asks for all the memory

try:
    _tj = ctypes.CDLL("libturbojpeg.so.0")
except OSError:
    _tj = None
_local = threading.local()      # a decompressor is one thread's at a time

if _tj:
    _tj.tjInitDecompress.restype = ctypes.c_void_p
    _tj.tjDecompress2.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]


def has_jpeg():
    return _tj is not None


class Memory:
    """A bytearray and its address. It can't be resized while the address is held, and lives as long as this does."""

    def __init__(self, size):
        self.data = bytearray(size)
        self.hold = (ctypes.c_char * size).from_buffer(self.data)
        self.addr = ctypes.addressof(self.hold)


class Canvas(Memory):
    """The other screen's picture: cairo's RGB24 (BGRX in memory), rows w * 4 bytes apart."""

    def __init__(self, w, h):
        if not (0 < w <= MOST and 0 < h <= MOST):
            raise ValueError(f"a screen of {w}x{h}")
        super().__init__(w * h * 4)
        self.w, self.h, self.stride = w, h, w * 4

    def jpeg(self, memory, tiles):
        """tiles: [(offset, length, x, y, w, h)] of JPEGs in memory, each inside the picture. A broken one is skipped:
        it counts as lossy like the others, so a sharp one comes for it soon (sharpness.py)."""
        h = getattr(_local, "handle", None)
        if not h:
            h = _local.handle = _tj.tjInitDecompress()
        one, src, dst, stride = _tj.tjDecompress2, memory.addr, self.addr, self.stride
        for off, size, x, y, w, hh in tiles:
            one(h, src + off, size, dst + y * stride + x * 4, w, stride, hh, BGRX, FLAGS)

    def raw(self, memory, at, x, y, w, h):
        """w * h * 4 bytes of pixels from at in memory, rows together."""
        to, row = self.addr + y * self.stride + x * 4, w * 4
        if w == self.w:
            ctypes.memmove(to, memory.addr + at, row * h)
            return
        data = self.data
        to = y * self.stride + x * 4
        for i in range(at, at + row * h, row):
            data[to:to + row] = memory.data[i:i + row]
            to += self.stride

    def blit(self, pixels, x, y, w, h):
        """pixels: w * h * 4 bytes, rows together."""
        row, at, data = w * 4, y * self.stride + x * 4, self.data
        for i in range(0, row * h, row):
            data[at:at + row] = pixels[i:i + row]
            at += self.stride

    def rgb(self, pixels, x, y, w, h):
        """pixels: w * h * 3 bytes, red first, rows together: a lossless tile."""
        out = bytearray(w * h * 4)
        out[0::4], out[1::4], out[2::4] = pixels[2::3], pixels[1::3], pixels[0::3]
        self.blit(out, x, y, w, h)
