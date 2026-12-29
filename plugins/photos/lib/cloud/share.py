"""The end of an upload: what other computers need to show the library goes to the cloud beside it: the list of its photos
(catalog.py) and each one's small picture. They are also what a new computer, or one that has lost its cache, has of the photos that
are only there.

Nothing here touches a photo: it writes and deletes only in Photos Cloud's own folder, its catalog-N.json.gz and thumbs/. A small
picture whose photo has gone goes after as long as the photo itself stays in the cloud's trash."""
import contextlib
import os
import sqlite3
import time

import index
import library
import thumbs

from . import Stop, catalog, conf, moved, pictures, progress, remote, state
from .run import DAY, DAYS, FAILING, enter

BATCH = 300


def now():
    return int(time.time())


def photos(db, source, st):
    """(the list by place, [(place, Row)] of the photos in the cloud that nothing here tells of now: gone from here all at once, so
    the upload leaves them there, on a disk that is away, or changed here since)"""
    with st.at_once():
        rows, wants, known = st.rows("verified"), st.wants(), st.known()
    cols = index.COLUMNS[3:]
    here = {os.fsdecode(f): dict(zip(cols, a)) for f, *a in
            db.execute(f"SELECT file, {', '.join(cols)} FROM photos WHERE store = ?", (source.name,))}
    out, rest = {}, []
    # Two may have one place, as one that is only there was moved to where one that has gone from here all at once was
    places = moved.one_each({p: to for p, r in rows.items() if (to := p if r.here else wants.get(p, p)) and library.is_photo(to)}, set())
    for p, place in places.items():
        r = rows[p]
        about = here.get(p) if r.here else known.get(p)
        if about and about["size"] == r.size and (not r.here or about["mtime"] == r.mtime):
            out[place] = catalog.entry(place, r, about)
        else:
            rest.append((place, r))
    return out, sorted(rest, key=lambda x: (x[0], x[1].path))


def before(there, cloud, rest, unread, taken):
    """{place: entry} of those photos, and of the ones at unread, as the last list there has them: a list without them would lose
    the only word of them. taken: the places of others"""
    had = catalog.latest(there, cloud)
    find = catalog.finder(had)
    out = {place: catalog.entry(place, r, e) for place, r in rest if (e := find(r))}
    for p in unread:
        if e := had.get(p):
            place = next((x for x in (e["file"], p) if x not in taken and x not in out), None)
            if place:
                out[place] = catalog.entry(place, state.Row(p, "", 0, e["size"], None, None, *(e.get(k) for k in state.SUMS), 0), e)
    return out


class Share:
    def __init__(self, source, db, there, st, cloud, told, hold):
        self.source, self.db, self.there, self.st, self.cloud = source, db, there, st, cloud
        self.told, self.hold, self.sure = told, hold or (lambda: ""), False
        self.got = {"listed": 0, "pictures": 0, "brought": 0}

    def sent(self):
        return dict(self.st.db.execute("SELECT key, gone FROM thumbs"))

    def mine(self):
        """Before the first change there"""
        if not self.sure:
            enter(self.cloud, self.there, self.st)
            self.sure = True

    def go(self):
        """Without a word to the cloud when it has it all"""
        todo, rest = photos(self.db, self.source, self.st)
        unread = self.st["unread"] or []
        what = catalog.digest([unread, sorted(todo.items()), [(p, r.path, r.size, *(getattr(r, k) for k in state.SUMS)) for p, r in rest]])
        new = self.st["catalog"] != what
        if new and not self.st["catalog"]:      # a new record: what is there from before?
            self.mine()
            self.found()
        if new and (rest or unread):
            self.mine()
            todo = {**before(self.there, self.cloud, rest, unread, todo.keys() | {p for p, _ in rest}), **todo}
        keys = {e["key"]: e["taken"] for e in todo.values()}
        sent, have = self.sent(), thumbs.made(self.source)
        missing = sorted((k for k in keys if k in have and k not in sent), key=lambda k: keys[k], reverse=True)
        lost = [k for k in pictures.wanted(self.db, self.source) if k in sent]
        old = [k for k, gone in sent.items() if k not in keys and gone and now() - gone > DAYS * DAY]
        if not (new or missing or lost or old):
            return self.got
        self.mine()
        if new:
            self.told("the list of the photos")
            n = max([self.st["listed"] or 0, *self.there.catalogs()]) + 1      # one used before is known elsewhere by its number
            self.there.keep_catalog(n, catalog.pack(self.cloud, os.uname().nodename, [todo[p] for p in sorted(todo)]))
            with self.st.at_once():
                self.st["catalog"], self.st["listed"] = what, n
                self.gone(sent, keys)
            self.got["listed"] = len(todo)
        self.send(missing)
        if lost:
            self.got["brought"] = pictures.bring(self.source, self.there, lost, lambda _: index.bump(self.db), self.hold)
        for i in range(0, len(old), BATCH):
            self.there.drop_thumbs(old[i:i + BATCH])
            if not self.there.fault:
                with self.st.at_once():
                    self.st.db.executemany("DELETE FROM thumbs WHERE key = ?", [(k,) for k in old[i:i + BATCH]])
        return self.got

    def gone(self, sent, keys):
        """Since when no photo of the list has each picture"""
        self.st.db.executemany("UPDATE thumbs SET gone = ? WHERE key = ?",
                               [(None if k in keys else now(), k) for k, gone in sent.items() if (k in keys) == bool(gone)])

    def found(self):
        """The pictures that are there already, on record. One that isn't what is here may be half of one"""
        there, folder = self.there.thumbs(), thumbs.folder(self.source, "large")
        half = []
        for k, size in there.items():
            with contextlib.suppress(OSError):
                if os.stat(folder / k).st_size != size:
                    half.append(k)
        for i in range(0, len(half), BATCH):
            self.there.drop_thumbs(half[i:i + BATCH])
        with self.st.at_once():
            self.st.db.executemany("INSERT OR IGNORE INTO thumbs VALUES (?, NULL)", [(k,) for k in there.keys() - set(half)])

    def send(self, keys):
        folder, misses = thumbs.folder(self.source, "large"), 0
        for i in range(0, len(keys), BATCH):
            if why := self.hold():
                raise Stop("held", why)
            self.told(f"{i} of {len(keys)} small pictures uploaded", done=i, of=len(keys))
            sizes = {}
            for k in keys[i:i + BATCH]:
                with contextlib.suppress(OSError):          # the cache was emptied meanwhile
                    sizes[k] = os.stat(folder / k).st_size
            if not sizes:
                continue
            self.there.send_thumbs(folder, sizes)
            fault, full = self.there.fault, self.there.full
            seen = self.there.sizes([f"{remote.THUMBS}/{k}" for k in sizes])
            enter(self.cloud, self.there, self.st)
            came = [k for k, n in sizes.items() if seen.get(f"{remote.THUMBS}/{k}") == n]
            self.there.drop_thumbs([k for k in sizes if k not in came and f"{remote.THUMBS}/{k}" in seen])
            with self.st.at_once():
                self.st.db.executemany("INSERT OR REPLACE INTO thumbs VALUES (?, NULL)", [(k,) for k in came])
            self.got["pictures"] += len(came)
            misses = 0 if came else misses + 1
            if full or misses == FAILING:
                raise Stop("full" if full else "failed", f"{self.there.spec}: {fault or 'the small pictures do not come there'}")


def share(source, db, told=None, hold=None):
    """(what went, the Stop that ended it or None), after an upload that went well"""
    set_up = conf.need(source.root)
    there = remote.Remote(set_up["remote"])
    try:
        index.whole(db, source)
        with contextlib.suppress(OSError, library.LibraryError):    # no reader of pictures here, or no room for them
            thumbs.fill(db, source, wait=0)             # a window at it draws them: they go next time
    except (OSError, sqlite3.OperationalError, library.LibraryError) as e:      # a full disk here
        return None, Stop("failed", str(e))
    try:
        with state.using(set_up["id"]) as st, progress.Now(set_up["id"], "share", told) as now_:
            run = Share(source, db, there, st, set_up["id"], now_, hold)
            try:
                return run.go(), None
            except Stop as e:
                if e.kind != "held":
                    st.failed(e)
                return run.got, e
            except (OSError, library.LibraryError) as e:
                stop = Stop("failed", str(e))
                st.failed(stop)
                return run.got, stop
    except Stop as e:               # another run began in between: the photos have gone all the same
        return None, e
