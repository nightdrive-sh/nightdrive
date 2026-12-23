"""What a photo says of itself: when it was taken, its size as it is looked at, the camera, and a fingerprint that
stays its own when it moves. GExiv2 reads only the headers, some 0.1 ms a photo, HEIC and WebP too."""
import hashlib
import os
import re
import time

SAMPLE = 64 * 1024      # bytes read from each end for the fingerprint
WHOLE = {".bmp", ".tif", ".tiff"}     # not compressed: two may differ in the middle alone
DATES = ("Exif.Photo.DateTimeOriginal", "Exif.Photo.DateTimeDigitized", "Exif.Image.DateTime")
_gexiv2 = None


def gexiv2():
    """The library, None without it (dates are then the files' own). 0.16 is Fedora 44's name for it, 0.10 the one
    before"""
    global _gexiv2
    if _gexiv2 is None:
        _gexiv2 = False
        try:
            import gi
            for version in ("0.16", "0.10"):
                try:
                    gi.require_version("GExiv2", version)
                    break
                except ValueError:
                    pass
            from gi.repository import GExiv2
            GExiv2.log_set_level(GExiv2.LogLevel.MUTE)     # a camera's odd tags would fill stderr
            _gexiv2 = GExiv2
        except (ImportError, ValueError):
            pass
    return _gexiv2 or None


def key(path, size):
    """The photo's fingerprint: its thumbnail's name. Of its content and not its path, so a photo moved to another
    folder, to the Trash or to another store keeps its thumbnail; of its ends and size only, as reading a library of
    hundreds of GB through would take hours (and a store elsewhere would have to be fetched)"""
    h = hashlib.sha256(str(size).encode())
    with open(path, "rb") as f:
        if size <= 2 * SAMPLE or os.path.splitext(path)[1].lower() in WHOLE:
            while part := f.read(1 << 20):
                h.update(part)
        else:
            h.update(f.read(SAMPLE))
            f.seek(-SAMPLE, os.SEEK_END)
            h.update(f.read(SAMPLE))
    return h.hexdigest()[:32]


def date(text):
    """EXIF's "2026:12:22 14:03:11" as 2026-12-22T14:03:11, the clock's time where it was taken; None for a date that
    isn't one (a camera never set writes zeros) or is yet to come"""
    m = re.match(r"(\d{4})[:-](\d\d)[:-](\d\d)[ T](\d\d):(\d\d):(\d\d)", text or "")
    if not m:
        return None
    iso = "{}-{}-{}T{}:{}:{}".format(*m.groups())
    try:
        t = time.strptime(iso, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        return None
    return iso if 1800 < t.tm_year <= time.localtime().tm_year + 1 else None


def camera(make, model):
    """ "Apple" and "iPhone 15" → "Apple iPhone 15"; "Canon" and "Canon EOS R6" → "Canon EOS R6" """
    make, model = (make or "").strip(" \0"), (model or "").strip(" \0")
    if not model or model.lower().startswith(make.lower()):
        return model or make or None
    return f"{make} {model}"


def read(path, mtime_ns):
    """{taken, dated (exif or file), width, height, turn, camera} of the file at path. Its size is as it is looked at,
    after the EXIF turn, None when the headers don't say (thumbs.py fills it in)"""
    out = {"taken": None, "dated": "file", "width": None, "height": None, "turn": 1, "camera": None}
    lib = gexiv2()
    if lib:
        try:
            m = lib.Metadata()
            m.open_path(path)
            tag = lambda t: m.get_tag_string(t) if m.has_tag(t) else None     # noqa: E731
            taken = next(filter(None, (date(tag(t)) for t in DATES)), None)
            if taken:
                out.update(taken=taken, dated="exif")
            turn = int(m.get_orientation())
            w, h = m.get_pixel_width(), m.get_pixel_height()
            out["turn"] = turn if 1 <= turn <= 8 else 1
            if w > 0 and h > 0:
                out.update(zip(("width", "height"), (h, w) if out["turn"] >= 5 else (w, h)))
            out["camera"] = camera(tag("Exif.Image.Make"), tag("Exif.Image.Model"))
        except Exception:       # GLib.Error: no picture, or half of one
            pass
    if not out["taken"]:
        try:
            t = time.localtime(mtime_ns // 10**9)
        except (OverflowError, ValueError, OSError):
            t = time.localtime(0)
        out["taken"] = f"{t.tm_year:04}" + time.strftime("-%m-%dT%H:%M:%S", t)
    return out
