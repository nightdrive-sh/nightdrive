"""`photos cloud rebuild`: a lost record of the cloud made again from what the cloud has, which it reads and never changes.

What the cloud can't tell comes from the record there was, when that can still be read, and from the list that the last upload left
there (catalog.py): where the user had put the photos that are only there, how the timeline has them (moved.carry), and which of them
are missing now or aren't what was sent (compared.py)."""
import contextlib
import os
import time

import index
import library

from . import Stop, aside, catalog, compared, conf, local, moved, progress, remote, state
from .check import batches, unread
from .run import enter


def rebuild(source, told=None, about=lambda path: None):
    """The record made again: each file in the cloud with its checksum, and whether it is here as the same. What is only in the
    cloud is kept as such: whether it was deleted here can't be told any more. So is one that differs from the file here, which
    upload leaves alone and says so. unseen: those that the timeline can't show; missing: those that should be there, and are nowhere; empty: the folders with nothing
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
            got = {"both": 0, "only_cloud": 0, "unread": 0, "missing": 0, "unseen": 0, "empty": [], "failed": []}
            files = {f: state.Row(f, "verified", 0, n, None, None, "", "", "", 0) for f, n in there.everything().items()}
            n = 0
            for some in batches(files.values()):
                looks = there.look({r.path: (state.SUMS, r.size) for r in some})
                _found(st, source.root, here, some, looks, got)
                n += len(some)
                now(f"{n} of {len(files)} read", done=n, of=len(files))
            if files and got["unread"] == len(files):       # it would say nothing, in the place of one that may say something
                raise unread(got)
            should = compared.Compared(there, st, moved.before(p), last, here, files)
            should.look()
            enter(cloud, there)
        except BaseException:
            st.close()
            fresh.unlink(missing_ok=True)
            raise
        # What the user moves now would be written to the old record after it was read
        with index.lock("change"):
            _instead(st, p, fresh, source, here, about, disks, got, files, last, should)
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
            got["failed"].append({"file": r.path, "why": "the cloud has another version of it, which is left alone: rename this one to upload it"})
    with st.at_once():
        st.put(rows)


# ── In the place of the old one ──

def _instead(st, p, fresh, source, here, about, disks, got, files, last, should):
    """The new record in the place of the old one, with what that one knew"""
    with contextlib.closing(st):
        try:
            old = moved.before(p)
            had = moved.remembered(old)
            with st.at_once():
                should.again(old)
                should.as_it_was()
                missing = should.settle(had)
                got["missing"] = should.count
                got["failed"] += missing
                st["listed"] = old and old.listed           # share.py numbers its lists on from there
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


def _listed(rows, last):
    """{path: what the index is to have of it} of the photos that are only in the cloud, where the list is of the same bytes"""
    find = catalog.finder(last)
    return {p: {k: e[k] for k in catalog.ABOUT} for p, r in rows.items() if not r.here and (e := find(r))}
