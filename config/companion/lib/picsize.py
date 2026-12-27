"""A picture's width and height from its first bytes, as it is shown (a photo's turn counted): a conversation reserves a
sent picture's place before it loads (sentpics.js, #6091). Read here rather than by ImageMagick's identify: a thread is
read every few seconds, and a process for each picture in it is too much. None when the bytes don't say."""
import struct

HEAD = 256 * 1024       # how much of a file is enough: a JPEG's size comes after its EXIF and colour profile
# A JPEG's frame headers: SOF0–SOF15 without DHT (C4), JPG (C8) and DAC (CC)
FRAMES = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def size(head):
    """(width, height) or None"""
    try:
        got = _size(head)
    except (struct.error, IndexError):
        return None
    return got if got and min(got) > 0 else None


def _size(h):
    if h.startswith(b"\x89PNG\r\n\x1a\n"):
        return struct.unpack(">II", h[16:24])
    if h[:6] in (b"GIF87a", b"GIF89a"):
        return struct.unpack("<HH", h[6:10])
    if h[:4] == b"RIFF" and h[8:12] == b"WEBP":
        return _webp(h)
    if h.startswith(b"\xff\xd8\xff"):
        return _jpeg(h)
    if h.startswith(b"BM"):
        w, up = struct.unpack("<ii", h[18:26])
        return w, abs(up)       # negative: its rows from the top down
    return None


def _webp(h):
    kind = h[12:16]
    if kind == b"VP8X":
        return 1 + int.from_bytes(h[24:27], "little"), 1 + int.from_bytes(h[27:30], "little")
    if kind == b"VP8L":
        bits, = struct.unpack("<I", h[21:25])
        return 1 + (bits & 0x3FFF), 1 + (bits >> 14 & 0x3FFF)
    if kind == b"VP8 ":
        w, high = struct.unpack("<HH", h[26:30])
        return w & 0x3FFF, high & 0x3FFF
    return None


def _jpeg(h):
    at, turned = 2, False
    while at + 4 <= len(h):
        if h[at] != 0xFF:
            return None
        mark = h[at + 1]
        if mark == 0xFF:        # filler before a marker
            at += 1
            continue
        length, = struct.unpack(">H", h[at + 2:at + 4])
        if mark in FRAMES:
            high, w = struct.unpack(">HH", h[at + 5:at + 9])
            return (high, w) if turned else (w, high)
        if mark == 0xE1:
            turned = turned or _turned(h[at + 4:at + 2 + length])
        at += 2 + length
    return None


def _turned(exif):
    """Whether EXIF's orientation lays the picture on its side (5–8), as a phone's photo held upright"""
    if not exif.startswith(b"Exif\0\0"):
        return False
    t = exif[6:]
    end = {b"II": "<", b"MM": ">"}.get(t[:2])
    if not end:
        return False
    try:
        at, = struct.unpack(end + "I", t[4:8])
        for i in range(struct.unpack(end + "H", t[at:at + 2])[0]):
            tag, _, _, value = struct.unpack(end + "HHIH", t[at + 2 + i * 12:at + 12 + i * 12])
            if tag == 0x0112:
                return 5 <= value <= 8
    except struct.error:
        pass
    return False
