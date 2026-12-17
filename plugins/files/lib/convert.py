"""A picture turned into a JPG or a PNG by Files itself (#5169): what Claude's convert proposal makes once accepted
(chat_apply.py), never a command anyone writes. Its own Python with no Claude in it, so Files' menu could use it too.

The reader is GdkPixbuf, with the glycin loaders packages.txt lists for Files' preview (#5153): HEIC/HEIF (with
libheif-ffmpeg's HEVC decoder), AVIF, WebP, TIFF, PNG and JPG, each read in glycin's sandbox, a picture from anyone
being a file from anyone. It turns the picture as it reads it (a HEIF's irot or its EXIF's orientation, one of them),
so the new file is drawn upright and its EXIF says so (orientation 1). Not libheif's heif-convert nor vips: neither is
installed here, and both would read a stranger's file outside a sandbox. Not ImageMagick: it has no HEIF here.

The metadata goes along with exiv2 (packages.txt; Claude's files_read reads the taken date with it too): EXIF with
the taken date and camera, IPTC and XMP, the embedded thumbnail left out, as it is drawn the old way up. The
file's own modified time is kept as well, so a folder sorted by date keeps its order. JPG at quality 92 (an iPhone's
HEIC is about that), PNG lossless; no resize unless most (px, the longer side) is given, and never larger.

The new file is written under a hidden name beside where it goes, checked to open, then given its name with
RENAME_NOREPLACE: one that came meanwhile is never written over, and a failed one leaves nothing that looks done."""

import os
import shutil
import struct
import subprocess
import tempfile
import warnings
from pathlib import Path

import fsops

READS = (".heic", ".heif", ".avif", ".webp", ".tif", ".tiff", ".png", ".jpg", ".jpeg")
WRITES = {"jpg": "jpeg", "png": "png"}
SAME = {".jpeg": "jpg", ".jpg": "jpg", ".png": "png"}
QUALITY = "92"
MOST = (256, 16384)            # the longer side's limits a resize may ask for
WHITE = 0xFFFFFF               # what a see-through part becomes in a JPG
MOVING = (".webp", ".avif", ".png")     # those that may be animated (APNG, an AVIF sequence)
IFDS = 1000                    # a TIFF's pages counted at most


class Failed(Exception):
    """Why this picture wasn't converted, in words for the card"""


def _pixbuf():
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    return GdkPixbuf


def can(path, to):
    """"" when path can become a `to` (jpg, png), else why not"""
    suffix = Path(path).suffix.lower()
    if to not in WRITES:
        return "it converts to jpg or png"
    if suffix not in READS:
        return "it isn't a picture Files converts (HEIC, HEIF, AVIF, WebP, TIFF, PNG, JPG)"
    if SAME.get(suffix) == to:
        return f"it is a {to.upper()} already"
    return ""


def target(path, to):
    """IMG_0546.heic → IMG_0546.jpg, beside it"""
    return Path(path).with_suffix("." + to)


def ready():
    """"" when this machine can convert, else why not"""
    try:
        _pixbuf()
    except (ImportError, ValueError):
        return "GdkPixbuf isn't installed"
    if not shutil.which("exiv2"):
        return "exiv2 isn't installed, which keeps a picture's date"
    return ""


def tiff_pages(path):
    """A TIFF's pages: its IFDs but the reduced-resolution ones (a preview of a page). 1 when it can't tell"""
    try:
        with open(path, "rb") as f:
            head = f.read(8)
            order = {b"II": "<", b"MM": ">"}.get(head[:2])
            if not order or len(head) < 8:
                return 1
            at, pages, seen = struct.unpack(order + "I", head[4:8])[0], 0, set()
            while at and at not in seen and len(seen) < IFDS:
                seen.add(at)
                f.seek(at)
                (n,) = struct.unpack(order + "H", f.read(2))
                entries = f.read(12 * n)
                reduced = False
                for k in range(n):
                    tag, kind, _count, value = struct.unpack(order + "HHII", entries[12 * k:12 * k + 12])
                    if tag == 0x00FE:
                        reduced = bool((value if kind == 4 else value >> 16 if order == ">" else value & 0xFFFF) & 1)
                pages += not reduced
                (at,) = struct.unpack(order + "I", f.read(4))
            return max(pages, 1)
    except (OSError, struct.error):
        return 1


def single(src):
    """"" when src is one still picture; else why only its first page or frame would be converted, and its
    original then trashed with the rest of it"""
    suffix = Path(src).suffix.lower()
    if suffix in (".tif", ".tiff"):
        pages = tiff_pages(src)
        return f"it has {pages} pages, and only the first would be converted" if pages > 1 else ""
    if suffix in MOVING:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)     # still the way to ask, as of GdkPixbuf 2.44
                moves = not _pixbuf().PixbufAnimation.new_from_file(str(src)).is_static_image()
        except Exception:       # noqa: BLE001  (unreadable: _read says so)
            return ""
        return "it is animated, and only its first frame would be converted" if moves else ""
    return ""


def _read(src, most):
    GdkPixbuf = _pixbuf()
    try:
        _fmt, w, h = GdkPixbuf.Pixbuf.get_file_info(str(src))
        if most and max(w, h) > most:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(src), most, most, True)
        else:
            pb = GdkPixbuf.Pixbuf.new_from_file(str(src))
    except Exception as e:          # noqa: BLE001  (GLib's errors: a broken file, a format no loader reads)
        raise Failed("it can't be read as a picture") from e
    # glycin turns it as it reads it and leaves orientation 1; an older loader may leave EXIF's turn to apply here
    pb = pb.apply_embedded_orientation() or pb
    if most and max(pb.get_width(), pb.get_height()) > most:     # file info gives a HEIF's size already turned
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(src), most, most, True).apply_embedded_orientation() or pb
    return pb


def flatten(pb):
    """A picture with see-through parts on white, with no alpha left: a JPG has none, and glycin's encoder refuses
    one"""
    if not pb.get_has_alpha():
        return pb
    GdkPixbuf = _pixbuf()
    w, h = pb.get_width(), pb.get_height()
    out = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, w, h)
    out.fill(WHITE << 8 | 0xFF)
    pb.composite(out, 0, 0, w, h, 0, 0, 1, 1, GdkPixbuf.InterpType.NEAREST, 255)
    return out


def _write(pb, part, to):
    keys, values = [], []
    icc = pb.get_option("icc-profile")          # a colour profile the loader kept (Display P3) goes along
    if icc:
        keys, values = ["icc-profile"], [icc]
    if to == "jpg":
        pb = flatten(pb)
        keys, values = keys + ["quality"], values + [QUALITY]
    pb.savev(str(part), WRITES[to], keys, values)


def _metadata(src, part):
    """src's EXIF, IPTC and XMP into part, upright; Failed when it had some and it couldn't go along"""
    got = subprocess.run(["exiv2", "-q", "-ea-", "--", str(src)], capture_output=True, timeout=30,
                         stdin=subprocess.DEVNULL)
    if got.returncode != 0 or len(got.stdout) < 16:     # none (an empty .exv is a 9-byte header)
        return
    put = subprocess.run(["exiv2", "-q", "-ia-", "--", str(part)], input=got.stdout, capture_output=True, timeout=30)
    turn = subprocess.run(["exiv2", "-q", "-M", "set Exif.Image.Orientation 1", "--", str(part)],
                          capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
    if put.returncode != 0 or turn.returncode != 0:
        raise Failed("its date and camera details couldn't be kept")
    # Its old thumbnail is drawn the old way up; none there is no error worth naming
    subprocess.run(["exiv2", "-q", "-dt", "--", str(part)], capture_output=True, timeout=30, stdin=subprocess.DEVNULL)


def opens(path, size=None):
    """"" when path opens as a whole picture (of size [w, h]), else why not"""
    try:
        pb = _pixbuf().Pixbuf.new_from_file(str(path))
    except Exception:               # noqa: BLE001
        return "it doesn't open"
    if size and [pb.get_width(), pb.get_height()] != list(size):
        return "it opens at another size"
    return ""


def convert(src, to, most=None):
    """src as a `to` beside it: {path, size: [w, h], fp: (dev, ino, size, mtime_ns)}; Failed with why not, leaving
    nothing behind. Never over a name that is taken"""
    src = Path(src)
    dst = target(src, to)
    why = can(src, to) or ready()
    if why:
        raise Failed(why)
    if os.path.lexists(dst):
        raise Failed(f"{dst.name} is there already: nothing is written over")
    st = src.stat()
    why = single(src)
    if why:
        raise Failed(why)
    pb = _read(src, most)
    fd, part = tempfile.mkstemp(dir=dst.parent, prefix=f".{dst.name}.", suffix=".part")
    os.close(fd)
    try:
        _write(pb, part, to)
        _metadata(src, part)
        size = [pb.get_width(), pb.get_height()]
        if opens(part, size):
            raise Failed(f"the {to.upper()} written didn't open")
        os.chmod(part, st.st_mode & 0o777)     # as private as its original: it may take its place
        os.utime(part, ns=(st.st_atime_ns, st.st_mtime_ns))
        with open(part, "rb") as f:
            os.fsync(f.fileno())        # whole on the disk before its original may go to the trash
        try:
            fsops.rename_noreplace(part, dst)
        except FileExistsError:
            raise Failed(f"{dst.name} is there now: nothing is written over") from None
    except Failed:
        raise
    except subprocess.TimeoutExpired:
        raise Failed("exiv2 took too long") from None
    except Exception as e:              # noqa: BLE001  (GLib's errors, a full disk: the file is named, the rest go on)
        raise Failed(getattr(e, "strerror", None) or getattr(e, "message", None) or str(e)) from None
    finally:
        Path(part).unlink(missing_ok=True)
    new = dst.lstat()
    return {"path": str(dst), "size": size, "fp": [new.st_dev, new.st_ino, new.st_size, new.st_mtime_ns]}


def remove(path, fp):
    """The undo of a conversion: the new file removed while it is the one made (fp). False when it has changed"""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return True
    if [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns] != list(fp):
        return False
    os.unlink(path)
    return True
