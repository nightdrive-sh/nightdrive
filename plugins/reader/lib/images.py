"""Pictures into the cache, with their size: the front page lays its stories out by the pictures' shapes before it has
loaded one. The size is read from the file's header (JPEG, PNG, GIF, WebP), so nothing beyond Python is needed.

A WebP is kept as a JPEG (a PNG if it has see-through parts): Qt reads WebP only with qt6-qtimageformats, which isn't
installed, as it would put some twenty readers into every Qt app, Mail's pictures from strangers too (#5153). GdkPixbuf's
glycin loaders read it instead, in a sandbox of their own, as Files' preview does (#5453); about 0.1 s a picture, once.
"""
import contextlib
import hashlib
import os
import struct
import tempfile

import net
import store

MAX_BYTES = 6 * 1024 * 1024     # a bigger picture isn't fetched
MIN_SIDE = 160                  # smaller ones are icons, avatars and tracking pixels, not an article's picture
MAX_PIXELS = 40_000_000         # a WebP bigger than this isn't decoded: a few KB may claim 16383², a GB of pixels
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


def _pixbuf(data):
    """The picture decoded by GdkPixbuf (glycin), or None where it can't be read or GObject isn't there."""
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        loader = GdkPixbuf.PixbufLoader()
        loader.write(data)
        loader.close()
        return loader.get_pixbuf()
    except Exception:           # ImportError, ValueError (no GdkPixbuf), GLib.Error (damaged, or no loader for it)
        return None


def write(data, base):
    """data written to base + its extension, a WebP turned into a JPEG or PNG Qt can show; the path written. A WebP
    GdkPixbuf can't read is written as it came: Qt shows it where its plugin is installed."""
    ext = TYPES[data[:2]]
    wh = size(data) if ext == ".webp" else None
    pb = _pixbuf(data) if wh and wh[0] * wh[1] <= MAX_PIXELS else None
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(base), prefix=".part-")
    try:
        if pb:
            ext = ".png" if pb.get_has_alpha() else ".jpg"
            os.close(fd)
            if ext == ".png":
                pb.savev(tmp, "png", [], [])
            else:
                pb.savev(tmp, "jpeg", ["quality"], ["90"])
        else:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
        # Under a hidden name first: the window never loads a half-written picture
        os.replace(tmp, base + ext)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return base + ext


def turned(path):
    """A WebP in the cache, fetched before they were turned (#5453), as a JPEG or PNG: its new path, or None where it is
    no WebP or can't be read. Another story with the same picture finds the one already turned."""
    if not path or not path.endswith(".webp"):
        return None
    base = path[:-len(".webp")]
    for ext in (".jpg", ".png"):
        if os.path.exists(base + ext):
            return base + ext
    try:
        with open(path, "rb") as f:
            data = f.read(MAX_BYTES + 1)
        if not size(data):
            return None
        new = write(data, base)
    except OSError:
        return None
    if new == path:             # GdkPixbuf couldn't read it: kept
        return None
    # Another fetch, or the window opening an article, may have turned it meanwhile: the same picture either way
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)
    return new


def path_for(url):
    return os.path.join(store.IMAGE_DIR, hashlib.sha1(url.encode()).hexdigest()[:20])


def fetch(url, referer="", local=False, strict=False):
    """{ path, w, h, url } of the picture at url, fetched once into the cache; None if it isn't one worth showing.
    strict: a picture that didn't come (no network, the server's error) raises net.Error rather than None, so an
    article's text keeps its place to fetch it again (fetch.article_text, offline.py)."""
    if not url or not url.startswith(("http://", "https://")):
        return None
    base = path_for(url)
    for ext in TYPES.values():
        p = base + ext
        if os.path.exists(p):
            p = turned(p) or p
            try:
                with open(p, "rb") as f:
                    wh = size(f.read(65536))
            except FileNotFoundError:   # turned by another meanwhile: its JPEG or PNG
                p = turned(p)
                if not p:
                    return None
                with open(p, "rb") as f:
                    wh = size(f.read(65536))
            return {"path": p, "w": wh[0], "h": wh[1], "url": url} if wh else None
    if os.path.exists(base + ".none"):          # tried before: not a picture, or too small
        return None
    try:
        data = net.get(url, limit=MAX_BYTES, referer=referer, local=local)[0]
    except net.Error:
        if strict:
            raise
        return None
    ext = TYPES.get(data[:2])
    wh = size(data) if ext else None
    os.makedirs(store.IMAGE_DIR, exist_ok=True)
    if not wh or min(wh) < MIN_SIDE:
        open(base + ".none", "w").close()
        return None
    # Its address too: samepic.py knows the hero again in the text by it (#5413)
    return {"path": write(data, base), "w": wh[0], "h": wh[1], "url": url}
