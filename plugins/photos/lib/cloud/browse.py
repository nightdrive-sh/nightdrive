"""A computer that only looks at a library's cloud, which another one writes: the timeline has the cloud's photos beside its own,
by the list and the small pictures that the other sent there (share.py), and opening one fetches the original into the cache.

It can change nothing there: everything that writes to a cloud, or to the record of one, asks conf.need, which stops here; the
remote is asked only what reads (remote.Remote's reads); and the cloud's own folder names the machine that writes (run.enter).
Nor does it put anything in ~/Pictures: what it has of the cloud is a cache, made again when it is lost.

  ~/.local/state/nightdrive/photos/library-CLOUD.json    {"n": the list's number there, "made": when, "photos": {place: …}}
  ~/.cache/nightdrive/photos/LIBRARY/originals/SHA/NAME  an opened original, the longest unasked for away first over the limit"""
import contextlib
import functools
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

import index
import library
import thumbs

from . import Stop, auto, catalog, conf, ended, local, pictures, places, progress, remote, state, units

SPARE = 500 * 10**6     # bytes left free on this computer's disk


def now():
    return int(time.time())


# ── The list, as it was last read ──

def file(cloud):
    return conf.states() / f"library-{cloud}.json"


def load(cloud):
    """None when there is none that can be read: the next look at the cloud gets it"""
    try:
        return _parsed(str(file(cloud)), file(cloud).stat().st_mtime_ns)
    except (OSError, ValueError, KeyError, TypeError):
        return None


@functools.lru_cache(1)         # a big library's takes a while, and each photo of a command asks
def _parsed(path, _stamp):
    with open(path) as f:
        got = json.load(f)
    if not isinstance(got["photos"], dict) or not int(got["n"]):
        raise ValueError(path)
    return got


def told(set_up, since=None):
    """As away.told: the photos the index is to have as only in the cloud. The other computer's Trash isn't this one's to show"""
    try:
        stamp = f"{set_up['id']}:reads:{file(set_up['id']).stat().st_mtime_ns}"
    except OSError:
        stamp = f"{set_up['id']}:reads:0"
    if stamp == since:
        return stamp, None
    got = load(set_up["id"]) or {"photos": {}}
    return stamp, {p: {k: e[k] for k in catalog.ABOUT} for p, e in got["photos"].items() if not library.in_trash(p)}


# ── Looking at the cloud ──

def _library(set_up, there, root):
    """The cloud's own word of whose it is, checked"""
    got = there.library()
    if not got or got["id"] != set_up["id"]:
        raise Stop("elsewhere", f"{there.spec} isn't the cloud this library was in.")
    if got["host"] != set_up.get("host"):
        conf.choose(root, host=got["host"])
    return got


def _read_list(set_up, there, root):
    """The list as the cloud has it now, on this computer; None when there is none there"""
    host = _library(set_up, there, root)["host"]
    had, n = load(set_up["id"]), max(there.catalogs(), default=0)
    _looked(set_up["id"]).touch()
    if not n:
        return None
    if had and had["n"] == n:
        return had
    made, photos = catalog.unpack(there.catalog(n), set_up["id"])
    got = {"n": n, "made": made, "host": host, "photos": photos}
    conf.write(file(set_up["id"]), got, None)
    return got


def refresh(source, db, told_=None, hold=None):
    """The timeline as the cloud has it now, and the small pictures that aren't here yet: {photos, pictures, error}"""
    set_up = conf.looks(source.root)
    there = remote.Remote(set_up["remote"], reads=True)
    out = {"photos": 0, "pictures": 0, "failed": []}
    with state.locked(set_up["id"]), progress.Now(set_up["id"], "refresh", told_) as now_:
        got = _read_list(set_up, there, source.root)
        index.whole(db, source)
        if not got:
            return {**out, "none": True}
        out["photos"] = len(got["photos"])
        if want := pictures.wanted(db, source):
            have = there.thumbs()
            want = [k for k in want if k in have]
            now_(done=0, of=len(want))

            def came(keys):
                out["pictures"] += len(keys)
                index.bump(db)
                now_(f"{out['pictures']} of {len(want)} small pictures", done=out["pictures"])
            pictures.bring(source, there, want, came, hold)
    return out


def by_itself(source, db):
    """The timer's: when this computer is online, and not on a metered network. How it went is for the window to say"""
    if auto.waits(source.root):
        return
    cloud = conf.looks(source.root)["id"]
    with contextlib.suppress(Stop), ended.noted(cloud, "refresh"):
        refresh(source, db, hold=lambda: auto.WHY.get(auto.waits(source.root), ""))
        ended.note(cloud, "refresh", None)


# ── An original ──

def _folder(root):
    return library.place(root) / "originals"


def _place(root, e):
    return _folder(root) / next(e[k] for k in catalog.SUMS if e.get(k))[:32] / os.path.basename(e["at"])


def _entry(set_up, path):
    return ((load(set_up["id"]) or {}).get("photos") or {}).get(path)


def cached(root, path):
    """The original of the photo at path as a file here; None when it isn't. One asked for now goes last"""
    e = _entry(conf.looks(root), path)
    p = e and _place(root, e)
    try:
        if not p or os.lstat(p).st_size != e["size"]:
            return None
        os.utime(p.parent)
        return str(p)
    except OSError:
        return None


def original(source, path, told_=None, stay=()):
    """cached(), fetched when need be; told(file, bytes so far, all of them); stay: folders of others that make no room for it"""
    set_up = conf.looks(source.root)
    if got := cached(source.root, path):
        return got
    there = remote.Remote(set_up["remote"], reads=True)
    for again in (False, True):
        if not (e := _entry(set_up, path)):
            raise library.LibraryError("it isn't in the cloud any more")
        if why := _fetch(source.root, there, e, path, told_, stay):
            # It may have been moved, edited or deleted since this read the list
            if not again and _changed(set_up, there, source.root, e, path):
                continue
            raise library.LibraryError(why)
        return str(_place(source.root, e))


def _changed(set_up, there, root, e, path):
    got = _read_list(set_up, there, root)
    return bool(got) and got["photos"].get(path) != e


def _fetch(root, there, e, path, told_, stay):
    """Why it didn't come; "" when it did, whole by its checksum"""
    folder = _folder(root)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if shutil.disk_usage(folder).free < e["size"] + SPARE:
        raise library.LibraryError("there is no room for it on this computer's disk")
    if told_:
        told_(path, 0, e["size"])
    fd, part = tempfile.mkstemp(dir=folder, prefix=".part-")
    try:
        with os.fdopen(fd, "wb") as f:
            there.fetch(e["at"], f, e["size"], told_ and (lambda n: told_(path, n, e["size"])))
        sums = local.digest(folder, os.path.basename(part)).sums
        if os.stat(part).st_size != e["size"] or any(e[k] != sums[k] for k in catalog.SUMS if e.get(k)):
            return f"it couldn't be downloaded: {there.fault}" if there.fault else "what came isn't the photo that was uploaded there: try again"
        os.chmod(part, 0o400)       # a copy to look at: what is changed here goes nowhere
        os.utime(part, ns=(time.time_ns(), e["mtime"]))
        dst = _place(root, e)
        dst.parent.mkdir(mode=0o700, exist_ok=True)
        os.replace(part, dst)
        os.utime(dst.parent)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(part)
    _trim(root, {dst.parent, *stay})
    return ""


def _held(root):
    """[(when it was last asked for, bytes, folder)] of the originals here, and what fetches that were killed left"""
    out = []
    with contextlib.suppress(OSError):
        for d in _folder(root).iterdir():
            with contextlib.suppress(OSError):
                if d.is_dir():
                    out.append((d.stat().st_mtime, sum(f.stat().st_size for f in d.iterdir()), d))
                elif d.stat().st_ctime < now() - pictures.STALE:
                    d.unlink()
    return sorted(out, key=lambda x: x[:2])


def _trim(root, but=()):
    """Originals away until the rest fit in the limit; but: those that have just come, which stay whatever their size"""
    held, limit = _held(root), conf.cache(root)
    size = sum(n for _, n, _ in held)
    for _, n, d in held:
        if size <= limit:
            return
        if d not in but:
            shutil.rmtree(d, ignore_errors=True)
            size -= n


def limit(source, most):
    conf.looks(source.root)
    conf.choose(source.root, cache=most)
    _trim(source.root)


def fetch(source, files, told_=None):
    """As fetch.fetch, with where each is: here an original is only in the cache. All of them are there when this returns, over
    the limit too until the next one is opened: a copy of them is about to be made"""
    got, stay = {"done": [], "failed": [], "paths": {}}, set()
    for f in files:
        try:
            if not (p := source.local(f)):
                p = original(source, f, told_, stay)
                stay.add(Path(p).parent)
            got["paths"][f] = p
            got["done"].append(f)
        except (OSError, library.LibraryError) as e:
            got["failed"].append({"file": f, "why": getattr(e, "strerror", None) or str(e)})
    return got


# ── How it stands ──

def status(source, db, set_up):
    cloud = set_up["id"]
    out = {"remote": set_up["remote"], "place": places.kind(set_up["remote"]), "reads": True, "writer": set_up.get("host") or "", "running": state.running(cloud),
           "now": progress.read(cloud), "now_file": str(progress.file(cloud)), "auto": set_up.get("auto") is not False,
           "hold": auto.hold(set_up), "ended": ended.read(cloud), "limit": conf.cache(source.root), "every": units.every()}
    held = _held(source.root)
    out["cached"] = {"count": len(held), "bytes": sum(n for _, n, _ in held)}
    got = load(cloud)
    photos = {p: e for p, e in (got or {"photos": {}})["photos"].items() if not library.in_trash(p)}
    here = {os.fsdecode(f): key for f, key in db.execute("SELECT file, key FROM photos WHERE store = ?", (source.name,))}
    return {**out, "none": got is None, "made": got and got["made"], "read": _read(cloud),
            "cloud": {"count": len(photos), "bytes": sum(e["size"] for e in photos.values())},
            "pictures": len({e["key"] for e in photos.values() if not e["broken"]} - thumbs.made(source)),     # still to come
            # Where this computer has another photo of the same name, the timeline has that one
            "covered": sorted(p for p, e in photos.items() if here.get(p, e["key"]) != e["key"])}


def _looked(cloud):
    """Whose time is when the cloud was last looked at: the list itself is written only when there is a new one"""
    return conf.states() / f"looked-{cloud}"


def _read(cloud):
    with contextlib.suppress(OSError):
        return int(_looked(cloud).stat().st_mtime)
    return None


# ── Its end ──

def forget(root, cloud):
    """What this computer has of a cloud that it only looked at"""
    for p in (file(cloud), _looked(cloud)):
        p.unlink(missing_ok=True)
    shutil.rmtree(_folder(root), ignore_errors=True)


def leave(source, db):
    """This computer doesn't look at the cloud any more. Nothing in it changes, nor in this computer's own photos"""
    cloud = conf.looks(source.root)["id"]
    # The settings last: cut short before that, it can be done again. No scan in between, which would bring the photos back
    with state.locked(cloud), index.lock("scan"):
        index.nowhere(db)
        forget(source.root, cloud)
        conf.drop(source.root)
