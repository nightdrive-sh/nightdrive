"""What the index answers: the timeline and a folder by month, the folders, one photo. The window reads the same
(`photos … --json`), so what is on the timeline is settled here alone."""
import os

import index
import library
import thumbs
import trash
from cloud import keep


def _in(folder):
    """SQL for photos in a folder or below it; substr, as a name may have LIKE's own marks in it. coalesce: the substr
    of an empty blob, a photo in no folder, is NULL, which NOT would leave NULL"""
    f = os.fsencode(folder)
    return "(folder = ? OR coalesce(substr(folder, 1, ?) = ?, 0))", [f, len(f) + 1, f + b"/"]


def _where(folder):
    """A folder's photos, those in the folders in it too; the timeline (None): all but the folders of their own and
    the hidden ones"""
    if folder is not None:
        return _in(folder)
    parts, args = ["1"], []
    for f in (library.HIDDEN, *library.OWN, *library.hidden()):
        sql, more = _in(f)
        parts.append(f"NOT {sql}")
        args += more
    return " AND ".join(parts), args


def _about(source):
    """What an answer says once, not in each photo: its original is root/file (when here), its thumbnails
    thumbs.large/key and thumbs.small/key"""
    return {"root": source.root, "thumbs": {s: str(thumbs.folder(source, s)) for s in thumbs.SIZES}}


def _photos(db, source, where, args):
    have, kept = thumbs.made(source), keep.paths(source.root)
    for file, taken, w, h, key, store in db.execute(
            f"SELECT file, taken, width, height, key, store FROM photos WHERE {where} "
            "ORDER BY taken DESC, file DESC", args):
        yield {"file": os.fsdecode(file), "taken": taken, "width": w, "height": h, "key": key, "thumb": key in have,
               "here": store == source.name, **({"kept": True} if kept and os.fsdecode(file) in kept else {})}


def months(db, source, folder=None, month=None, counts=False):
    """{root, thumbs, count, months: [{month, count, photos}]}, newest first"""
    where, args = _where(folder)
    if month:
        where, args = f"{where} AND substr(taken, 1, 7) = ?", [*args, month]
    out = []
    if counts:
        for m, n in db.execute(f"SELECT substr(taken, 1, 7) m, count(*) FROM photos WHERE {where} "
                               "GROUP BY m ORDER BY m DESC", args):
            out.append({"month": m, "count": n})
    else:
        for p in _photos(db, source, where, args):
            if not out or out[-1]["month"] != p["taken"][:7]:
                out.append({"month": p["taken"][:7], "count": 0, "photos": []})
            out[-1]["count"] += 1
            out[-1]["photos"].append(p)
    return {**_about(source), "count": sum(m["count"] for m in out), "months": out}


def _deleted(source, file, size=None):
    """What the Trash knows of a photo in it: {from, deleted, left}, the days until it goes for good. One that nothing
    tells of starts its days at the next clean-up. size: of a photo that is only in the cloud"""
    origin, at = trash.read(source.root, os.path.basename(file), size) or ("", trash.now())
    return {"from": origin, "deleted": trash.said(at), "left": trash.left(at)}


def trashed(db, source):
    """{root, thumbs, count, photos}: what is in the Trash, the latest deleted first"""
    size = lambda p: None if p["here"] else (index.about(db, p["file"]) or {}).get("size")     # noqa: E731
    out = [{**p, **_deleted(source, p["file"], size(p))} for p in _photos(db, source, *_in(library.TRASH))]
    out.sort(key=lambda p: p["deleted"], reverse=True)
    return {**_about(source), "count": len(out), "photos": out}


def in_trash(db):
    where, args = _in(library.TRASH)
    return db.execute(f"SELECT count(*) FROM photos WHERE {where}", args).fetchone()[0]


def _names(db):
    """Every folder: the disk's directories, and those of photos whose originals are elsewhere, up to the top"""
    out = {os.fsdecode(f) for (f,) in db.execute("SELECT folder FROM dirs UNION SELECT folder FROM photos")}
    for f in list(out):
        while f := os.path.dirname(f):
            out.add(f)
    return {f for f in out if f and not library.in_trash(f)} | set(library.OWN)


def is_folder(db, folder):
    return folder in _names(db)


def folders(db):
    """The library's directories by name, empty ones too, then Screenshots and Wallpapers, which are always there.
    count has the photos of the folders in it, as opening it does"""
    own = {os.fsdecode(f): n for f, n in db.execute("SELECT folder, count(*) FROM photos GROUP BY folder")}
    names = _names(db)
    total = dict.fromkeys(names, 0)
    for f, n in own.items():
        while f:
            total[f] = total.get(f, 0) + n      # get: a scan may drop one between the reads
            f = os.path.dirname(f)
    hide = library.hidden()
    # The folder hidden: this one, or the one it is in, which is then what is shown again
    by = lambda f: min((h for h in hide if library.under(f, h)), key=len, default="")     # noqa: E731
    kind = lambda f: next((o.lower() for o in library.OWN if library.under(f, o)), "folder")     # noqa: E731
    row = lambda f: {"folder": f, "name": os.path.basename(f), "count": total[f], "kind": kind(f),     # noqa: E731
                     "hidden": bool(by(f)), "hiddenBy": by(f)}
    place = lambda f: (kind(f) != "folder", f.casefold().split("/"))     # noqa: E731
    return [row(f) for f in sorted(names, key=place)]


def info(db, source, file):
    """All the index knows of one photo; None for one it doesn't have"""
    r = db.execute("SELECT folder, store, size, key, taken, dated, width, height, camera, broken FROM photos "
                   "WHERE file = ?", (os.fsencode(file),)).fetchone()
    if not r:
        return None
    folder, store, size, key, taken, dated, w, h, cam, broken = r
    here = store == source.name
    made = key in thumbs.made(source)
    return {**(_deleted(source, file, None if here else size) if library.in_trash(file) else {}),
            "file": file, "name": os.path.basename(file), "folder": os.fsdecode(folder), "here": here,
            "path": os.path.join(source.root, file) if here else None, "taken": taken, "dated": dated, "size": size,
            "kept": file in keep.paths(source.root), "width": w, "height": h, "camera": cam, "key": key, "broken": bool(broken),
            "thumbs": {s: str(thumbs.folder(source, s) / key) if made else None for s in thumbs.SIZES}}
