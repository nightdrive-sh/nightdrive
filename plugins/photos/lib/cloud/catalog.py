"""The list of the cloud's photos as the timeline has them, sent there with them (share.py): what a computer without the originals
shows (browse.py), and what a lost record and index are made again with (check.rebuild).

  {"version": 1, "id": the cloud's, "host": which computer made it, "made": when, "photos": [
     {"file": "Norway/a.jpg", "sha256": …, "size": …, "mtime": …, "key": …, "taken": …, …}]}     gzipped

file is the photo's place in the library, and at its path in the cloud where that is another still (state.py's wants). What is read
from the cloud isn't trusted: a path that leads out of the library or a name that is no key is left out (_good)."""
import gzip
import hashlib
import io
import json
import re
import time

import index
import library

from . import Stop, local, state

VERSION = 1
MOST = 500_000_000      # bytes of a list once it is unpacked: more isn't one
ABOUT = index.COLUMNS[3:]       # what the index knows of a photo
TAKEN = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")
KEY = re.compile(r"[0-9a-f]{32}")
SUMS = {"sha256": 64, "sha1": 40, "md5": 32}


class Damaged(Stop):
    """A list that isn't whole, or isn't one: it won't be any better the next time"""


def entry(place, row, about):
    """A photo of the record for the list"""
    out = {"file": place, **{k: about.get(k) for k in ABOUT}, "size": row.size, "broken": 1 if about.get("broken") else None}
    out.update({k: getattr(row, k) for k in state.SUMS if getattr(row, k)})
    if place != row.path:
        out["at"] = row.path
    return {k: v for k, v in out.items() if v is not None}


def digest(what):
    """What tells one list from another, whenever and wherever it was made"""
    return hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()


def pack(cloud, host, photos):
    text = json.dumps({"version": VERSION, "id": cloud, "host": host, "made": int(time.time()), "photos": photos}, separators=(",", ":"))
    return gzip.compress(text.encode(), mtime=0)


def unpack(raw, cloud):
    """(when it was made, {place: entry}), each entry with all of ABOUT, its sums and at"""
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
            text = f.read(MOST + 1)
        if len(text) > MOST:
            raise ValueError("it is too long")
        got = json.loads(text)
        if got["version"] > VERSION:
            raise Stop("setup", "The list of the cloud's photos is from a newer Photos: update this computer.")
        if got["id"] != cloud:
            raise ValueError("it is another library's")
        return int(got["made"]), {e["file"]: _whole(e) for e in got["photos"] if _good(e)}
    except (OSError, EOFError, ValueError, KeyError, TypeError, OverflowError, RecursionError) as e:
        raise Damaged("unreachable", f"The list of the cloud's photos can't be read: {e}") from None


def _whole(e):
    return {**{k: e.get(k) for k in ABOUT}, **{k: e[k] for k in SUMS if e.get(k)}, "at": e.get("at") or e["file"], "file": e["file"]}


def _path(p):
    """Whether it is a photo's place in the library, or in its Trash, and nowhere else"""
    if not isinstance(p, str) or "\0" in p or local.unfit(p):
        return False
    inside = p.removeprefix(f"{library.TRASH}/")
    return library.is_photo(p) and not any(x.startswith(".") or not x for x in inside.split("/"))


def _good(e):
    def is_(k, kind, most=None, none=True):
        v = e.get(k)
        return v is None and none or type(v) is kind and (most is None or 0 <= v <= most)
    try:
        return bool(isinstance(e, dict) and _path(e["file"]) and ("at" not in e or _path(e["at"]))
                    and is_("size", int, 1 << 50, False) and type(e.get("mtime")) is int and abs(e["mtime"]) < 1 << 63
                    and isinstance(e.get("key"), str) and KEY.fullmatch(e["key"]) and isinstance(e.get("taken"), str) and TAKEN.fullmatch(e["taken"])
                    and e.get("dated") in ("exif", "file") and is_("width", int, 1 << 20) and is_("height", int, 1 << 20)
                    and is_("turn", int, 8) and is_("camera", str) and is_("broken", int, 1)
                    and any(e.get(k) for k in SUMS)
                    and all(e.get(k) is None or isinstance(e[k], str) and re.fullmatch(f"[0-9a-f]{{{n}}}", e[k]) for k, n in SUMS.items()))
    except (KeyError, TypeError):
        return False


def latest(there, cloud):
    """The last whole list in the cloud, as {path there: what the index knew of it, with its sums}; {} when there is none. Stop when
    that can't be told: what is made without it would take its place"""
    for n in reversed(there.catalogs()):
        try:
            return {e["at"]: e for e in unpack(_read(there, n), cloud)[1].values()}
        except Damaged:
            continue
    return {}


def _read(there, n):
    """Damaged when it is this file alone that can't be read, now nor again: waiting for it would keep a rebuild from ever ending"""
    try:
        return there.catalog(n)
    except Stop:
        there.library()         # Stop when the remote doesn't answer
    try:
        return there.catalog(n)
    except Stop as e:
        there.library()
        raise Damaged(e.kind, str(e)) from None


def finder(listed):
    """find(Row): what a list (latest()) has of the same bytes, at the Row's path or, once moved there, at another; None"""
    by = {(k, e[k]): e for e in listed.values() for k in state.SUMS if e.get(k)}

    def find(row):
        for e in (listed.get(row.path), *(by.get((k, getattr(row, k))) for k in state.SUMS)):
            if e and e["size"] == row.size and state.same(row, {k: e.get(k) for k in state.SUMS}):
                return e
        return None
    return find
