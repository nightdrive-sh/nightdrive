"""What the index answers: the timeline and a folder by month, the folders, one photo. The window reads the same
(`photos … --json`), so what is on the timeline is settled here alone."""
import os

import library
import thumbs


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
    for f in (*library.OWN, *library.hidden()):
        sql, more = _in(f)
        parts.append(f"NOT {sql}")
        args += more
    return " AND ".join(parts), args


def months(db, source, folder=None, month=None, counts=False):
    """{root, thumbs, count, months: [{month, count, photos}]}, newest first. root and thumbs are said once and not in
    each photo: its original is root/file (when here), its thumbnails thumbs.large/key and thumbs.small/key"""
    where, args = _where(folder)
    if month:
        where, args = f"{where} AND substr(taken, 1, 7) = ?", [*args, month]
    out, have = [], set() if counts else thumbs.made(source)
    if counts:
        for m, n in db.execute(f"SELECT substr(taken, 1, 7) m, count(*) FROM photos WHERE {where} "
                               "GROUP BY m ORDER BY m DESC", args):
            out.append({"month": m, "count": n})
    else:
        for file, taken, w, h, key, store in db.execute(
                f"SELECT file, taken, width, height, key, store FROM photos WHERE {where} "
                "ORDER BY taken DESC, file DESC", args):
            if not out or out[-1]["month"] != taken[:7]:
                out.append({"month": taken[:7], "count": 0, "photos": []})
            out[-1]["count"] += 1
            out[-1]["photos"].append({"file": os.fsdecode(file), "taken": taken, "width": w, "height": h, "key": key,
                                      "thumb": key in have, "here": store == source.name})
    return {"root": source.root, "thumbs": {s: str(thumbs.folder(source, s)) for s in thumbs.SIZES},
            "count": sum(m["count"] for m in out), "months": out}


def _names(db):
    """Every folder: the disk's directories, and those of photos whose originals are elsewhere, up to the top"""
    out = {os.fsdecode(f) for (f,) in db.execute("SELECT folder FROM dirs UNION SELECT folder FROM photos")}
    for f in list(out):
        while f := os.path.dirname(f):
            out.add(f)
    return out - {""} | set(library.OWN)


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
    kind = lambda f: next((o.lower() for o in library.OWN if library.under(f, o)), "folder")     # noqa: E731
    row = lambda f: {"folder": f, "name": os.path.basename(f), "count": total[f], "kind": kind(f),     # noqa: E731
                     "hidden": any(library.under(f, h) for h in hide)}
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
    return {"file": file, "name": os.path.basename(file), "folder": os.fsdecode(folder), "here": here,
            "path": os.path.join(source.root, file) if here else None, "taken": taken, "dated": dated, "size": size,
            "width": w, "height": h, "camera": cam, "key": key, "broken": bool(broken),
            "thumbs": {s: str(thumbs.folder(source, s) / key) if made else None for s in thumbs.SIZES}}
