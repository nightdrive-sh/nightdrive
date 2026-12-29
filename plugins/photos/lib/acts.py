"""What changes the library: photos to Photos' Trash and back, into another folder, or for good; a new folder; a folder
hidden from the timeline; a photo among the wallpapers. The files change, and the index follows at once (index.renamed), so
the next answer has it without reading anything again. A photo that is only in the cloud moves in its record alone
(cloud/moved.py), and what needs its bytes fetches it first.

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
from cloud import conf, moved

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


def only_there(db, source, file):
    """Whether a photo's original is only in the cloud"""
    return index.elsewhere(db, file) and not os.path.lexists(os.path.join(source.root, file))


def brought(db, source, files):
    """For what needs the bytes: the originals of those that are only in the cloud here. ({file: why} of those that didn't come,
    {file: path} of those that aren't at their places in the library, on a computer that only looks at the cloud).
    Outside changing(): a fetch takes its lock itself, and may take minutes"""
    if not (away := [f for f in files if only_there(db, source, f)]):
        return {}, {}
    from cloud import fetch
    try:
        got = fetch.brought(source, db, away)
        return {f["file"]: f["why"] for f in got["failed"]}, got["paths"]
    except library.LibraryError as e:
        return dict.fromkeys(away, str(e)), {}


def original(source, file, failed):
    """photo(), with its original here; failed: brought()'s first"""
    if file in failed:
        raise library.LibraryError(f"it can't be downloaded from the cloud: {failed[file]}")
    return photo(source, file)


def taken(db, source, away):
    """moves.into's: a photo that is only in the cloud has its name too, one moved there just now as well"""
    def is_(path):
        file = os.path.relpath(path, source.root)
        return index.elsewhere(db, file) or away.has(file)
    return is_


def moving(db, source, away, file, folder, name=None):
    """A photo into a folder, a path on the disk, wherever its original is; its new path in the library"""
    away.mounted(os.path.relpath(folder, source.root))
    if not only_there(db, source, file):
        away.here(file)
        return os.path.relpath(moves.into(os.path.join(source.root, file), folder, name, taken(db, source, away)), source.root)
    away.row(file)
    now = os.path.relpath(moves.free(folder, name or os.path.basename(file), taken(db, source, away)), source.root)
    away.put(file, now)
    return now


def in_trash(file):
    """The name in the Trash of a file given as the listing has it. A name alone isn't enough: it could be a photo of the
    library, and the Trash's of the same name would go for good in its place"""
    name = file[len(library.TRASH) + 1:] if library.under(file, library.TRASH) else ""
    if not name or "/" in name or name.startswith("."):
        raise library.LibraryError("it isn't in the Trash")
    return name


def put(db, source, files):
    def one(f):
        f = photo(source, f)
        if not only_there(db, source, f):
            away.here(f)
            return f"{library.TRASH}/{trash.put(source.root, f, taken(db, source, away))}"
        row = away.row(f)
        name = trash.note(source.root, f, row.size, taken(db, source, away))
        try:
            away.put(f, f"{library.TRASH}/{name}")
        except BaseException:
            trash.forget(source.root, name)
            raise
        return f"{library.TRASH}/{name}"
    with changing(), moved.Moved(source) as away:
        got = each(files, one)
        with noting():
            index.renamed(db, got["done"])
    return got


def restore(db, source, files):
    def one(f):
        name, size = in_trash(f), away.row(f).size if only_there(db, source, f) else None
        if was := trash.read(source.root, name, size):      # before its folder is made there again
            away.mounted(os.path.dirname(os.path.normpath(was[0])))
        if size is None:
            away.here(f)
            return trash.restore(source.root, name, taken(db, source, away))
        now = moving(db, source, away, f, *trash.origin(source.root, name, size))
        trash.forget(source.root, name)
        return now
    with changing(), moved.Moved(source) as away:
        got = each(files, one)
        with noting():
            index.renamed(db, [(f"{library.TRASH}/{in_trash(f)}", now) for f, now in got["done"]])
    return got


def _forget(db, source, names):
    with noting():
        thumbs.remove(source, index.forget(db, [f"{library.TRASH}/{n}" for n in names]))


def delete(db, source, files):
    """For good, and only from the Trash"""
    def one(f):
        name = in_trash(f)
        if only_there(db, source, f):
            away.row(f)
            away.put(f, None)
            trash.forget(source.root, name)
        else:
            away.here(f)
            trash.delete(source.root, name)
        return ""
    with changing(), moved.Moved(source) as away:
        got = each(files, one)
        _forget(db, source, [in_trash(f) for f, _ in got["done"]])
    return got


def purge(db, source):
    with changing(), moved.Moved(source) as away:
        elsewhere = away.trashed()
        gone, failed = trash.purge(source.root, elsewhere)
        if elsewhere:
            due, more = trash.due(source.root, elsewhere)
            got = each([f"{library.TRASH}/{n}" for n in due], lambda f: away.put(f, None) or "")
            for f, _ in got["done"]:
                trash.forget(source.root, in_trash(f))
                gone.append(in_trash(f))
            failed += more + [(in_trash(f["file"]), f["why"]) for f in got["failed"]]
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
    # The desktop shows those on the disk alone
    failed = brought(db, source, files)[0] if library.under(folder, library.OWN[1]) and not conf.reads(source.root) else {}
    with changing(), moved.Moved(source) as away:
        there = os.path.join(source.root, folder)
        if new and not os.path.isdir(there):
            folder = make(source, folder)
            there = os.path.join(source.root, folder)
            index.folder_made(db, folder)
        if not os.path.isdir(there):
            raise library.LibraryError(f"There is no folder {folder} in {source.root}.")

        def one(f):
            f = original(source, f, failed)
            if os.path.dirname(f) == folder:
                return None
            return moving(db, source, away, f, there)
        got = each(files, one)
        with noting():
            index.renamed(db, got["done"])
    return {**got, "folder": folder}


def back(db, source, pairs):
    """A move taken back: [(where it is, where it was)], each to its own place and name"""
    was = dict(pairs)

    def one(f):
        to = photo(source, was[f])
        away.mounted(os.path.dirname(to))
        there = os.path.join(source.root, os.path.dirname(to))
        os.makedirs(there, exist_ok=True)
        return moving(db, source, away, photo(source, f), there, os.path.basename(to))
    with changing(), moved.Moved(source) as away:
        got = each(was, one)
        with noting():
            index.renamed(db, got["done"])
    return got


def _picture(db, source, file, path=None):
    """(a file `wallpaper` can show, the name it is to have): the photo itself, or a copy of a HEIC, AVIF, GIF …"""
    path = path or os.path.join(source.root, file)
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
    folder, (failed, paths) = library.OWN[1], brought(db, source, files)

    def one(f):
        f = original(source, f, failed)
        if library.under(f, folder):
            return None
        path, name = _picture(db, source, f, paths.get(f))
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
