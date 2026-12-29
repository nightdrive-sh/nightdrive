"""A record made again (rebuild.py) held against what the cloud should have: by the record there was, or, when that is lost or from
before what others may have done there, by the list the last upload left (catalog.py).

A photo is known by its bytes, not by its path: a cloud put back from a snapshot has it where it was then, and another at its place.
One that isn't there, nor here, is on record as such (state wrong), under a name of its own when its place has a file that may be a
whole photo, and the only copy of it: so nothing is ever taken for a damaged one of something else. `photos cloud forget` gives up on
one, and one whose bytes come to the cloud again is let go (plan._back)."""
import contextlib
import time

import library

from . import catalog, local, plan, state

GONE = "it is missing from the cloud, and it isn't on this computer"
DAMAGED = "the cloud's copy isn't what was uploaded, and it isn't on this computer"
OLDER = "the cloud has something else at its place, an older version of it or a damaged one, and it isn't on this computer"
UNSURE = "it wasn't found in the cloud, where some files couldn't be read: rebuild again when they can"
SECOND = "it is missing from the cloud, which has the same photo as {}"


class Compared:
    def __init__(self, there, st, old, last, here, files):
        """old: moved.before(), or None; last: catalog.latest(); files: {path: Row} of all in the cloud, read or not"""
        self.there, self.st, self.last, self.here, self.files = there, st, last, here, files
        self.trashed, self.unknown, self.digests, self.sizes, self.count = set(), set(), {}, {}, 0
        for p, (size, *_) in here.files.items():
            self.sizes.setdefault(size, []).append(p)
        self.again(old)

    def again(self, old):
        """With the old record as it is now"""
        self.old = old if old and state.current(old.run, self.st["run"]) else None
        # In a cloud put back from before, what differs may as well be the version from then, or another photo
        self.back = bool(self.old) and self.old.marked > self.st["run"]

    def expected(self):
        """[(Row, its place in the library)] of the photos that the cloud should have and this computer hasn't at that place"""
        if not self.old:
            return [(state.Row(p, "verified", 0, e["size"], None, None, *(e.get(k) or "" for k in state.SUMS), 0), e["file"])
                    for p, e in self.last.items()]
        out, trashed = [], {a for a, _, trash in self.old.moves if trash}
        for p, r in self.old.rows.items():
            place = self.old.wants.get(p, p)
            # What has gone from Photos' Trash was deleted for good; of the rest that has gone from here that can't be told
            if r.state != "sending" and place is not None and p not in trashed and not (r.here and (p in self.here.files or library.in_trash(p))):
                out.append((r, place))
        return out

    def as_it_was(self):
        """A file in the cloud that couldn't be read now is what the record had, for all one knows, and the first that the next
        verify reads"""
        if self.old and not self.back:
            rows = self.st.rows()
            self.st.put([r._replace(checked=0, here=int(bool(r.here) and self.here.files.get(f) == (r.size, r.mtime, r.ctime))) for f, now in self.files.items()
                         if f not in rows and (r := self.old.rows.get(f)) and r.size == now.size])

    def look(self):
        """What is to be asked of the cloud for this, before the lock on changes is held: checksums of the kind that there is
        something to compare with, as a server that counts another kind now says nothing of the same photo; and what is in its trash"""
        rows, sizes, want = self.st.rows(), {}, {}
        left = [r for r, _ in self.expected() if not (r.path in rows and _same(rows[r.path], r))]
        for r in rows.values():
            sizes.setdefault(r.size, []).append(r)
        for r in left:
            for now in sizes.get(r.size, ()):
                if not _kinds(now) & _kinds(r):
                    want.setdefault(now.path, set()).update(_kinds(r))
        looks = self.there.look({p: (sorted(k), rows[p].size) for p, k in want.items()}) if want else {}
        self.unknown = {p for p, seen in looks.items() if not seen}
        with self.st.at_once():
            self.st.put([rows[p]._replace(**dict([seen])) for p, seen in looks.items() if seen])
        if left and not self.old:
            self.trashed = {f for day in self.there.trash_days() for f in self.there.trash_files(day)}

    def settle(self, had):
        """Within at_once(). had: moved.remembered(), brought to where the photos are now. [{file, why}] of the ones missing"""
        rows, out = self.st.rows(), []
        should = self.expected()
        whole = {r.path for r, _ in should if r.path in rows and _same(rows[r.path], r)}
        at, taken = {}, set()
        for p, r in rows.items():
            if p not in whole and not r.here:
                for k in _kinds(r):
                    at.setdefault((k, getattr(r, k)), []).append(p)
        missing = []
        abouts = {p: a for p, (_, _, a) in had.items()}
        for r, place in should:
            # One that couldn't be read is told of already
            if r.path in whole or r.path in self.unknown or r.path in self.files and r.path not in rows and not self.old:
                continue
            other = next((p for k in _kinds(r) for p in at.get((k, getattr(r, k)), ()) if p not in taken and _same(rows[p], r)), None)
            if other is None:
                missing.append((r, place))
            else:
                taken.add(other)
                # The list is no newer than the cloud, so where it is there is where it was moved to
                had[other] = r, place if self.old else other, abouts.get(r.path)
        find = catalog.finder(self.last)
        known = {(k, getattr(r, k)) for r, _ in should for k in _kinds(r)}
        whole_ = {(k, getattr(r, k)): p for p, r in rows.items() if r.state == "verified" for k in _kinds(r)}
        unread = {r.size for p, r in self.files.items() if p not in rows}
        for r, place in missing:
            if self.is_here(r) or (r.path, r.size) in self.trashed:
                continue
            if second := next((p for k in _kinds(r) if (p := whole_.get((k, getattr(r, k)))) and _same(rows[p], r)), None):
                out.append({"file": place, "why": SECOND.format(second)})
                continue
            p, now, why = r.path, rows.get(r.path), GONE
            if p in self.files and not now or r.size in unread:
                why = UNSURE
            elif now and p not in taken and not now.here:
                why = OLDER if self.back or find(now) else DAMAGED
            if p in self.files and not (now and why == DAMAGED and not any((k, getattr(now, k)) in known for k in _kinds(now))):
                p = plan.spare(p, {*rows, *self.files, *self.here.files}, True, "missing")
            r = r._replace(path=p, here=0, state="wrong", checked=int(time.time()), fetched=None)
            self.st.put([r])
            rows[p], had[p] = r, (r, place, abouts.get(r.path) or abouts.get(place))
            self.count += 1
            out.append({"file": place, "why": why})
        return out

    def is_here(self, r):
        """Whether this computer has these bytes, wherever they are: the next upload sends them"""
        for p in self.sizes.get(r.size, ()) if r.size else ():
            if p not in self.digests:
                self.digests[p] = {}
                with contextlib.suppress(OSError):
                    self.digests[p] = local.digest(self.here.root, p).sums
            if state.same(r, self.digests[p]):
                return True
        return False


def _kinds(row):
    return {k for k in state.SUMS if getattr(row, k)}


def _same(a, b):
    return a.size == b.size and state.same(a, {k: getattr(b, k) for k in state.SUMS})
