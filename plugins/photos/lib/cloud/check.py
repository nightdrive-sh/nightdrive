"""What only looks: `photos cloud status` (from the record and the disk, without the cloud), `verify` (every photo in the cloud
read back) and `rebuild` (a lost record made again from what the cloud has)."""
import contextlib
import os
import time

import index
import library

from . import Stop, aside, auto, browse, catalog, conf, ended, keep, local, moved, progress, remote, state
from .run import enter

BATCH, BATCH_BYTES = 500, 4 << 30       # what is read back between two notes of how far it is


def batches(rows):
    some, size = [], 0
    for r in rows:
        some.append(r)
        size += r.size
        if len(some) == BATCH or size >= BATCH_BYTES:
            yield some
            some, size = [], 0
    if some:
        yield some


def verify(source, download=False, told=None):
    """Every photo of the record read back, those longest unread first, so one cut short goes on where it was. Changes nothing
    in the cloud: what isn't as it was sent is on record as such, and the next upload sends it again from here"""
    set_up = conf.need(source.root)
    cloud, there = set_up["id"], remote.Remote(set_up["remote"])
    got = {"checked": 0, "bytes": 0, "mismatched": 0, "lost": 0, "unread": 0, "failed": []}
    with state.using(cloud) as st, progress.Now(cloud, "verify", told) as now:
        try:
            enter(cloud, there, st)
            rows = sorted((r for r in st.rows().values() if r.state != "sending"), key=lambda r: (r.checked or 0, r.path))
            now(done=0, of=len(rows))
            # Those sent and not read back yet are for the next upload to settle; one that never came is only not sent
            sent = {r.path: ([k for k in state.SUMS if getattr(r, k)], r.size) for r in st.rows("sending").values()}
            for p, look in there.look(sent, download).items():
                if look is not remote.MISSING:
                    got["unread"] += 1
                    got["failed"].append({"file": p, "why": "it was sent, but hasn't been read back yet: the next upload does that"})
            for some in batches(rows):
                look_back(cloud, there, st, some, got, download)
                now(f"{got['checked']} of {len(rows)} checked", done=got["checked"])
            if not got["unread"]:           # the whole of it: by this originals may leave this computer
                st["verified"] = int(time.time())
            if got["unread"] and not got["mismatched"]:
                return got, unread(got)
            return got, Stop("mismatch", f"{len(got['failed'])} in the cloud aren't as they were sent") if got["failed"] else None
        except Stop as e:
            st.failed(e)
            return got, e


def unread(got):
    n = got["unread"]
    return Stop("unread", f"{n} of the files in the cloud couldn't be read back, so it isn't known how {'it is' if n == 1 else 'they are'}. "
                "Check the cloud again when it can be read.") if n else None


def look_back(cloud, there, st, some, got, download=False):
    """Photos of the record read back from the cloud, and the record brought to what was seen. The rows of those that are there
    as they were sent; the others are told of in got"""
    looks = there.look({r.path: ([k for k in state.SUMS if getattr(r, k)], r.size) for r in some}, download)
    enter(cloud, there, st)         # a disk that went away meanwhile isn't photos missing
    return _note(st, some, looks, got)


def _note(st, some, looks, got):
    now, good = int(time.time()), []
    with st.at_once():
        moving = {a for a, _, _ in st.moves()}
        for was in some:
            look, r = looks[was.path], st.row(was.path)
            if not r or r[6:9] != was[6:9]:
                continue
            # As it is now: one that was only in the cloud may have been fetched meanwhile
            got["checked"] += 1
            if r.path in moving:            # by a run cut short: at which end it is isn't known, so neither is that it's missing
                got["unread"] += 1
                got["failed"].append({"file": st.place(r.path) or r.path, "why": "a run was cut short as it moved this one in the "
                                      "cloud: the next upload sees how that went"})
                continue
            if look and state.same(r, dict([look])):
                got["bytes"] += r.size
                good.append(r._replace(state="verified", checked=now))
                st.put(good[-1:])
                continue
            again = "the next upload sends it again" if r.here else "and it isn't on this computer"
            if look == remote.UNREAD:           # nothing is known of it, for bad or good: as it was, and first next time
                why = "it couldn't be read back"
            elif look is remote.MISSING:
                why = f"it is missing from the cloud: {again}"
                if r.here:
                    st.drop([r.path])
                else:
                    st.put([r._replace(state="wrong", checked=now)])
            else:
                why = f"the cloud's copy isn't what was sent: {again}"
                st.put([r._replace(state="wrong", checked=now)])
            got["failed"].append({"file": st.place(r.path) or r.path, "why": why})
            if look == remote.UNREAD:
                got["unread"] += 1
            else:
                got["mismatched"] += 1
                got["lost"] += not r.here
    return good


def status(source):
    """How the cloud stands, as the record and the disk have it"""
    set_up = conf.get(source.root)
    if not set_up:
        return {"remote": None}
    cloud = set_up["id"]
    out = {"remote": set_up["remote"], "running": state.running(cloud), "now": progress.read(cloud), "now_file": str(progress.file(cloud)),
           "auto": set_up.get("auto") is not False, "hold": auto.hold(set_up), "ended": ended.read(cloud)}
    try:
        st = state.State.open(set_up["id"])
    except Stop as e:
        return {**out, "error": {"kind": e.kind, "text": str(e)}}
    try:
        if st["run"] == state.OUTDATED:
            return {**out, "error": {"kind": "state", "text": f"{state.OLD}; {state.REBUILD}."}}
        with st.at_once():
            rows, wants = st.rows(), st.wants()
        here = local.Local(source, st)
        places = {to: r for p, r in rows.items() if (to := wants.get(p, p))}        # {place in the library: Row}
        on, limit = conf.room(source.root)
        sizes = here.counted()
        kept = keep.Kept(set_up["id"])
        there = [r for r in rows.values() if r.state == "verified"]
        done = {r.path for r in there if r.here and here.files.get(r.path) == (r.size, r.mtime, r.ctime)}
        count = lambda sizes: {"count": len(sizes), "bytes": sum(sizes)}        # noqa: E731
        fixed = [n for p, n in sizes.items() if not library.is_photo(p)]
        return {**out,
                "cloud": count([r.size for r in there]),
                "waiting": count([*(s[0] for p, s in here.files.items() if p not in done),
                                  *(rows[p].size for p, to in wants.items() if to and p in rows)]),      # moved, but not there yet
                "gone": sum(r.here and p not in here.files and not here.kept(p) for p, r in rows.items()) + sum(not to for to in wants.values()),
                "only_cloud": sum(not r.here and wants.get(r.path, r.path) is not None for r in there),
                "local": count([s[0] for s in here.files.values()]),
                "here": count(sizes.values()), "free": on, "limit": limit,          # here: what counts towards the limit
                "not_photos": count(fixed),         # videos and raw files, which free.py leaves here
                "held": st["held"] or 0,            # gone from here at once, and left alone until the user says
                "held_key": st["held_key"] or "",   # which ones: `upload --deleted --if-held`
                "not_come": [f for f in st["not_come"] or []         # to be kept here
                             if (r := places.get(f["file"])) and not r.here and r.state == "verified" and f["file"] in kept.paths],
                "kept": sum(kept.has(p, rows[p].sha256 if p in rows else "") for p in here.files),
                "unmounted": here.unmounted,
                "wrong": [to for to, r in places.items() if r.state == "wrong"],
                "problems": [{"file": p, "why": w} for p, w in st.problems().items()],
                "writer": (st["error"] or {}).get("host") or os.uname().nodename, "uploaded": st["uploaded"], "verified": st["verified"], "last_error": st["error"]}
    finally:
        st.close()


def apart(source, there):
    """That the cloud isn't a folder of this computer with the library in it, or in the library"""
    top = there.features().get("String", "")
    if top.startswith("Local file system at ") and local.overlaps(source, top.removeprefix("Local file system at ")):
        raise Stop("setup", f"{there.spec} is in the library itself, or the library in it.")


def set_up(source, spec, moved=False, take_over=False):
    """A remote for this library: a new cloud there, or the library's own from before. moved: it was at another place on this
    machine; take_over: another machine wrote it, and doesn't any more. Without that, one that another writes is only looked at"""
    there, had = remote.Remote(spec), conf.get(source.root)
    apart(source, there)
    me, known = conf.machine(), there.library()
    looked = had["id"] if had and had.get("reads") else ""
    if had and not looked and (known or {}).get("id") != had["id"] and _begun(had["id"]):      # the same cloud may have a new address
        raise Stop("setup", f"Photos Cloud is at {had['remote']} already, with photos there." if had["remote"] != there.spec else
                   f"The cloud with this library's photos isn't at {there.spec} now. Is its disk mounted?")
    if take_over and (not known or looked and known["id"] != looked):
        raise Stop("setup", f"{there.spec} doesn't have the cloud that is to be taken over. Is its disk mounted?")
    if looked and not known and had["remote"] == there.spec:        # else a new one, with this computer's photos alone
        raise Stop("setup", f"The cloud that this computer looks at isn't at {there.spec} now. Is its disk mounted?")
    if not known:
        cloud = os.urandom(16).hex()
        there.keep(remote.LIBRARY, {"id": cloud, "machine": me, "host": os.uname().nodename, "root": source.root})
        if (there.library() or {}).get("id") != cloud:
            raise Stop("unreachable", f"{there.spec} doesn't keep what is written to it.")
        state.State.make(state.path(cloud), cloud, source.root).close()
    else:
        cloud = known["id"]
        if known["machine"] != me and not take_over:
            with state.locked(cloud):               # it may have written it before: no run of that is at work, or was cut short
                aside.recover(source.root)
                _outdated(cloud)
                conf.put(source.root, there.spec, cloud, known["host"])
            if looked not in ("", cloud):
                browse.forget(source.root, looked)
            return {"remote": there.spec, "id": cloud, "new": False, "record": False, "reads": True, "writer": known["host"]}
        if known["machine"] != me:
            with state.locked(cloud):
                _outdated(cloud)
            there.keep(f"{remote.CONTROL}/writer-{known['writers'] + 1}.json", {"machine": me, "host": os.uname().nodename})
        enter(cloud, there)
        _own(source.root, cloud, known, moved or known["machine"] != me)
    conf.put(source.root, there.spec, cloud)
    if looked:
        browse.forget(source.root, looked)
    return {"remote": there.spec, "id": cloud, "new": not known, "record": _current(cloud), "reads": False, "writer": os.uname().nodename}


def _outdated(cloud):
    """The record from when this computer wrote the cloud, if there is one, is only for rebuild to read from now on. The runs'
    numbers don't tell it by themselves: a run whose mark didn't come to the cloud has raised only the record's"""
    if state.path(cloud).exists():
        with contextlib.suppress(state.Broken), state.beside(cloud) as st:      # a broken one stops everything as it is
            st["run"] = state.OUTDATED


def _current(cloud):
    """Whether there is a record that upload can go on with"""
    try:
        with state.beside(cloud) as st:
            return st["run"] != state.OUTDATED
    except Stop:
        return False


def _own(root, cloud, known, moved):
    """That the cloud is of the library at root: another one would send its own photos in place of those"""
    was = conf.root_of(cloud) or known["root"]
    if state.path(cloud).exists():
        try:
            with state.using(cloud) as st:
                was = st["root"]
                if moved:
                    st["root"] = was = root
        except Stop as e:
            if e.kind == "busy":
                raise               # a broken record is for rebuild to mend
    if was != root and not moved:
        raise Stop("setup", f"That is the cloud of the library at {was}. If it is this one, moved: add --moved; another library "
                   "needs a folder of its own there.")


def _begun(cloud):
    """Whether a cloud has photos by its record; one that can't be read may have"""
    try:
        with state.using(cloud) as st:
            return bool(st.rows())
    except Stop:
        return True


def rebuild(source, told=None, about=lambda path: None):
    """The record made again: each file in the cloud with its checksum, and whether it is here as the same. What is only in the
    cloud is kept as such: whether it was deleted here can't be told any more. So is one that differs from the file here, which
    upload leaves alone and says so. unseen: the photos of those that the timeline can't show; empty: the folders with nothing
    here, when the old record can't tell which of them are other disks. about: what the index knows of a photo that isn't here; the
    list there (catalog.py) knows the rest, on a new computer"""
    set_up_ = conf.need(source.root)
    cloud, there, p = set_up_["id"], remote.Remote(set_up_["remote"]), state.path(set_up_["id"])
    with state.locked(cloud), progress.Now(cloud, "rebuild", told) as now:
        enter(cloud, there)
        aside.recover(source.root)
        last = catalog.latest(there, cloud)         # first: without it the rest is read in vain
        fresh = p.with_name(f"{p.name}.new")
        fresh.unlink(missing_ok=True)
        st = state.State.make(fresh, cloud, source.root, there.last_run())
        try:
            disks = st.mounts_of(p)
            st.mounts(disks)            # or a photo on a disk that is away would be fetched to the folder under it
            here = local.Local(source, st)
            if here.away:
                raise Stop("library", f"{source.root} can't be read.")
            got = {"both": 0, "only_cloud": 0, "unread": 0, "unseen": 0, "empty": [], "failed": []}
            files = [state.Row(f, "verified", 0, n, None, None, "", "", "", 0) for f, n in there.everything().items()]
            for some in batches(files):
                looks = there.look({r.path: (state.SUMS, r.size) for r in some})
                _found(st, source.root, here, some, looks, got)
                n = got["both"] + got["only_cloud"] + len(got["failed"])
                now(f"{n} of {len(files)} read", done=n, of=len(files))
            listed, got_ = _listed(st, last), st.rows()
            st["unread"] = sorted(r.path for r in files if r.path not in got_)      # share.py keeps them in the list
            enter(cloud, there)
        except BaseException:
            st.close()
            fresh.unlink(missing_ok=True)
            raise
        # What the user moves now would be written to the old record after it was read
        with index.lock("change"):
            _instead(st, p, fresh, source, here, about, disks, got, listed)
    return got


def _listed(st, there):
    """{path: what the index is to have of it} of the photos that are only in the cloud, where the list is of the same bytes"""
    find = catalog.finder(there)
    return {p: {k: e[k] for k in catalog.ABOUT} for p, r in st.rows().items() if not r.here and (e := find(r))}


def _instead(st, p, fresh, source, here, about, disks, got, listed):
    """The new record in the place of the old one, with what that one knew"""
    with contextlib.closing(st):
        try:
            away = moved.carry(st, moved.remembered(p), source.root, here, about, listed)
            only = {f for f, r in st.rows().items() if not r.here}
            got["unseen"] = sum(os.path.splitext(f)[1].lower() in library.PHOTOS for f in only - away.keys())
            if disks is None:
                full = {f.partition("/")[0] for f in here.files}
                got["empty"] = sorted({f.partition("/")[0] for f in only if "/" in f} - full - {library.HIDDEN})
        except BaseException:
            fresh.unlink(missing_ok=True)
            raise
    old = f"{p}.old-{int(time.time())}"
    for end in ("", "-wal", "-shm"):        # an old one's journal beside a new record would break that too
        if os.path.exists(f"{p}{end}"):
            os.rename(f"{p}{end}", f"{old}{end}")
    os.rename(fresh, p)


def _found(st, root, here, some, looks, got):
    now, rows = int(time.time()), []
    for r in some:
        look = looks[r.path]
        if not look:
            got["unread"] += 1
            got["failed"].append({"file": r.path, "why": "it couldn't be read from the cloud, so it isn't on record: rebuild again when it can"})
            continue
        r = r._replace(checked=now, sent=now, **{look[0]: look[1]})
        if r.path not in here.files:
            rows.append(r)
            got["only_cloud"] += 1
            continue
        try:
            found = local.digest(root, r.path)
        except OSError as e:
            got["failed"].append({"file": r.path, "why": e.strerror or str(e)})
            continue
        if state.same(r, found.sums):
            rows.append(state.Row(r.path, "verified", 1, *found.stat, *(found.sums[k] for k in state.SUMS), now, sent=now))
            got["both"] += 1
        else:
            rows.append(r)          # as one that is only there, which it is
            got["only_cloud"] += 1
            got["failed"].append({"file": r.path, "why": "the cloud has another version of it, which is left alone: rename this one to send it"})
    with st.at_once():
        st.put(rows)
