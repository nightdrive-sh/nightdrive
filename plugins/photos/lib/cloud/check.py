"""What only looks: `photos cloud status` (from the record and the disk, without the cloud) and `verify` (every photo in the cloud
read back); and `setup`, by which a remote becomes the library's cloud."""
import contextlib
import os
import time

import library

from . import Stop, aside, auto, browse, conf, ended, keep, local, places as remotes, progress, remote, state, units
from .run import enter, in_step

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
                    got["failed"].append({"file": p, "why": "it was uploaded, but not checked yet: the next upload does that"})
            for some in batches(rows):
                look_back(cloud, there, st, some, got, download)
                now(f"{got['checked']} of {len(rows)} checked", done=got["checked"])
            if not got["unread"]:           # the whole of it: by this originals may leave this computer
                st["verified"] = int(time.time())
            if got["unread"] and not got["mismatched"]:
                return got, unread(got)
            return got, Stop("mismatch", f"{len(got['failed'])} in the cloud aren't as they were uploaded") if got["failed"] else None
        except Stop as e:
            st.failed(e)
            return got, e


def unread(got):
    n = got["unread"]
    return Stop("unread", f"{n} of the files in the cloud couldn't be checked, so it isn't known how {'it is' if n == 1 else 'they are'}. "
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
            again = "it is uploaded again next time" if r.here else "and it isn't on this computer"
            if look == remote.UNREAD:           # nothing is known of it, for bad or good: as it was, and first next time
                why = "it couldn't be checked"
            elif look is remote.MISSING:
                why = f"it is missing from the cloud: {again}"
                if r.here:
                    st.drop([r.path])
                else:
                    st.put([r._replace(state="wrong", checked=now)])
            else:
                why = f"the cloud's copy isn't what was uploaded: {again}"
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
    out = {"remote": set_up["remote"], "place": remotes.kind(set_up["remote"]), "running": state.running(cloud), "now": progress.read(cloud), "now_file": str(progress.file(cloud)),
           "auto": set_up.get("auto") is not False, "hold": auto.hold(set_up), "ended": ended.read(cloud)}
    try:
        st = state.State.open(set_up["id"])
    except Stop as e:
        return {**out, "error": {"kind": e.kind, "text": str(e)}}
    try:
        if why := state.old(st["run"]):
            return {**out, "error": {"kind": "state", "text": f"{why}; {state.REBUILD}."}}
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
        away = [r.size for r in there if not r.here and wants.get(r.path, r.path) is not None]
        return {**out,
                "cloud": count([r.size for r in there]),
                "waiting": count([*(s[0] for p, s in here.files.items() if p not in done),
                                  *(rows[p].size for p, to in wants.items() if to and p in rows)]),      # moved, but not there yet
                "gone": sum(r.here and p not in here.files and not here.kept(p) for p, r in rows.items()) + sum(not to for to in wants.values()),
                "unseen": st.unseen(),              # only in the cloud, and the timeline has nothing to show of them
                "only_cloud": len(away), "only_cloud_bytes": sum(away),
                "local": count([s[0] for s in here.files.values()]),
                "here": count(sizes.values()), "free": on, "limit": limit,          # here: what counts towards the limit
                "not_photos": count(fixed),         # videos and raw files, which free.py leaves here
                "cloud_not_photos": count([r.size for r in there if not library.is_photo(r.path)]),
                "held": st["held"] or 0,            # gone from here at once, and left alone until the user says
                "held_key": st["held_key"] or "",   # which ones: `upload --deleted --if-held`
                "not_come": [f for f in st["not_come"] or []         # to be kept here
                             if (r := places.get(f["file"])) and not r.here and r.state == "verified" and f["file"] in kept.paths],
                "kept": sum(kept.has(p, rows[p].sha256 if p in rows else "") for p in here.files),
                "unmounted": here.unmounted,
                "wrong": [to for to, r in places.items() if r.state == "wrong"],
                "problems": [{"file": p, "why": w} for p, w in st.problems().items()],
                "writer": (st["error"] or {}).get("host") or os.uname().nodename, "uploaded": st["uploaded"], "verified": st["verified"], "last_error": st["error"],
                "every": units.every()}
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
    in_step(source)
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
        with state.locked(cloud):
            _older(cloud, there)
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


def _older(cloud, there):
    """The record is for rebuild alone too where the cloud is a copy from before what this computer has written: by it photos would be
    there which aren't"""
    with contextlib.suppress(state.Broken), state.beside(cloud) as st:
        if not state.old(st["run"]) and there.last_run() < (st["marked"] or 0):
            st["run"] = state.OLDER


def _current(cloud):
    """Whether there is a record that upload can go on with"""
    try:
        with state.beside(cloud) as st:
            return not state.old(st["run"])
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
