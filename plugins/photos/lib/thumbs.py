"""The thumbnails: two sizes of each photo in the cache, named by its fingerprint (meta.key), so a photo that moves
keeps them and they show with the original on another machine. Not the desktop's shared ~/.cache/thumbnails, which is
keyed by path and holds squares' worth: the timeline's rows are of one height, whatever a photo's shape.

GdkPixbuf draws them, whose readers (glycin) each run in a sandbox of their own: some 30 a second of a phone's 12 MP."""
import contextlib
import os
import tempfile
import time

import index
import library

SIZES = {"large": (1536, 512), "small": (480, 160)}    # a tile's row at 2×; the zoomed-out timeline's
WORKERS = max(2, min(6, (os.cpu_count() or 4) - 2))    # more gain nothing: the readers are processes of their own
MAX_BYTES = 300_000_000     # an original larger than this isn't decoded
RETRY = 7 * 86400           # s until one that couldn't be drawn is tried again: its reader may be installed by then


def folder(source, size):
    return library.place(source.root) / size


def made(source):
    """The keys that have their thumbnails: large is written last. A listing, not a stat for each photo"""
    try:
        return set(os.listdir(folder(source, "large")))
    except OSError:
        return set()


def _pixbuf():
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
    except (ImportError, ValueError):
        raise library.LibraryError("Thumbnails need python3-gobject and gdk-pixbuf2.") from None
    return GdkPixbuf


def glib_error():
    from gi.repository import GLib
    return GLib.Error


def _fit(w, h, box):
    k = min(box[0] / w, box[1] / h, 1)
    return max(1, round(w * k)), max(1, round(h * k))


def load(path, width, height, turn, box=SIZES["large"]):
    """The picture the right way up, small enough for the box, and its own size as it is looked at"""
    P = _pixbuf()
    if not width or not height:
        _, w, h = P.Pixbuf.get_file_info(path)
        if w < 1 or h < 1:
            raise ValueError("not a picture")
        width, height = (h, w) if turn >= 5 else (w, h)
    # Asked for by its longer side, which is the same before and after a turn: the loader scales before the EXIF turn,
    # but an iPhone's HEIC, which says its turn twice, comes from it turned already
    side = max(_fit(width, height, box))
    pb = P.Pixbuf.new_from_file_at_scale(path, side, side, True)
    pb = pb.apply_embedded_orientation() or pb
    # Turned though the headers didn't say so: its shape is nearer the other way round. Not by which side is longer,
    # as 4000 × 3999 comes out 512 × 512
    pw, ph = pb.get_width(), pb.get_height()
    if abs(pw * height - ph * width) > abs(pw * width - ph * height):
        width, height = height, width
    return pb, width, height


def _seen_through(pb):
    """Whether anything shows through it: most screenshots have an alpha channel with nothing in it"""
    if not pb.get_has_alpha():
        return False
    data, stride, w = pb.get_pixels(), pb.get_rowstride(), pb.get_width()
    return any(min(data[y * stride + 3:y * stride + w * 4:4]) < 255 for y in range(pb.get_height()))


def _opaque(pb):
    """Without its alpha channel, which the JPEG writer refuses"""
    P = _pixbuf()
    if not pb.get_has_alpha():
        return pb
    w, h = pb.get_width(), pb.get_height()
    out = P.Pixbuf.new(P.Colorspace.RGB, False, 8, w, h)
    out.fill(0xFFFFFFFF)
    pb.composite(out, 0, 0, w, h, 0, 0, 1, 1, P.InterpType.NEAREST, 255)
    return out


def _save(pb, d, size, key):
    P = _pixbuf()
    w, h = _fit(pb.get_width(), pb.get_height(), SIZES[size])
    if (w, h) != (pb.get_width(), pb.get_height()):
        pb = pb.scale_simple(w, h, P.InterpType.BILINEAR)
    write(pb, d, key, "85")


def write(pb, d, key, quality):
    """The picture as d/key, whole or not at all"""
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=library.cache(), prefix=".thumb-")     # beside, so made() never lists half a one
    os.close(fd)
    try:
        # No ending in the name, as it may be either: Qt goes by the content
        if _seen_through(pb):
            pb.savev(tmp, "png", [], [])
        else:
            _opaque(pb).savev(tmp, "jpeg", ["quality"], [quality])
        os.replace(tmp, d / key)
    except glib_error() as e:      # not the picture's fault: a full disk
        raise OSError(f"can't write a picture: {e.message}") from None
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp)


def draw(source, path, key, size, mtime, width, height, turn):
    """Both sizes into the cache; the photo's size as it is looked at, None when it can't be drawn, False when the file
    isn't the one indexed any more: its picture under the old one's key would stay there. Raises when the cache can't
    be written, which says nothing of the photo"""
    got = None
    if size <= MAX_BYTES:
        with contextlib.suppress(glib_error(), ValueError):     # half a file, a kind without its reader
            got = load(path, width, height, turn)
    try:
        st = os.stat(path)
    except OSError:
        return False
    if (st.st_size, library.mtime(st)) != (size, mtime):
        return False
    if not got:
        return None
    pb, width, height = got
    _save(pb, folder(source, "small"), "small", key)
    _save(pb, folder(source, "large"), "large", key)
    return width, height


def take(source, path, key):
    """A larger one drawn on another computer (cloud/pictures.py) into the cache, with the smaller made of it. Whether it was one"""
    try:
        _, w, h = _pixbuf().Pixbuf.get_file_info(str(path))
        if not (0 < w <= SIZES["large"][0] and 0 < h <= SIZES["large"][1]):
            return False
        _save(_pixbuf().Pixbuf.new_from_file(str(path)), folder(source, "small"), "small", key)
        folder(source, "large").mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(path, 0o600)
        os.replace(path, folder(source, "large") / key)
        return True
    except (OSError, TypeError, glib_error()):          # none came, or half of one
        return False


def missing(db, source, files=None, retry=False):
    """[(file, key, size, mtime, width, height, turn)] of the source's without a thumbnail, one for each key: files' in
    their order (what a window shows now), or the library's, newest first; retry takes the broken ones too"""
    have, out = made(source), {}
    cols = "file, key, size, mtime, width, height, turn"
    if files is not None:
        rows = [db.execute(f"SELECT {cols} FROM photos WHERE file = ? AND store = ?",
                           (os.fsencode(f), source.name)).fetchone() for f in files]
    else:
        rows = db.execute(f"SELECT {cols} FROM photos WHERE store = ? AND (broken IS NULL OR broken < ?) "
                          "ORDER BY taken DESC", (source.name, int(time.time()) + (1 if retry else -RETRY))).fetchall()
    for r in rows:
        if r and r[1] not in have:
            out.setdefault(r[1], (os.fsdecode(r[0]), *r[1:]))
    return list(out.values())


def make(db, source, todo, done=None):
    """Draws todo (missing()'s rows) side by side; done(file, key) after each. Returns how many were drawn"""
    def one(r):
        path = source.local(r[0])
        return r, path, path and draw(source, path, *r[1:])
    if todo:
        _pixbuf()       # not first in the threads: gi loads its parts wrong when two ask at once
    from concurrent.futures import ThreadPoolExecutor      # here: a fifth of an answer's time, which draws nothing
    n = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        try:
            for (file, key, _, _, w, h, _), path, size in pool.map(one, todo):
                if size:
                    n += 1
                    if size != (w, h):
                        db.execute("UPDATE photos SET width = ?, height = ? WHERE key = ?", (*size, key))
                        index.bump(db)
                    db.execute("UPDATE photos SET broken = NULL WHERE key = ? AND broken IS NOT NULL", (key,))
                    if done:
                        done(file, key)
                elif path and size is None:
                    db.execute("UPDATE photos SET broken = ? WHERE key = ?", (int(time.time()), key))
        except BaseException:
            pool.shutdown(cancel_futures=True)              # ^C, or the window went: not the thousands still waiting
            raise
    return n


def remove(source, keys):
    """Every picture of them in the cache: the photos were deleted for good"""
    for key in keys:
        for d in (*(folder(source, s) for s in SIZES), library.place(source.root) / "view"):
            with contextlib.suppress(OSError):
                os.unlink(d / key)


def _sweep():
    """The half-made ones of a run that was killed; an hour old, as `photos thumbs` may be at its own now"""
    for p in library.cache().glob(".thumb-*"):
        with contextlib.suppress(OSError):
            if p.stat().st_mtime < time.time() - 3600:
                p.unlink()


def fill(db, source, done=None, wait=None, retry=False):
    """Every missing thumbnail, those of photos that came meanwhile too, and the long gone ones' removed. One process
    at a time: None when another is at it already"""
    n = 0
    with index.lock("thumbs", wait) as mine:
        if not mine:
            return None
        _sweep()
        tried = set()
        while todo := [r for r in missing(db, source, retry=retry) if r[1] not in tried]:
            part = todo[:200]           # in parts: a photo taken during the first long run comes next, not last
            tried.update(r[1] for r in part)
            n += make(db, source, part, done)
        remove(source, index.orphans(db, made(source)))
    return n
