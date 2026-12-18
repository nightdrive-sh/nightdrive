"""Pictures into the cache, with their size: the front page lays its stories out by the pictures' shapes before it has
loaded one. The size is read from the file's header (JPEG, PNG, GIF, WebP), so nothing beyond Python is needed.
"""
import hashlib
import os
import struct

import net
import store

MAX_BYTES = 6 * 1024 * 1024     # a bigger picture isn't fetched
MIN_SIDE = 160                  # smaller ones are icons, avatars and tracking pixels, not an article's picture
TYPES = {b"\xff\xd8": ".jpg", b"\x89P": ".png", b"GI": ".gif", b"RI": ".webp"}


def size(data):
    """(width, height) from the header, or None."""
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", data[16:24])
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack("<HH", data[6:10])
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            chunk = data[12:16]
            if chunk == b"VP8 ":
                w, h = struct.unpack("<HH", data[26:30])
                return w & 0x3FFF, h & 0x3FFF
            if chunk == b"VP8L":
                b = data[21:25]
                return 1 + (((b[1] & 0x3F) << 8) | b[0]), 1 + (((b[3] & 0xF) << 10) | (b[2] << 2) | ((b[1] & 0xC0) >> 6))
            if chunk == b"VP8X":
                return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
        if data[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                length = struct.unpack(">H", data[i + 2:i + 4])[0]
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return w, h
                i += 2 + length
    except (struct.error, IndexError):
        pass
    return None


def path_for(url):
    return os.path.join(store.IMAGE_DIR, hashlib.sha1(url.encode()).hexdigest()[:20])


def fetch(url, referer="", local=False):
    """{ path, w, h, url } of the picture at url, fetched once into the cache; None if it isn't one worth showing."""
    if not url or not url.startswith(("http://", "https://")):
        return None
    base = path_for(url)
    for ext in TYPES.values():
        p = base + ext
        if os.path.exists(p):
            with open(p, "rb") as f:
                wh = size(f.read(65536))
            return {"path": p, "w": wh[0], "h": wh[1], "url": url} if wh else None
    if os.path.exists(base + ".none"):          # tried before: not a picture, or too small
        return None
    try:
        data = net.get(url, limit=MAX_BYTES, referer=referer, local=local)[0]
    except net.Error:
        return None
    ext = TYPES.get(data[:2])
    wh = size(data) if ext else None
    os.makedirs(store.IMAGE_DIR, exist_ok=True)
    if not wh or min(wh) < MIN_SIDE:
        open(base + ".none", "w").close()
        return None
    with open(base + ext, "wb") as f:
        f.write(data)
    # Its address too: samepic.py knows the hero again in the text by it (#5413)
    return {"path": base + ext, "w": wh[0], "h": wh[1], "url": url}
