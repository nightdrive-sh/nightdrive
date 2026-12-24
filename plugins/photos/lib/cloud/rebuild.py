"""`photos cloud rebuild`: a lost record of the cloud made again from what the cloud has, which it reads and never changes.

What the cloud can't tell comes from the record there was, when that can still be read, and from the list that the last upload left
there (catalog.py): where the user had put the photos that are only there, how the timeline has them, and which of them are missing
now or aren't what was sent. A photo that nothing was said of would be forgotten without a word."""
import contextlib
import os
import time

import index
import library

from . import Stop, aside, catalog, conf, local, moved, progress, remote, state
from .check import batches, unread
from .run import enter

GONE = "it is missing from the cloud, and it isn't on this computer"
DAMAGED = "the cloud's copy isn't what was sent, and it isn't on this computer"
LISTED = "the cloud had it when its photos were last listed, and it is neither there nor here now"


def rebuild(source, told=None, about=lambda path: None):
    """The record made again: each file in the cloud with its checksum, and whether it is here as the same. What is only in the
    cloud is kept as such: whether it was deleted here can't be told any more. So is one that differs from the file here, which
    upload leaves alone and says so. unseen: those that the timeline can't show; empty: the folders with nothing
    here, when the old record can't tell which of them are other disks. about: what the index knows of a photo that isn't here; the
    list there (catalog.py) knows the rest, on a new computer"""
    set_up = conf.need(source.root)
    cloud, there, p = set_up["id"], remote.Remote(set_up["remote"]), state.path(set_up["id"])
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
            files = {f: state.Row(f, "verified", 0, n, None, None, "", "", "", 0) for f, n in there.everything().items()}
            n = 0
            for some in batches(files.values()):
                looks = there.look({r.path: (state.SUMS, r.size) for r in some})
                _found(st, source.root, here, some, looks, got)
                n += len(some)
                now(f"{n} of {len(files)} read", done=n, of=len(files))
            if files and got["unread"] == len(files):       # it would say nothing, in the place of one that may say something
                raise unread(got)
            enter(cloud, there)
        except BaseException:
            st.close()
            fresh.unlink(missing_ok=True)
            raise
        # What the user moves now would be written to the old record after it was read
        with index.lock("change"):
            _instead(st, p, fresh, source, here, about, disks, got, files, last)
    return got


def _found(st, root, here, some, looks, got):
    now, rows = int(time.time()), []
    for r in some:
        look = looks[r.path]
        if not look:
            got["unread"] += 1
            got["failed"].append({"file": r.path, "why": "it couldn't be read from the cloud, so it isn't known how it is: rebuild again when it can"})
            continue
        r = r._replace(checked=now, sent=now, **{look[0]: look[1]})
        if r.path not in here.files:
            rows.append(r)
            got["only_cloud"] += 1
            continue
        try:
            found = local.digest(root, r.path)
        except OSError as e:            # on record as one that is only there: the next upload looks at the one here again
            rows.append(r)
            got["only_cloud"] += 1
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


# ── In the place of the old one ──

def _instead(st, p, fresh, source, here, about, disks, got, files, last):
    """The new record in the place of the old one, with what that one knew"""
    with contextlib.closing(st):
        try:
            old = moved.before(p)
            had = moved.remembered(old)
            with st.at_once():
                _as_it_was(st, old, files)
                if old and old.run != state.OUTDATED and old.run >= st["run"]:
                    _compared(st, old, had, here, files, got)
                else:           # none, or one from before what others may have moved and deleted there: only the list can tell
                    _unlisted(st, last, here, files, got)
                rows = st.rows()
                st["unread"] = sorted(files.keys() - rows.keys())       # share.py keeps them in the list
            moved.carry(st, had, source.root, here, about, _listed(rows, last))
            got["unseen"] = st.unseen()
            if disks is None:
                full = {f.partition("/")[0] for f in here.files}
                got["empty"] = sorted({f.partition("/")[0] for f, r in rows.items() if not r.here and "/" in f} - full - {library.HIDDEN})
        except BaseException:
            fresh.unlink(missing_ok=True)
            raise
    was = f"{p}.old-{int(time.time())}"
    for end in ("", "-wal", "-shm"):        # an old one's journal beside a new record would break that too
        if os.path.exists(f"{p}{end}"):
            os.rename(f"{p}{end}", f"{was}{end}")
    os.rename(fresh, p)


def _as_it_was(st, old, files):
    """A file in the cloud that couldn't be read now is what it was, for all one knows, and the first that the next verify reads"""
    rows = st.rows()
    st.put([old.rows[f]._replace(checked=0) for f, r in files.items()
            if old and f not in rows and f in old.rows and old.rows[f].size == r.size])


def _compared(st, old, had, here, files, got):
    """The photos that were only in the cloud by the old record, which knows all that was done there: one that is at another path
    now, as in a cloud put back from a snapshot, is still where the user had it; one that is missing or damaged is on record as such,
    by what it was when it was sent"""
    rows, now, trashed = st.rows(), int(time.time()), {a for a, _, trash in old.moves if trash}
    at = {(k, getattr(r, k)): p for p, r in rows.items() if p not in old.rows for k in state.SUMS if getattr(r, k)}
    for p, (r, place, _) in list(had.items()):
        sums = {k: getattr(r, k) for k in state.SUMS}
        if p not in old.rows or place is None or p in trashed or p in rows and state.same(rows[p], sums):
            continue
        if other := next((at[k, v] for k, v in sums.items() if (k, v) in at), None):
            had.setdefault(other, had[p])
            continue
        if _here(here, r, (p, place)):          # the next upload sends it
            continue
        why = DAMAGED if p in files else GONE
        if p not in rows or not rows[p].here:
            st.put([r._replace(state="wrong", checked=now)])
        got["failed"].append({"file": place, "why": why})


def _unlisted(st, last, here, files, got):
    """The photos of the list in the cloud whose bytes are nowhere"""
    rows = st.rows()
    have = {(k, getattr(r, k)) for r in rows.values() for k in state.SUMS if getattr(r, k)}
    for p, e in last.items():
        if p in files and p not in rows or any((k, e[k]) in have for k in state.SUMS if e.get(k)):
            continue                    # not read, which is told of already
        if not _here(here, e, (p, e["file"])):
            got["failed"].append({"file": e["file"], "why": LISTED})


def _here(here, what, places):
    """Whether one of places has these bytes on this computer; what: a Row, or an entry of the list"""
    if isinstance(what, state.Row):
        what = what._asdict()
    for p in places:
        with contextlib.suppress(OSError):
            if p in here.files and here.files[p][0] == what["size"] and \
                    any(what.get(k) == v for k, v in local.digest(here.root, p).sums.items()):
                return True
    return False


def _listed(rows, last):
    """{path: what the index is to have of it} of the photos that are only in the cloud, where the list is of the same bytes"""
    find = catalog.finder(last)
    return {p: {k: e[k] for k in catalog.ABOUT} for p, r in rows.items() if not r.here and (e := find(r))}
