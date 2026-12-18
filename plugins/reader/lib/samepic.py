"""The article's own picture (the hero, shown above the headline) again at the start of its text: a page often repeats it
there in another size or from another address (WordPress's -300x200 copies, ?w= and srcset versions, a CDN in front of
it). It is shown once, at the top, and the better of the two (more pixels) is the one kept (#5413).

Two pictures are the same when their addresses come down to the same file name, or, failing that (a hero kept without
its address, a CDN that renames), when a small difference hash of their cached files matches and their shapes agree.
"""
import os
import re
from urllib.parse import parse_qs, unquote, urlsplit

HASH_BITS = 8           # of 64 the difference hashes may differ in and still be the same picture, rescaled or recompressed
SHAPE = 0.04            # how far apart the two shapes (width / height) may be for the hash to count
MIN_STEM = 6            # a file name shorter than this ("1.jpg", "image") says too little on its own

# A picture's size, crop or copy in its file name: WordPress's -300x200, -scaled, -e1712345678 (edited), @2x
_SIZE = re.compile(r"(-\d+x\d+|-scaled|-e\d{9,}|@\dx|_\d+x\d+)$")
_EXT = re.compile(r"\.(jpe?g|png|gif|webp|avif)$")


def _unwrap(url):
    """The picture's own address behind a resizing proxy (Next.js's /_next/image?url=, Cloudflare's /cdn-cgi/image/…/,
    Jetpack's i0.wp.com/host/path)."""
    parts = urlsplit(url)
    q = parse_qs(parts.query)
    for key in ("url", "u", "src", "image"):
        inner = (q.get(key) or [""])[0]
        if inner.startswith(("http://", "https://", "/")):
            return _unwrap(unquote(inner))
    path = parts.path
    m = re.match(r"^/cdn-cgi/image/[^/]+/(.+)$", path)
    if m:
        return _unwrap(m.group(1) if m.group(1).startswith("http") else "/" + m.group(1))
    if re.match(r"^i\d\.wp\.com$", parts.netloc):
        return "//" + path.lstrip("/")
    return url


def key(url):
    """What two addresses of one picture have in common: its file name without size, copy or type."""
    if not url:
        return ""
    path = unquote(urlsplit(_unwrap(url)).path).rstrip("/")
    stem = path.rsplit("/", 1)[-1].lower()
    while True:
        new = _SIZE.sub("", _EXT.sub("", stem))
        if new == stem:
            break
        stem = new
    if len(stem) >= MIN_STEM:
        return stem
    # A name too short to tell pictures apart: the folder it is in has to agree too
    return (path.rsplit("/", 1)[0] + "/" + stem).lower() if stem else ""


def dhash(path):
    """A 64-bit difference hash of the picture at path (each pixel against its right neighbour, 9×8 grey), or None
    when it can't be read. GdkPixbuf decodes it: python3-gobject is one of Nightdrive's packages."""
    if not path or not os.path.exists(path):
        return None
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 9, 8, False)
    except Exception:       # no gi, or GLib.Error for a file it can't decode: no hash, not a failed article
        return None
    n, stride, px = pb.get_n_channels(), pb.get_rowstride(), pb.get_pixels()
    bits = 0
    for y in range(8):
        row = [sum(px[y * stride + x * n + c] * w for c, w in ((0, 299), (1, 587), (2, 114))) for x in range(9)]
        for x in range(8):
            bits = bits << 1 | (row[x] > row[x + 1])
    return bits


def _shape(w, h):
    return w / h if w and h else 0


def same(hero, block, hashes):
    """Is the picture of an article's image block (src, path, iw, ih) the hero (url, path, w, h)?"""
    if hero.get("path") and hero["path"] == block.get("path"):
        return True
    a, b = key(hero.get("url", "")), key(block.get("src", ""))
    if a and a == b:
        return True
    ra, rb = _shape(hero.get("w"), hero.get("h")), _shape(block.get("iw"), block.get("ih"))
    if not ra or not rb or abs(ra - rb) > SHAPE * max(ra, rb):
        return False
    for p in (hero.get("path"), block.get("path")):
        if p not in hashes:
            hashes[p] = dhash(p)
    ha, hb = hashes[hero.get("path")], hashes[block.get("path")]
    return ha is not None and hb is not None and bin(ha ^ hb).count("1") <= HASH_BITS


def drop_hero(blocks, hero):
    """(blocks, better): the blocks without the hero's picture again, and the copy of it with more pixels than the hero
    has, if one was there ({ path, w, h, url }), else None. The text's other pictures stay."""
    if not hero or not hero.get("path"):
        return blocks, None
    hashes, keep, better = {}, [], None
    best = (hero.get("w") or 0) * (hero.get("h") or 0)
    for b in blocks:
        if b.get("t") == "img" and b.get("path") and same(hero, b, hashes):
            if (b.get("iw") or 0) * (b.get("ih") or 0) > best:
                best = b["iw"] * b["ih"]
                better = {"path": b["path"], "w": b["iw"], "h": b["ih"], "url": b.get("src", "")}
            continue
        keep.append(b)
    return keep, better
