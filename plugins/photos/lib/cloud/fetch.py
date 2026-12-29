"""`photos cloud fetch`, and a photo opened whose original is only in the cloud: the original here again, at its place. It comes
beside the library first (aside.py), and goes to its place only once its checksum is the one the photo had when it was here.
Nothing in the cloud is changed, and an upload under way isn't waited for."""
import os
import sqlite3
import time

import index
import library
import moves

from . import Stop, aside, browse, conf, local, remote, state, tell

class Damaged(library.LibraryError):
    """What the cloud has isn't the photo that was sent there, or it has none"""


SPARE = 500 * 10**6     # bytes left free on this computer's disk


def now():
    return int(time.time())


def fetch(source, db, files, told=None):
    """{done: [file], failed: [{file, why}]}. One that is here already is done. told(file, bytes so far, all of them), each at its start too"""
    set_up, bad = conf.need(source.root), 0
    there, got = remote.Remote(set_up["remote"]), {"done": [], "failed": []}
    with state.beside(set_up["id"]) as st:
        for f in files:
            try:
                _one(source, db, there, st, f, told)
                got["done"].append(f)
            except (OSError, library.LibraryError) as e:
                bad += isinstance(e, Damaged)
                got["failed"].append({"file": f, "why": getattr(e, "strerror", None) or str(e)})
    tell.mismatch(set_up["remote"], {"mismatched": bad, "lost": bad})
    return got


def brought(source, db, files, told=None):
    """fetch(), or on a computer that only looks at the cloud browse.fetch, whose originals are at paths of their own"""
    if conf.reads(source.root):
        return browse.fetch(source, files, told)
    return {**fetch(source, db, files, told), "paths": {}}


def only_there(source):
    """All that are only in the cloud; Stop when they wouldn't fit here"""
    with state.beside(conf.need(source.root)["id"]) as st:
        with st.at_once():
            rows, wants = [r for r in st.rows().values() if not r.here], st.wants()
    rows = [r._replace(path=to) for r in rows if (to := wants.get(r.path, r.path))]
    size, room = sum(r.size for r in rows), aside.room(source.root)
    if room < size + SPARE:
        raise Stop("full", f"They are {size / 1e9:.1f} GB, and this computer's disk has {room / 1e9:.1f} GB free.")
    return [r.path for r in rows]


def _here(source, st, path):
    """Whether it is here now, and then free.py lets it be for a while: it is about to be looked at. Another file at the place of
    one that is only in the cloud isn't it"""
    place = os.path.join(source.root, path)
    with index.lock("change"):      # free.py has it at its place or away, not between them
        if os.path.isdir(place):
            raise library.LibraryError("it is a folder")
        if not os.path.lexists(place):
            return False
        if row := st.find(path):
            _same(source, row, path)
        # An original that never left isn't one of the fetched, which go first
        st.db.execute("UPDATE photos SET sent = ?1, fetched = CASE WHEN fetched IS NOT NULL THEN ?1 END WHERE path = ?2",
                      (now(), os.fsencode(path)))
        return True


def _same(source, row, path):
    if not state.same(row, local.digest(source.root, path).sums):
        raise library.LibraryError("another file has its place here: move that first")


def _where(there, st, row):
    """Its path in the cloud now: a run that was cut short may have moved it before the record knew"""
    to = next((b for a, b, _ in st.moves() if a == row.path), None)
    return to if to and row.path not in there.sizes([row.path, to]) else row.path


def _moving(st, row, path):
    """Whether an upload has moved the photo in the cloud meanwhile, or is at it: that it isn't at its path says nothing then"""
    now_ = st.at(path)
    return not now_ or now_.path != row.path or any(a == row.path for a, _, _ in st.moves())


def _one(source, db, there, st, path, told):
    """path: its place in the library, which isn't the cloud's when it has been moved since (moved.py)"""
    if _here(source, st, path):
        return
    row = st.at(path)
    if not row or row.state == "sending":
        raise library.LibraryError("it is neither on this computer nor in the cloud")
    _on_disk(source, st, path)
    if aside.room(source.root) < row.size + SPARE:
        raise library.LibraryError("there is no room for it on this computer's disk")
    if told:
        told(path, 0, row.size)
    at = _where(there, st, row)
    fd, part = aside.part(source.root)
    whole = os.path.join(source.root, part)
    try:
        with os.fdopen(fd, "wb") as f:
            there.fetch(at, f, row.size, told and (lambda n: told(path, n, row.size)))
        sums = local.digest(source.root, part).sums
        if os.stat(whole).st_size != row.size or not state.same(row, sums):
            if there.fault and "not found" not in there.fault:
                raise library.LibraryError(f"it couldn't be downloaded: {there.fault}")
            if _moving(st, row, path):
                raise library.LibraryError("it is being moved in the cloud: try again in a moment")
            # A stream cut short looks the same, so the cloud is asked what it has: one that is damaged or missing is then on
            # record as such
            from . import check             # which imports this
            seen = {"checked": 0, "bytes": 0, "mismatched": 0, "lost": 0, "unread": 0, "failed": []}
            check.look_back(st["id"], there, st, [row], seen)
            if seen["mismatched"]:
                raise (Damaged if row.state == "verified" else library.LibraryError)(
                    "the cloud doesn't have it any more" if there.fault else "what the cloud has isn't the photo that was uploaded there")
            raise library.LibraryError("it couldn't be downloaded whole: try again")
        _dress(whole, row.mtime if row.mtime is not None else there.dated(at))
        _put(source, db, st, row, path, sums, whole)
    finally:
        if os.path.lexists(whole):
            os.unlink(whole)


def _on_disk(source, st, path):
    if local.off_disk(source.root, path, st):
        raise library.LibraryError("the disk it was on isn't mounted")


def _dress(whole, mtime):
    """With the photo's own time, which dates one without EXIF, and on the disk"""
    os.chmod(whole, 0o666 & ~moves.umask())
    if mtime is not None:
        os.utime(whole, ns=(time.time_ns(), mtime))
    with open(whole, "rb") as f:
        os.fsync(f.fileno())


def _put(source, db, st, row, path, sums, whole):
    place = os.path.join(source.root, path)
    with index.lock("change"):
        _on_disk(source, st, path)          # still: a big one takes a while
        if not row.here and not os.path.lexists(place) and not ((now_ := st.find(path)) and state.same(now_, sums)):
            raise library.LibraryError("it was moved or deleted while it came")
        if library.in_trash(path):
            library.trash_ok(source.root)
        was = local.stat(os.stat(whole))
        os.makedirs(os.path.dirname(place), exist_ok=True)
        try:
            moves.exact(whole, place)
        except FileExistsError:     # fetched by another at the same time, or put there
            return _same(source, row, path)
        # What a program writes to it from here on isn't what was fetched, though the record is made only after this: then the
        # record has a time that the file hasn't, and the next upload reads it
        found = local.stat(os.stat(place))
        found = found if found[:2] == was[:2] else (*was[:2], 0)
        # On the disk before the record says so: after a power cut, one on record as here and not found would be a photo
        # deleted, and go to the cloud's trash
        folder = place
        while folder != source.root:
            moves.named(folder)
            folder = os.path.dirname(folder)
        with st.at_once():
            # At another path in the cloud than the file's here when it has been moved: the next upload sees a move
            if (now_ := st.at(path)) and state.same(now_, sums):
                st.put([now_._replace(here=1, size=found[0], mtime=found[1], ctime=found[2], fetched=now(),
                                      **{k: sums[k] for k in state.SUMS})])
                st.came([now_.path])
        try:
            index.came(db, source, path, *found[:2])
        except sqlite3.Error:       # the next scan reads it
            pass
