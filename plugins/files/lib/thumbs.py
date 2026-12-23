#!/usr/bin/env python3
"""Thumbnails for the grid (FileGrid.qml), in the freedesktop thumbnail cache that Nautilus, GTK's file chooser and the
others share: ~/.cache/thumbnails/{large,x-large}/<md5 of the file's URI>.png, each with the file's URI and mtime in
its PNG text (Thumb::URI, Thumb::MTime), so a file changed since is drawn again and one drawn by another app is used
as it is. A file that can't be drawn gets an empty mark under fail/nightdrive-files/ and isn't tried again until it
changes.

    thumbs.py SIZE PATH...      # SIZE: large (256 px) or x-large (512 px)
    thumbs.py SIZE --paths-from -   # the paths on stdin, NUL between them, as Format.wire writes them: a byte that
                                    # isn't UTF-8 as "%XX" (#4895). A large folder's would pass argv's limit (#5785)

prints one JSON line per file it has a thumbnail for, {"path", "thumb"}, as each is ready: those in the cache first,
then the ones drawn, a few at a time. Files of other kinds print nothing. Pictures are drawn with GdkPixbuf, a PDF's
first page with pdftoppm, a video's frame with ffmpeg, a 3MF's or STL's picture with model3d.py and a G-code's with
gcode.py (the same kinds the preview draws, peek.py).
"""
import hashlib, json, os, stat, struct, subprocess, shutil, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, unquote_to_bytes

import gcode, leftovers, model3d
from peek import IMAGES, VIDEOS

SIZES = {"large": 256, "x-large": 512}
WORKERS = 4                  # drawn side by side: a folder of photos comes in a few seconds, not one by one
TIMEOUT = 20                 # s for a PDF page or a video frame
FAIL_DIR = "nightdrive-files"
MAX_IMAGE_BYTES = 200_000_000  # a picture larger than this isn't decoded for a thumbnail


def cache_root():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "thumbnails"


def uri(path):
    """The file's URI as GLib writes it (the cache's key must match the other apps'), else close to it"""
    try:
        import gi
        from gi.repository import GLib
        return GLib.filename_to_uri(str(path), None)
    except Exception:
        return "file://" + quote(os.fsencode(str(path)), safe="/!$&'()*+,=:@")   # bytes: a Latin-1 name too


def kind(path):
    s = Path(path).suffix.lower()
    return ("image" if s in IMAGES else "pdf" if s == ".pdf" else "video" if s in VIDEOS
            else "model" if s in model3d.MODELS else "gcode" if s in gcode.GCODES else None)


def names(path, size):
    u = uri(path)
    key = hashlib.md5(u.encode()).hexdigest() + ".png"
    root = cache_root()
    return u, root / size / key, root / "fail" / FAIL_DIR / key


def _pixbuf():
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    return GdkPixbuf


def _text(png):
    """A PNG's text fields (its tEXt chunks) without decoding the picture, ~30 times faster; raises when the file isn't
    a whole one"""
    found = {}
    with open(png, "rb") as f:
        if f.read(len(gcode.PNG)) != gcode.PNG:
            raise ValueError("not a PNG")
        while True:
            size, chunk = struct.unpack(">I4s", f.read(8))      # struct.error past the end: cut short
            if chunk == b"IEND":
                return found
            if chunk == b"tEXt":
                key, _, value = f.read(size).partition(b"\0")
                found[key.decode("latin-1")] = value.decode("latin-1")
                size = 0
            f.seek(size + 4, os.SEEK_CUR)                       # and the chunk's checksum


def valid(png, st):
    """A thumbnail in the cache is good while its Thumb::MTime is the file's, and its Thumb::Size where it has one: the
    time is in whole seconds, and a picture drawn half written is often done within the same one (#5785)"""
    try:
        text = _text(png)
        return (text.get("Thumb::MTime") == str(int(st.st_mtime))
                and text.get("Thumb::Size") in (None, str(st.st_size)))
    except (OSError, ValueError, struct.error):
        return False


def _scaled(src, px):
    """The picture at src at most px on its longer side (never larger than it is), turned as its EXIF says"""
    GdkPixbuf = _pixbuf()
    _, w, h = GdkPixbuf.Pixbuf.get_file_info(str(src))     # at_scale would enlarge a small one
    if w > 0 and h > 0:
        px = min(px, max(w, h))
    pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(src), px, px, True)
    return pb.apply_embedded_orientation() or pb


def _save(pb, out, u, st):
    """Written beside its place first and moved in, so another app never reads half a file"""
    out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    _, png = pb.save_to_bufferv("png", ["tEXt::Thumb::URI", "tEXt::Thumb::MTime", "tEXt::Thumb::Size", "tEXt::Software"],
                                [u, str(int(st.st_mtime)), str(st.st_size), "Nightdrive Files"])
    leftovers.write(out, png)


def _render(path, k, px, tmpdir):
    """A PDF's first page, a video's frame, a model's or a G-code's picture in tmpdir; None when the tool is missing or fails"""
    if k == "model":
        return model3d.picture(path, tmpdir, run=leftovers.run)
    if k == "gcode":
        return gcode.picture(path, tmpdir, run=leftovers.run)
    out = Path(tmpdir) / "frame.png"
    if k == "pdf":
        cmd = ["pdftoppm", "-png", "-f", "1", "-l", "1", "-singlefile", "-scale-to", str(px), str(path), str(out)[:-4]]
    else:
        # A second in (the first frame is often black); a clip shorter than that, its first frame
        cmd = ["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", str(path), "-frames:v", "1",
               "-vf", f"scale='min({px},iw)':-2", str(out)]
    if not shutil.which(cmd[0]):
        return None
    for attempt in (cmd, cmd[:4] + cmd[6:]) if k == "video" else (cmd,):
        try:
            leftovers.run(attempt, timeout=TIMEOUT, check=True)
            if out.exists() and out.stat().st_size:
                return out
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def draw(path, size):
    """The thumbnail of path in the cache, made if need be; None for a file that isn't drawn"""
    k = kind(path)
    if not k:
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    u, out, fail = names(path, size)
    if out.exists() and valid(out, st):
        return out
    if fail.exists() and valid(fail, st):
        return None
    px = SIZES[size]
    try:
        if k == "image":
            if st.st_size > MAX_IMAGE_BYTES:
                raise ValueError("too large")
            pb = _scaled(path, px)
        else:
            with leftovers.folder() as tmp:
                frame = _render(path, k, px, tmp)
                if not frame:
                    raise ValueError("not drawn")
                pb = _scaled(frame, px)
        _save(pb, out, u, st)
        return out
    except Exception:
        _mark_failed(fail, u, st)
        return None


def _mark_failed(fail, u, st):
    """An empty 1×1 PNG with the file's URI and mtime: the spec's way to say it was tried"""
    try:
        GdkPixbuf = _pixbuf()
        pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 1, 1)
        pb.fill(0)
        _save(pb, fail, u, st)
    except Exception:
        pass


def emit(path, thumb):
    print(json.dumps({"path": str(path), "thumb": str(thumb)}), flush=True)


def main(argv):
    if argv[2:] == ["--paths-from", "-"]:
        argv = argv[:2] + [os.fsdecode(unquote_to_bytes(p)) for p in sys.stdin.buffer.read().split(b"\0") if p]
    if len(argv) < 2 or argv[1] not in SIZES:
        print("usage: thumbs.py large|x-large PATH...|--paths-from -", file=sys.stderr)
        return 2
    size, paths = argv[1], [p for p in argv[2:] if kind(p)]
    # Those already in the cache at once, in the order given (the grid's, so the top ones come first)
    todo = []
    for p in paths:
        try:
            st = os.stat(p)
        except OSError:
            continue
        _, out, _ = names(p, size)
        if out.exists() and valid(out, st):
            emit(p, out)
        else:
            todo.append(p)
    with ThreadPoolExecutor(WORKERS) as pool:
        for p, thumb in zip(todo, pool.map(lambda p: draw(p, size), todo)):
            if thumb:
                emit(p, thumb)
    return 0


if __name__ == "__main__":
    leftovers.stop_on_signals()      # the grid moved on to another folder
    try:
        with leftovers.tmpdir():
            code = main(sys.argv)
        sys.exit(code)
    except BrokenPipeError:
        sys.exit(0)
