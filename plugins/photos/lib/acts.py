"""What changes the library: photos to Photos' Trash and back, into another folder, or for good; a new folder; a folder
hidden from the timeline; a photo among the wallpapers. The files change, and the index follows at once (index.renamed), so
the next answer has it without reading anything again.

Each photo is on its own: one that can't be moved is told of, the rest go. An answer is
  {"done": [[where it was, where it is], …], "failed": [{"file", "why"}, …]}
and the first list is also what takes the change back (`photos move --back`)."""
import contextlib
import filecmp
import os
import sqlite3
import sys
from urllib.parse import unquote_to_bytes

import index
import library
import moves
import thumbs
import trash
import view

SHOWN = {".jpg", ".jpeg", ".png", ".webp"}      # what the desktop's `wallpaper` lists


@contextlib.contextmanager
def changing():
    """One change at a time, and none while a scan goes on: it would find the photo gone here and not yet there. A long
    scan isn't waited for: the next one sets right what this one got wrong"""
    with index.lock("change"), index.lock("scan", 5):
        yield


@contextlib.contextmanager
def noting():
    """The index after the files: they are the truth, and the next scan reads them if this fails"""
    try:
        yield
    except sqlite3.Error as e:
        print(f"photos: the index: {e}", file=sys.stderr)


def why(e):
    if isinstance(e, FileNotFoundError):
        return "it isn't there any more"
    return getattr(e, "strerror", None) or str(e)


def each(files, act):
    """act(file) for each, which gives its new place or None for nothing to do; {done, failed}"""
    done, failed = [], []
    for f in files:
        try:
            now = act(f)
            if now is not None:
                done.append([f, now])
        except (OSError, library.LibraryError) as e:
            failed.append({"file": f, "why": why(e)})
    return {"done": done, "failed": failed}


def plain(path):
    """A path in the library that leads nowhere else, "" its top; not into a hidden folder, which Photos wouldn't show"""
    path = os.path.normpath(path) if path else ""
    if path == ".":
        return ""
    if os.path.isabs(path) or "\0" in path or any(p.startswith(".") for p in path.split("/")):
        raise library.LibraryError(f"{path} isn't a place in the library.")
    return path


def photo(source, file):
    """file, checked to be a photo of the library and not in the Trash"""
    if library.in_trash(file):
        raise library.LibraryError("it is in the Trash: restore it first")
    file = plain(file)
    if os.path.splitext(file)[1].lower() not in library.PHOTOS or os.path.isdir(os.path.join(source.root, file)):
        raise library.LibraryError("it isn't a photo")
    return file


def original(db, source, file):
    """photo(), with its original here to be moved or copied"""
    file = photo(source, file)
    if index.elsewhere(db, file) and not os.path.lexists(os.path.join(source.root, file)):
        raise library.LibraryError("its original is only in the cloud: open it first, which fetches it")
    return file


def taken(db, source):
    """moves.into's: a photo that is only in the cloud has its name too"""
    return lambda path: index.elsewhere(db, os.path.relpath(path, source.root))


def in_trash(file):
    """The name in the Trash of a file given as the listing has it. A name alone isn't enough: it could be a photo of the
    library, and the Trash's of the same name would go for good in its place"""
    name = file[len(library.TRASH) + 1:] if library.under(file, library.TRASH) else ""
    if not name or "/" in name or name.startswith("."):
        raise library.LibraryError("it isn't in the Trash")
    return name


def put(db, source, files):
    with changing():
        got = each(files, lambda f: f"{library.TRASH}/{trash.put(source.root, original(db, source, f))}")
        with noting():
            index.renamed(db, got["done"])
    return got


def restore(db, source, files):
    with changing():
        got = each(files, lambda f: trash.restore(source.root, in_trash(f), taken(db, source)))
        with noting():
            index.renamed(db, [(f"{library.TRASH}/{in_trash(f)}", now) for f, now in got["done"]])
    return got


def _forget(db, source, names):
    with noting():
        thumbs.remove(source, index.forget(db, [f"{library.TRASH}/{n}" for n in names]))


def delete(db, source, files):
    """For good, and only from the Trash"""
    def one(f):
        trash.delete(source.root, in_trash(f))
        return ""
    with changing():
        got = each(files, one)
        _forget(db, source, [in_trash(f) for f, _ in got["done"]])
    return got


def purge(db, source):
    with changing():
        gone, failed = trash.purge(source.root)
        if gone:
            _forget(db, source, gone)
    return {"done": [[f"{library.TRASH}/{n}", ""] for n in gone], "failed": [{"file": n, "why": w} for n, w in failed]}


def make(source, folder):
    """A folder, which is a directory; its path in the library"""
    folder = "/".join(p.strip() for p in folder.strip("/").split("/"))
    if not folder or not plain(folder):
        raise library.LibraryError("A folder needs a name.")
    folder = plain(folder)
    if os.path.lexists(os.path.join(source.root, folder)):
        raise library.LibraryError(f"There is already a {folder}.")
    os.makedirs(os.path.join(source.root, folder))
    return folder


def new_folder(db, source, folder):
    with changing():
        made = make(source, folder)
        index.folder_made(db, made)
    return made


def move(db, source, files, folder, new=False):
    """Photos into a folder ("" the library's top), made first with new. One that is there already stays as it is"""
    folder = plain(folder)
    with changing():
        there = os.path.join(source.root, folder)
        if new and not os.path.isdir(there):
            folder = make(source, folder)
            there = os.path.join(source.root, folder)
            index.folder_made(db, folder)
        if not os.path.isdir(there):
            raise library.LibraryError(f"There is no folder {folder} in {source.root}.")

        def one(f):
            f = original(db, source, f)
            if os.path.dirname(f) == folder:
                return None
            return os.path.relpath(moves.into(os.path.join(source.root, f), there, taken=taken(db, source)), source.root)
        got = each(files, one)
        with noting():
            index.renamed(db, got["done"])
    return {**got, "folder": folder}


def back(db, source, pairs):
    """A move taken back: [(where it is, where it was)], each to its own place and name"""
    was = dict(pairs)

    def one(f):
        to = photo(source, was[f])
        there = os.path.join(source.root, os.path.dirname(to))
        os.makedirs(there, exist_ok=True)
        return os.path.relpath(moves.into(os.path.join(source.root, original(db, source, f)), there, os.path.basename(to),
                                          taken(db, source)), source.root)
    with changing():
        got = each(was, one)
        with noting():
            index.renamed(db, got["done"])
    return got


def _picture(db, source, file):
    """(a file `wallpaper` can show, the name it is to have): the photo itself, or a copy of a HEIC, AVIF, GIF …"""
    path = os.path.join(source.root, file)
    stem, end = os.path.splitext(os.path.basename(file))
    for turn in range(2):
        with open(path, "rb") as f:
            head = f.read(12)
        kind = ".jpg" if head.startswith(b"\xff\xd8\xff") else ".png" if head.startswith(b"\x89PNG") else \
            ".webp" if head[:4] == b"RIFF" and head[8:] == b"WEBP" else ""
        if kind:
            return path, stem + (end if end.lower() in SHOWN and not turn else kind)
        path = view.picture(db, source, file, copy=True) if not turn else None
        if not path:
            break
    raise library.LibraryError("it can't be read as a picture")


def wallpaper(db, source, files):
    """A copy of each in Wallpapers, where the desktop's backgrounds are picked from: the photo stays in its folder and on
    the timeline. One that is there already isn't copied again"""
    folder = library.OWN[1]

    def one(f):
        f = original(db, source, f)
        if library.under(f, folder):
            return None
        path, name = _picture(db, source, f)
        os.makedirs(os.path.join(source.root, folder), exist_ok=True)
        for candidate in moves.names(name):
            dst = os.path.join(source.root, folder, candidate)
            if os.path.isfile(dst) and filecmp.cmp(path, dst, shallow=False):
                return None
            with contextlib.suppress(FileExistsError):
                # Dated now, not as the photo: the newest are first among the backgrounds
                moves.copy(path, dst, times=False)
                return f"{folder}/{candidate}"
    with index.lock("change"):
        return each(files, one)


def hide(db, folder, on):
    """A folder off the timeline, or back on it"""
    ndsettings = library.settings()
    if any(library.under(folder, o) for o in library.OWN):
        raise library.LibraryError(f"{folder} is off the timeline as it is.")

    def change(now):
        got = now.get("hidden")
        was = [f for f in got if isinstance(f, str)] if isinstance(got, list) else []
        rest = [f for f in was if f.strip("/") != folder]
        return {"hidden": [*rest, folder] if on else rest}
    try:
        ndsettings.update("photos", change)
    except ndsettings.SettingsError as e:
        raise library.LibraryError(str(e)) from None
    over = next((h for h in library.hidden() if library.under(folder, h)), None)
    if not on and over:
        raise library.LibraryError(f"{folder} is still hidden, as {over} is.")
    with noting():
        index.bump(db)


def given(stream):
    """The window's paths: NUL between them, a "%" as "%25" and a byte that isn't UTF-8 as "%XX" (kit/FilePath.js's wire), as
    Qt drops such a byte from a command's arguments, and thousands of paths don't fit in them"""
    return [os.fsdecode(unquote_to_bytes(p)) for p in stream.read().split(b"\0") if p]
