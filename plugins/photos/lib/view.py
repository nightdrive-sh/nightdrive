"""A photo as a file the window can show whole: the original where Qt reads its kind (JPEG, PNG, GIF, BMP), else a copy
of it (HEIC, WebP, AVIF, TIFF) drawn into the cache by the readers the thumbnails use. Not qt6-qtimageformats, which
would read them in every Qt app (#5153).

The window asks here for each photo it can't show itself, so an original that is only in the cloud is fetched in this one
place."""
import contextlib
import os

import index
import library
import thumbs

# By how the file begins, not by its name: iPhones' exports have HEIC pictures called .jpg
OWN = (b"\xff\xd8\xff", b"\x89PNG", b"GIF8", b"BM")
BOX = (8000, 8000)          # the longest side of a copy: more isn't seen, and Qt reads no picture over 256 MB
KEEP = 24                   # copies kept, the latest looked at: some 3–8 MB each


def _tidy(d):
    with contextlib.suppress(OSError):
        old = sorted(d.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)[KEEP:]
        for p in old:
            p.unlink(missing_ok=True)


def picture(db, source, file, copy=False, told=None):
    """The path of what to show for the photo file, None when the library has no such photo. copy: Qt failed at the
    original (damaged, or over its limit), so a copy whatever its kind. told: how far its fetch from the cloud is (fetch.fetch)"""
    ask = lambda: db.execute("SELECT key, size, mtime, width, height, turn FROM photos WHERE file = ?",      # noqa: E731
                             (os.fsencode(file),)).fetchone()
    if not (r := ask()):
        return None
    path = source.local(file)
    if not path and index.elsewhere(db, file):
        from cloud import fetch
        if failed := (got := fetch.brought(source, db, [file], told))["failed"]:
            raise library.LibraryError(f"{file} can't be downloaded from the cloud: {failed[0]['why']}")
        path, r = got["paths"].get(file) or source.local(file), ask()
    key, size, mtime, width, height, turn = r
    if not path:
        raise library.LibraryError(f"{file} isn't on this computer now.")
    if not copy:
        with open(path, "rb") as f:
            if f.read(4).startswith(OWN):
                return path
    d = library.place(source.root) / "view"
    out = d / key
    if out.exists():
        os.utime(out)       # looked at again: among the latest
        return str(out)
    if size > thumbs.MAX_BYTES:
        raise library.LibraryError(f"{file} is too large to show.")
    try:
        pb = thumbs.load(path, width, height, turn, BOX)[0]
    except (thumbs.glib_error(), ValueError):
        raise library.LibraryError(f"{file} can't be read as a picture.") from None
    st = os.stat(path)
    if (st.st_size, library.mtime(st)) != (size, mtime):      # its picture would stay under the old one's key
        raise library.LibraryError(f"{file} has just changed: try again in a moment.")
    thumbs.write(pb, d, key, "92")
    _tidy(d)
    return str(out)
