"""Photos whose originals are only in the cloud, moved to another folder, to Photos' Trash and back, or deleted for good, without
fetching them. It is done in the record alone (state.py's wants), under Photos' own lock for changes, so it takes no network and
waits for no upload. The library has the photo at its new place at once, and the next upload moves it in the cloud as it does
one that is here (plan.py, run.py): never over another, read back after, and a deleted one to the cloud's trash for 30 days."""
import collections
import contextlib
import os
import sqlite3

import library
import trash

from . import Stop, aside, conf, local, state


@contextlib.contextmanager
def _said():
    """The record's own errors as ones to be told of: a photo that can't be moved doesn't stop the rest"""
    try:
        yield
    except sqlite3.Error as e:
        raise Stop("state", f"The record of what the cloud has can't be written: {e}") from None


class Moved:
    """The record for one change in the library, opened only once a photo needs it"""

    def __init__(self, source):
        self.root, self.st, self.no = source.root, None, False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.st:
            self.st.close()

    def record(self):
        if not self.st:
            st = state.State.open(conf.need(self.root)["id"])
            why = f"its cloud has the library that was at {st['root']}" if st["root"] != self.root else \
                "the library's own disk isn't mounted" if local.off_disk(self.root, library.HIDDEN, st) else ""
            if why:
                st.close()
                raise library.LibraryError(why)
            self.st = st
        return self.st

    def row(self, file):
        """The Row of the photo that the library has at file"""
        with _said():
            row = self.record().find(file)
        if not row:
            raise FileNotFoundError(file)
        if os.path.lexists(aside.place(self.root, file)):       # free.py may put it back yet
            raise library.LibraryError("it is leaving this computer just now: try again in a moment")
        return row

    def able(self):
        """The record, for what is asked of it about photos that are here: None without a cloud, or when it can't be read, which
        doesn't keep those from being moved"""
        if not self.st and not self.no:
            try:
                self.no = not (conf.get(self.root) and self.record())
            except library.LibraryError:
                self.no = True
        return self.st

    def has(self, file):
        """Whether a photo that is only in the cloud has this place, which the index may not know yet"""
        with _said():
            return bool(self.able()) and self.st.find(file) is not None

    def mounted(self, folder):
        """LibraryError for a folder whose disk is away: a photo put there would be under the disk once it is back, and which
        names it has can't be told"""
        with _said():
            if self.able() and local.off_disk(self.root, folder, self.st):
                raise library.LibraryError("the disk of that folder isn't mounted")

    def here(self, file):
        """A file that is about to be moved is a photo of which the record says that it isn't here, as a fetch or free.py was killed:
        it learns that now, or the photo would be left in its old place too, as one only in the cloud"""
        with _said():
            if not self.able() or not (row := self.st.find(file)) or row.state != "verified":
                return
            now = local.digest(self.root, file)
            if state.same(row, now.sums):
                with self.st.at_once():
                    if row := self.st.find(file):
                        size, mtime, ctime = now.stat
                        self.st.put([row._replace(here=1, size=size, mtime=mtime, ctime=ctime, **{k: now.sums[k] for k in state.SUMS})])
                        self.st.came([row.path])

    def put(self, file, place):
        """The photo at file is at place from now on, or deleted for good with None; on the disk when this returns. Its Row is
        looked up again: an upload may have moved it in the cloud since, which this lock doesn't keep it from"""
        with _said(), self.st.at_once():
            row = self.st.find(file)
            if not row:
                raise FileNotFoundError(file)
            if place and (other := self.st.find(place)) and other.path != row.path:
                raise library.LibraryError("another photo has just taken that name: try again")
            self.st.want(row.path, place)

    def trashed(self):
        """{name: bytes} of those in Photos' Trash; None when that can't be told"""
        try:
            if not conf.get(self.root):
                return {}
            if conf.reads(self.root):       # it may have written the cloud, and may again: the infos of its Trash stay
                return None
            st = self.record()
            with _said(), st.at_once():
                rows, wants = st.rows(), st.wants()
        except library.LibraryError:
            return None
        places = {wants.get(p, p): r.size for p, r in rows.items() if not r.here}
        return {os.path.basename(p): n for p, n in places.items() if p and library.under(p, library.TRASH)}


# ── A record made again (rebuild.py) ──

Before = collections.namedtuple("Before", ("run", "rows", "wants", "known", "moves", "listed", "marked"))


def before(file):
    """The record that is made again, as far as it goes; None when it can't be read"""
    try:
        with contextlib.closing(sqlite3.connect(f"{file.absolute().as_uri()}?mode=rw", uri=True, timeout=20)) as db:
            st = state.State(db)
            return Before(st["run"], st.rows(), st.wants(), st.known(), st.moves(), st["listed"], st["marked"] or 0)
    except (sqlite3.Error, ValueError):
        return None


def remembered(old):
    """{path in the cloud: (Row, its place in the library, what the index knew of it)} of the photos that weren't here, by before()"""
    if not old:
        return {}
    out = {p: (r, old.wants.get(p, p), old.known.get(p)) for p, r in old.rows.items() if not r.here}
    for a, b, to_trash in old.moves:        # a run was cut short: the photo may be at either end
        if a in out and not to_trash:
            out.setdefault(b, out[a])
    return out


def carry(st, had, root, here, about, listed):
    """What had (remembered()) knew, to the new record, for the photos that are the same in the cloud: where the user had put them,
    and what the index is to have of them, which about(path) may know too, and listed ({path: about}), by the list in the cloud. The old record may be an old one, so it can't have
    anything deleted: a photo that was is where it was before that"""
    away = {p: r for p, r in st.rows().items() if not r.here}
    had = {p: h for p, h in had.items() if p in away and state.same(h[0], {k: getattr(away[p], k) for k in state.SUMS})}
    places = one_each({p: had[p][1] if p in had and had[p][1] and _told(root, had[p][1]) else p for p in away},
                     {*here.files, *(p for p, r in st.rows().items() if r.here)})
    known = {}
    with st.at_once():
        for p, to in places.items():
            if to != p:
                st.want(p, to)
            knew = p in had and had[p][2] or listed.get(p) or about(to) or about(p)      # the index knows it by its place alone
            if knew and knew["size"] == away[p].size:
                known[p] = knew
        st.away(known)
    return known


def one_each(places, taken):
    """{path: place} with each place one photo's: one whose place is another's is at its own path, which may take it from the next"""
    while True:
        used, back = taken | {p for p, to in places.items() if to == p}, []
        for p, to in places.items():
            if to != p:
                if to in used:
                    back.append(p)
                used.add(to)
        if not back:
            return places
        places = {p: p if p in back else to for p, to in places.items()}


def _told(root, place):
    """In the Trash only by its info there, which goes when a photo is restored: the clean-up would count its days anew"""
    return not library.in_trash(place) or trash.read(root, os.path.basename(place), any_size=True) is not None
