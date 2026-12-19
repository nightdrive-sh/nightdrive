"""What the preview pane shows of the picked file: its type in words, size, times, a folder's count, a link's target,
the start of a text, a picture's size, a sound's or video's length, and a PDF's first page, a video's frame or a sound's
cover drawn as a picture. Reads at most TEXT_BYTES of a file, so a large one costs no more than a
small one (long: more, for the big preview). The picture itself the window draws (Qt's Image); this only gives its size,
or, for a kind Qt has no reader for (HEIC, AVIF), the picture drawn into the cache for it to show (decoded).
"""
import contextlib, datetime, fcntl, hashlib, mimetypes, os, shutil, stat, subprocess, tempfile, time
from pathlib import Path

import gcode, model3d

TEXT_BYTES = 8192            # the start of a text that the pane shows
TEXT_LINES = 120
LONG_BYTES = 262144          # and the big preview (Space), which scrolls
LONG_LINES = 5000
# Text that mimetypes doesn't call text/: shown as such
TEXTY = ("application/json", "application/xml", "application/javascript", "application/x-sh", "application/toml",
         "application/x-yaml", "application/yaml", "application/sql", "application/x-desktop")
RENDER_WIDTH = 1200          # px of a PDF's first page or a video's frame, drawn once into the cache
VIDEOS = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".mpeg", ".ogv", ".m4v")
AUDIO = (".mp3", ".m4a", ".ogg", ".oga", ".flac", ".wav", ".opus", ".aac", ".wma")
IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".avif", ".heic", ".heif", ".tif", ".tiff", ".ico")
# Pictures Qt's Image can't read: Fedora's Qt has no reader for HEIF (an iPhone's HEIC) or AVIF, and WebP and TIFF only
# with qt6-qtimageformats (its plugin's name here; a machine without it gets them drawn too). Drawn once into the cache
# by GdkPixbuf, whose glycin loaders read each picture in a sandbox of their own, else by ffmpeg, and the window shows
# that. Not kimageformats, which reads them in Qt itself: it brings some twenty readers (PSD, XCF, raw…) into every
# Qt app, Mail's pictures from strangers too (#5153)
DECODED = {".heic": None, ".heif": None, ".avif": None, ".webp": "libqwebp.so", ".tif": "libqtiff.so",
           ".tiff": "libqtiff.so"}
QT_IMAGE_PLUGINS = ("/usr/lib64/qt6/plugins/imageformats", "/usr/lib/qt6/plugins/imageformats")
DECODE_MAX = 8192            # px on the longer side: QuickLookPicture's maxDecode, a 100-megapixel scan no larger
DECODE_KEEP = 24             # decoded pictures kept in the cache (a few MB each), the newest
PAGES_KEEP = 60              # a PDF's pages after the first kept in the cache (100–300 kB each), the newest


def content_type(path):
    """Gio's content type when it is there (what the default app goes by), else mimetypes' guess"""
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio
        t = Gio.File.new_for_path(str(path)).query_info("standard::content-type", 0, None).get_content_type() or ""
        desc = Gio.content_type_get_description(t) if t else ""
        return t, desc[:1].upper() + desc[1:]
    except Exception:
        t = mimetypes.guess_type(str(path))[0] or ("inode/directory" if Path(path).is_dir() else "")
        return t, ""


def iso(ts):
    return datetime.datetime.fromtimestamp(ts).isoformat(timespec="minutes")


def _text(path, long=False):
    try:
        with open(path, "rb") as f:
            raw = f.read(LONG_BYTES if long else TEXT_BYTES)
    except OSError:
        return None
    if b"\0" in raw:
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        if e.start < len(raw) - 4:           # not a character cut in two at the end: not UTF-8 text
            return None
        text = raw[:e.start].decode("utf-8")
    return "\n".join(text.splitlines()[:LONG_LINES if long else TEXT_LINES])


def _image_size(path):
    """The picture's size as it is shown: the window turns it as its EXIF says (Image's autoTransform), so a phone's
    photo stored on its side (orientation 5–8) has its sides swapped here too, or the big preview fits it wrong (#4259)"""
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        _, w, h = GdkPixbuf.Pixbuf.get_file_info(str(path))
        if w <= 0:
            return None
        return [h, w] if jpeg_orientation(path) in (5, 6, 7, 8) else [w, h]
    except Exception:
        return None


def jpeg_orientation(path):
    """A JPEG's EXIF orientation (1–8), or None: read from its APP1 segment only, which comes first. GdkPixbuf has it
    only once the header is decoded, past an iPhone photo's first megabytes"""
    import struct
    try:
        with open(path, "rb") as f:
            if f.read(2) != b"\xff\xd8":
                return None
            while True:
                marker = f.read(2)
                if len(marker) < 2 or marker[0] != 0xFF or marker[1] in (0xD9, 0xDA):   # end, or the picture starts
                    return None
                size = struct.unpack(">H", f.read(2))[0]
                if marker[1] != 0xE1:
                    f.seek(size - 2, 1)
                    continue
                seg = f.read(size - 2)
                if seg[:6] != b"Exif\0\0":
                    continue
                t = seg[6:]
                end = "<" if t[:2] == b"II" else ">"
                ifd = struct.unpack(end + "I", t[4:8])[0]
                for i in range(struct.unpack(end + "H", t[ifd:ifd + 2])[0]):
                    e = ifd + 2 + i * 12
                    if struct.unpack(end + "H", t[e:e + 2])[0] == 0x0112:
                        v = struct.unpack(end + "H", t[e + 8:e + 10])[0]
                        return v if 1 <= v <= 8 else None
                return None
    except (OSError, struct.error):
        return None


def cache_dir():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/files/peek"


def rendered(p, st, kind, page=1):
    """A PDF's first page (pdftoppm, or page `page` of it: Quick Look's ← →, #5358), a video's frame a second in or a sound's cover (ffmpeg) as a PNG in the cache,
    named by the path, size and time, so a changed file is drawn again; None without the tool or when it fails. A sound
    without a cover leaves an empty file there, so its next peek doesn't run ffmpeg again for nothing.
    The pane and the big preview peek the picked file at once (#3614): drawing is one at a time under a lock on the
    cache, so the second waits and takes the first one's picture, each into a part of its own, as a peek stopped for
    the next file leaves its tool drawing on."""
    tool = "pdftoppm" if kind == "pdf" else "ffmpeg"
    if not shutil.which(tool):
        return None
    key = hashlib.sha1(f"{p}\0{st.st_size}\0{st.st_mtime_ns}".encode()).hexdigest()
    # The pages after the first, turned to in Quick Look, have a folder of their own that keeps only the newest
    # PAGES_KEEP: flipping through a 500-page PDF shouldn't leave 500 pictures behind
    out = cache_dir() / f"{key}.png" if page == 1 else cache_dir() / "pages" / f"{key}-{page}.png"
    if out.exists():
        return str(out) if out.stat().st_size else None
    out.parent.mkdir(parents=True, exist_ok=True)
    with _drawing(out.parent):
        if out.exists():                      # drawn while this one waited
            return str(out) if out.stat().st_size else None
        _sweep(out.parent)
        if page != 1:
            _keep_newest(out.parent, PAGES_KEEP)
        fd, tmp = tempfile.mkstemp(dir=out.parent, prefix=f"{key}.", suffix=PART)
        os.close(fd)
        if kind == "pdf":
            # -singlefile adds .png to the name it is given
            cmd = ["pdftoppm", "-png", "-f", str(page), "-l", str(page), "-singlefile", "-scale-to-x", str(RENDER_WIDTH),
                   "-scale-to-y", "-1", str(p), tmp[:-4]]
        elif kind == "cover":
            cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(p), "-an", "-frames:v", "1",
                   "-vf", f"scale='min({RENDER_WIDTH},iw)':-2", tmp]
        else:
            cmd = ["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", str(p), "-frames:v", "1",
                   "-vf", f"scale='min({RENDER_WIDTH},iw)':-2", tmp]
        try:
            subprocess.run(cmd, capture_output=True, timeout=15, check=True)
            if not os.path.getsize(tmp):
                raise OSError("nothing drawn")
            os.replace(tmp, out)
        except (OSError, subprocess.SubprocessError):
            Path(tmp).unlink(missing_ok=True)
            if kind == "cover":
                out.touch()
            return None
    return str(out)


def pdf_pages(p):
    """A PDF's number of pages (pdfinfo, which reads only its cross-reference table: quick on a big one), None when
    it can't tell"""
    if not shutil.which("pdfinfo"):
        return None
    try:
        r = subprocess.run(["pdfinfo", "--", str(p)], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    for line in r.stdout.splitlines():
        if line.startswith("Pages:"):
            try:
                return int(line.split(":", 1)[1]) or None
            except ValueError:
                return None
    return None


def pdf_page(path, page):
    """Page `page` of a PDF drawn for Quick Look (← →, #5358): {"path", "page", "picture"}, picture None when it
    can't be drawn (no such page, no pdftoppm, the file gone since it was peeked). Drawn only when turned to, then
    kept in the cache. Always an answer on stdout, never an error: the window reads only that, and a draw it stopped
    for the next turn exits non-zero too, so its exit can't tell the two apart."""
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return {"path": str(p), "page": page, "picture": None}
    return {"path": str(p), "page": page, "picture": rendered(p, st, "pdf", max(1, page))}


def model_picture(p, st, make=model3d.picture):
    """A 3MF's or STL's picture in the cache (model3d.py: the 3MF's own thumbnail, else the model drawn), or a G-code's
    (make=gcode.picture: its thumbnail, else its toolpath, #5218), named like rendered()'s; None when it has none. A
    file that can't be drawn leaves an empty file, so it isn't tried again until it changes (#5213)"""
    key = hashlib.sha1(f"{p}\0{st.st_size}\0{st.st_mtime_ns}".encode()).hexdigest()
    folder = cache_dir() / "models"
    folder.mkdir(parents=True, exist_ok=True)

    def ready():
        for ext in ("png", "jpg"):
            f = folder / f"{key}.{ext}"
            if f.exists():
                return str(f) if f.stat().st_size else ""
        return None

    if (got := ready()) is not None:
        return got or None
    with _drawing(folder):
        if (got := ready()) is not None:
            return got or None
        _keep_newest(folder)
        _sweep_dirs(folder)
        with tempfile.TemporaryDirectory(dir=folder, prefix=".draw-") as tmp:
            made = make(p, tmp)
            if not made:
                (folder / f"{key}.png").touch()
                return None
            out = folder / f"{key}{made.suffix}"
            os.replace(made, out)
            return str(out)


def _sweep_dirs(folder):
    """A drawing's own folder left by a peek stopped mid-draw (the next file picked)"""
    now = time.time()
    for d in folder.glob(".draw-*"):
        try:
            if now - d.stat().st_mtime > PART_AGE:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def needs_decoding(p):
    s = Path(p).suffix.lower()
    if s not in DECODED:
        return False
    plugin = DECODED[s]
    return not (plugin and any(os.path.exists(os.path.join(d, plugin)) for d in QT_IMAGE_PLUGINS))


def decoded(p, st, pixels):
    """The picture Qt can't read as a JPEG (a PNG when it has see-through parts) in the cache, turned as it is shown
    (HEIF's irot, EXIF's orientation: one of them, never both), at most DECODE_MAX on its longer side; None when it can't
    be read. A 12-megapixel HEIC takes about a second, once; the pane and the big preview ask at once, and the second
    waits under the lock and takes the first one's."""
    key = hashlib.sha1(f"{p}\0{st.st_size}\0{st.st_mtime_ns}".encode()).hexdigest()
    folder = cache_dir() / "pictures"
    folder.mkdir(parents=True, exist_ok=True)

    def ready():
        for f in (folder / f"{key}.jpg", folder / f"{key}.png"):
            if f.exists():
                os.utime(f)              # used: the sweep keeps the newest
                return str(f)
        return None

    if (got := ready()):
        return got
    with _drawing(folder):
        if (got := ready()):
            return got
        _sweep(folder)
        _keep_newest(folder)
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=f"{key}.", suffix=PART)
        os.close(fd)
        try:
            ext = _decode_pixbuf(p, tmp, pixels) or _decode_ffmpeg(p, tmp)
            if not ext:
                return None
            out = folder / f"{key}.{ext}"
            os.replace(tmp, out)
            return str(out)
        finally:
            Path(tmp).unlink(missing_ok=True)


def _decode_pixbuf(p, tmp, pixels):
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        if pixels and max(pixels) > DECODE_MAX:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(p), DECODE_MAX, DECODE_MAX, True)
        else:
            pb = GdkPixbuf.Pixbuf.new_from_file(str(p))
        # glycin turns it as it reads it and leaves no orientation behind; an older loader may leave EXIF's here
        pb = pb.apply_embedded_orientation() or pb
        if pb.get_has_alpha():
            pb.savev(tmp, "png", ["compression"], ["1"])
            return "png"
        pb.savev(tmp, "jpeg", ["quality"], ["92"])
        return "jpg"
    except Exception:
        return None


def _decode_ffmpeg(p, tmp):
    """ffmpeg turns a HEIC by its irot (tiles and all, an iPhone's 512 px grid) as it reads it"""
    if not shutil.which("ffmpeg"):
        return None
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-frames:v", "1", "-q:v", "2",
                        "-vf", f"scale='min({DECODE_MAX},iw)':'min({DECODE_MAX},ih)':force_original_aspect_ratio=decrease",
                        "-f", "image2", "-c:v", "mjpeg", tmp], capture_output=True, timeout=30, check=True)
        return "jpg" if os.path.getsize(tmp) else None
    except (OSError, subprocess.SubprocessError):
        return None


def _turned_as(pixels, drawn):
    """The size with its sides swapped when the drawn picture lies the other way: a TIFF's EXIF turn is applied in
    drawing, but GdkPixbuf's file info gives the size as stored (a HEIF's irot it gives already turned)"""
    if not pixels or not drawn:
        return pixels
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        _, w, h = GdkPixbuf.Pixbuf.get_file_info(drawn)
    except Exception:
        return pixels
    if w > 0 and h > 0 and w != h and (w > h) != (pixels[0] > pixels[1]):
        return [pixels[1], pixels[0]]
    return pixels


def _keep_newest(folder, keep=None):
    # DECODE_KEEP is read at the call, not bound as the default, so a test patching it is heard (#5498)
    keep = DECODE_KEEP if keep is None else keep
    old = sorted((f for f in folder.iterdir() if f.suffix in (".jpg", ".png") and not f.name.endswith(PART)),
                 key=lambda f: f.stat().st_mtime, reverse=True)[keep - 1:]
    for f in old:
        f.unlink(missing_ok=True)


PART = ".part.png"
PART_AGE = 60                # s: a part this old was left by a peek stopped mid-draw


@contextlib.contextmanager
def _drawing(folder):
    """The cache's lock, held while drawing; let go when the process ends, even killed"""
    fd = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _sweep(folder):
    now = time.time()
    for part in folder.glob("*" + PART):
        try:
            if now - part.stat().st_mtime > PART_AGE:
                part.unlink()
        except OSError:
            pass


def duration(p):
    """A sound's or video's length in seconds (ffprobe), None without it or when it can't tell"""
    if not shutil.which("ffprobe"):
        return None
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                           capture_output=True, text=True, timeout=10)
        s = float(r.stdout.strip())
        return s if s > 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def peek(path, long=False):
    p = Path(path)
    st = p.lstat()
    out = {"path": str(p), "name": p.name, "link": "", "modified": iso(st.st_mtime), "size": st.st_size}
    if stat.S_ISLNK(st.st_mode):
        out["link"] = os.readlink(p)
        try:
            st = p.stat()
        except OSError:
            out.update(type="", kind="Link to nothing", dir=False)
            return out
    out["dir"] = stat.S_ISDIR(st.st_mode)
    if out["dir"]:
        try:
            names = os.listdir(p)
            out["items"] = len([n for n in names if not n.startswith(".")])
            out["hidden"] = len(names) - out["items"]
        except OSError:
            out["items"] = None
        out.update(type="inode/directory", kind="Folder")
        return out
    out["size"] = st.st_size
    t, desc = content_type(p)
    out["type"], out["kind"] = t, desc or t or "File"
    out["executable"] = bool(st.st_mode & 0o111)
    if p.suffix.lower() in IMAGES or t.startswith("image/"):
        out["image"] = True
        out["pixels"] = _image_size(p)
        if needs_decoding(p):
            out["decoded"] = decoded(p, st, out["pixels"])     # None: the window says it can't show it
            out["pixels"] = _turned_as(out["pixels"], out["decoded"])
    elif model3d.is_model(p) and stat.S_ISREG(st.st_mode):     # a FIFO named a.3mf would never open
        out["picture"] = model_picture(p, st)
    elif gcode.is_gcode(p) and stat.S_ISREG(st.st_mode):
        out["picture"] = model_picture(p, st, gcode.picture)
        out["print"] = gcode.described(gcode.facts(p))
        if not out["picture"] and (text := _text(p, long)) is not None:     # no thumbnail and no numpy: its text
            out["text"] = text
    elif t == "application/pdf" or p.suffix.lower() == ".pdf":
        out["picture"] = rendered(p, st, "pdf")
        out["pages"] = pdf_pages(p)
    elif t.startswith("video/") or p.suffix.lower() in VIDEOS:
        # Played in the previews (VideoPlayer.qml, where Qt Multimedia is installed), its frame shown until it starts
        out["video"] = True
        out["picture"] = rendered(p, st, "video")
        out["duration"] = duration(p)
    elif t.startswith("audio/") or p.suffix.lower() in AUDIO:
        # Played in the preview (AudioPlayer.qml), which needs its length for the clock and the bar
        out["audio"] = True
        out["duration"] = duration(p)
        out["picture"] = rendered(p, st, "cover")
    elif t.startswith("text/") or t in TEXTY or t.endswith(("+xml", "+json")) or not t or t == "application/octet-stream":
        text = _text(p, long)
        if text is not None:
            out["text"] = text
    return out
