"""The article's own picture (the hero, shown above the headline) again at the start of its text: a page often repeats it
there in another size or from another address (WordPress's -300x200 copies, ?w= and srcset versions, a CDN in front of
it). It is shown once, at the top, and the better of the two (more pixels) is the one kept (#5413).

Only the text's first picture is looked at, and only near its start: a picture further on is the text's own.
Two pictures are the same when their addresses come down to the same file name (a generic one, "image-asset.jpeg",
"original.jpg", only with its folder and query too), or, failing that (a hero kept without its address, a CDN that
renames), when a difference hash of their cached files matches and their shapes agree.
"""
import os
import re
from urllib.parse import parse_qs, unquote, urlsplit

HASH_SIDE = 16          # the hash's grid: 16×16 cells, fine enough that two screenshots of one app don't match
HASH_BITS = 24          # of 512 they may differ in: a copy rescaled to 300 px at JPEG quality 30 is ~7, other photos 80+
SHAPE = 0.04            # how far apart the two shapes (width / height) may be for the hash to count
MIN_STEM = 8            # a file name shorter than this ("1.jpg", "hero") says too little on its own
LEAD = 2                # text blocks the copy may come after: one after the first paragraphs is the text's own picture
# Names a site gives every picture: with them the folder and the query tell the pictures apart
GENERIC = {"image-asset", "full-size", "featured-image", "hero-image", "main-image", "default-image"}
# A query's size and format: another copy of one picture, not another picture
_SIZE_QUERY = {"w", "h", "width", "height", "resize", "fit", "crop", "format", "fm", "quality", "q", "auto", "dpr",
               "ssl", "strip", "v", "ver", "zoom", "sharpen"}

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
    parts = urlsplit(_unwrap(url))
    path = unquote(parts.path).rstrip("/")
    stem = path.rsplit("/", 1)[-1].lower()
    while True:
        new = _SIZE.sub("", _EXT.sub("", stem))
        if new == stem:
            break
        stem = new
    if not stem:
        return ""
    # A name of its own: long enough, not one every picture gets, more than one word, not a script's (getimage.ashx)
    if len(stem) >= MIN_STEM and stem not in GENERIC and not stem.isalpha() and re.fullmatch(r"[\w-]+", stem):
        return stem
    # A name that doesn't tell pictures apart ("original", "image-asset", "getimage.ashx?id=2"): the folder it is in and
    # the query besides its size have to agree too
    query = sorted((k, v) for k, vs in parse_qs(parts.query).items() if k.lower() not in _SIZE_QUERY for v in vs)
    return (path.rsplit("/", 1)[0] + "/" + stem).lower() + ("?" + repr(query) if query else "")


def dhash(path):
    """A hash of the picture at path (grey, 2 × HASH_SIDE² bits), or None
    when it can't be read. GdkPixbuf decodes it: python3-gobject is one of Nightdrive's packages."""
    if not path or not os.path.exists(path):
        return None
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, HASH_SIDE + 1, HASH_SIDE, False)
    except Exception:       # no gi, or GLib.Error for a file it can't decode: no hash, not a failed article
        return None
    n, stride, px = pb.get_n_channels(), pb.get_rowstride(), pb.get_pixels()
    grid = [[sum(px[y * stride + x * n + c] * w for c, w in ((0, 299), (1, 587), (2, 114)))
             for x in range(HASH_SIDE + 1)] for y in range(HASH_SIDE)]
    mean = sum(map(sum, grid)) / (HASH_SIDE * (HASH_SIDE + 1))
    # Two hashes in one: each cell darker than its right neighbour (the dhash), and each cell brighter than the mean. The
    # dhash alone sees only light-to-dark steps: lines of text on a light page give it none, and every screenshot of one
    # app the same hash; the mean's bits see where the lines end
    bits = 0
    for row in grid:
        for x in range(HASH_SIDE):
            bits = bits << 2 | (row[x] > row[x + 1]) << 1 | (row[x] > mean)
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
    """(blocks, better): the blocks without the hero's picture again at the start of the text, and that copy if it has
    more pixels than the hero ({ path, w, h, url }), else None. The text's other pictures stay."""
    if not hero or not hero.get("path"):
        return blocks, None
    # The text's first picture, if no more than LEAD text blocks come before it
    i = next((i for i, b in enumerate(blocks) if b.get("t") == "img"), None)
    if i is None or i > LEAD or not blocks[i].get("path") or not same(hero, blocks[i], {}):
        return blocks, None
    b, better = blocks[i], None
    if (b.get("iw") or 0) * (b.get("ih") or 0) > (hero.get("w") or 0) * (hero.get("h") or 0):
        better = {"path": b["path"], "w": b["iw"], "h": b["ih"], "url": b.get("src", "")}
    return blocks[:i] + blocks[i + 1:], better
