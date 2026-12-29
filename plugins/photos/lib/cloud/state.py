"""The record of what the cloud has: an SQLite file in ~/.local/state/nightdrive/photos, not in the cache, as it can't just be
made again: without it a photo gone from this machine and one that is only in the cloud look the same. So a record that is
missing or broken stops everything, until `photos cloud rebuild` has read the cloud (rebuild.py).

A row of photos is a file in the cloud, by its path:
  state   sending: a copy was begun and isn't checked yet; verified: read back, the same as here; wrong: read back, and it
          isn't what it was
  here    0 for one that this machine doesn't have: that it isn't here says nothing then
  sent    when it was first read back whole or moved there, which may not be on the remote's own disk yet, or asked for
          here: for a day from then it isn't removed (free.py)
  fetched when one that wasn't here was fetched or last asked for (fetch.py); such a copy goes first when room is needed
  size, mtime, ctime   the file here when its checksums were counted; ctime tells a change that kept the other two
away has what the index knew of each photo that isn't here (away.py), which it can't read again.
wants has where the user has put such a photo in the library since (moved.py), when that isn't its path: the cloud follows at the
next upload, and its row has the path there until then. NULL: deleted for good, so it goes to the cloud's trash. One that is here
has none, as its file says where it is.
moves holds each move in the cloud from before it until it is known how it went; trash, how long each day of the cloud's
trash has been there by this record's own count (run.Run.purge). thumbs has the small pictures that are there (share.py), gone since
when no photo there has one of them."""
import collections
import contextlib
import fcntl
import json
import os
import sqlite3
import time

from . import Stop, conf

VERSION = 4
SUMS = ("sha256", "sha1", "md5")
COLUMNS = ("path", "state", "here", "size", "mtime", "ctime", *SUMS, "checked", "fetched", "sent")
Row = collections.namedtuple("Row", COLUMNS, defaults=(None, None))

TABLES = """
CREATE TABLE photos (path BLOB PRIMARY KEY, state TEXT NOT NULL, here INTEGER NOT NULL, size INTEGER NOT NULL, mtime INTEGER,
  ctime INTEGER, sha256 TEXT, sha1 TEXT, md5 TEXT, checked INTEGER, fetched INTEGER, sent INTEGER) WITHOUT ROWID;
CREATE TABLE away (path BLOB PRIMARY KEY, about TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE wants (path BLOB PRIMARY KEY, place BLOB UNIQUE) WITHOUT ROWID;
CREATE TABLE moves (src BLOB PRIMARY KEY, dst BLOB NOT NULL, trash INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE problems (path BLOB PRIMARY KEY, why TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE mounts (folder BLOB PRIMARY KEY) WITHOUT ROWID;
CREATE TABLE trash (day TEXT PRIMARY KEY, age INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE thumbs (key TEXT PRIMARY KEY, gone INTEGER) WITHOUT ROWID;
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
"""
GLANCE = 0.3            # s a run waits for its lock, which running() holds for a moment
OUTDATED = -1           # as run: another computer has written the cloud since, or may have
OLD = "Another computer has written the cloud since this record of it"
OLDER = -2              # the cloud is an older copy: the record knows all that was done in it, and more
OLDER_COPY = "The cloud is an older copy than this computer has written, as one put back from a snapshot is, so photos uploaded since may not be there"
REBUILD = "photos cloud rebuild makes it again from the cloud, and changes nothing there"


class Broken(Stop):
    """A record that is missing, or that only rebuild can read something of"""


def old(run):
    """Why a record with this as its run is only for rebuild to read; "" when it isn't"""
    return {OUTDATED: OLD, OLDER: OLDER_COPY}.get(run, "")


def current(run, last):
    """Whether a record with this as its run has all that was done in the cloud, whose last run is last"""
    return run == OLDER or run != OUTDATED and run >= last


def path(cloud):
    return conf.states() / f"cloud-{cloud}.db"


@contextlib.contextmanager
def locked(cloud):
    """One run at a time, in the record's own folder: a cache emptied meanwhile would take the lock with it"""
    conf.states().mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(conf.states() / f"cloud-{cloud}.lock", "a") as f:
        end = time.monotonic() + GLANCE
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() > end:
                    raise Stop("busy", "Photos Cloud is at work already.") from None
                time.sleep(0.02)
        yield


def running(cloud):
    """Asked by the window every now and then: a shared lock, so two that ask don't take each other for a run"""
    try:
        with open(conf.states() / f"cloud-{cloud}.lock") as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
    except FileNotFoundError:
        return False
    except BlockingIOError:
        return True


def same(row, sums):
    """Whether two photos' checksums, a Row and {kind: hex}, are of the same bytes: every kind both have, and at least one"""
    both = [(getattr(row, k), sums[k]) for k in SUMS if getattr(row, k) and sums.get(k)]
    return bool(both) and all(a == b for a, b in both)


class State:
    def __init__(self, db):
        self.db = db

    # ── Opening ──

    @classmethod
    def make(cls, file, cloud, root, run=0):
        """A new record at file, where there is none"""
        file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.close(os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        st = cls(sqlite3.connect(file, isolation_level=None))
        st.db.execute("PRAGMA synchronous=FULL")
        with st.at_once():
            for statement in filter(str.strip, TABLES.split(";")):
                st.db.execute(statement)
            st["id"], st["root"], st["run"], st["marked"] = cloud, root, run, run
            st.db.execute(f"PRAGMA user_version={VERSION}")
        return st

    @classmethod
    def open(cls, cloud):
        p = path(cloud)
        if not p.exists():
            raise Broken("state", f"The record of what the cloud has is missing ({p}); {REBUILD}.")
        broken = Broken("state", f"The record of what the cloud has can't be read ({p}); {REBUILD}.")
        db = None
        try:
            # rw: never made here, as an empty one would say that the cloud has nothing
            db = sqlite3.connect(f"{p.absolute().as_uri()}?mode=rw", uri=True, timeout=20, isolation_level=None)
            if db.execute("PRAGMA user_version").fetchone()[0] != VERSION or \
                    db.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                raise broken
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")       # on the disk before the cloud is touched
            st = cls(db)
            if st["id"] != cloud:
                raise broken
            return st
        except (sqlite3.Error, Stop) as e:
            if db:
                db.close()
            if type(e) in (sqlite3.DatabaseError, Broken):
                raise broken from None
            raise Stop("state", f"The record of what the cloud has can't be opened now: {e}") from None

    def close(self):
        self.db.close()

    @contextlib.contextmanager
    def at_once(self):
        """All of it or nothing"""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            with contextlib.suppress(sqlite3.Error):    # a full disk has rolled it back already
                self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    # ── Single values: id, root, run, uploaded, verified, purged, aged, day, error, held (how many; held_key and held_paths:
    # which), marked: the last run whose number was seen in the cloud, listed: the number of
    # the last list sent there, away, catalog, unread: the files there that rebuild couldn't read ──

    def __getitem__(self, key):
        got = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return json.loads(got[0]) if got else None

    def __setitem__(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, json.dumps(value)))

    def failed(self, stop):
        """Why the last run stopped, and since when they have"""
        since = (self["error"] or {}).get("since") or int(time.time())
        self["error"] = {"kind": stop.kind, "text": str(stop), "since": since, "host": stop.host}

    # ── Photos ──

    def rows(self, state=None):
        """{path: Row}"""
        where, args = ("WHERE state = ?", (state,)) if state else ("", ())
        got = self.db.execute(f"SELECT {', '.join(COLUMNS)} FROM photos {where}", args)
        return {p: Row(p, *r[1:]) for r in got if (p := os.fsdecode(r[0])) is not None}

    def row(self, path):
        got = self.db.execute(f"SELECT {', '.join(COLUMNS)} FROM photos WHERE path = ?", (os.fsencode(path),)).fetchone()
        return got and Row(path, *got[1:])

    def put(self, rows):
        self.db.executemany(f"INSERT OR REPLACE INTO photos VALUES ({', '.join('?' * len(COLUMNS))})",
                            [(os.fsencode(r.path), *r[1:]) for r in rows])

    def drop(self, paths):
        for table in ("photos", "away", "wants"):
            self.db.executemany(f"DELETE FROM {table} WHERE path = ?", [(os.fsencode(p),) for p in paths])

    def away(self, now=None):
        """{its place in the library: what the index knew of it} of the photos that aren't here; now: more of them"""
        if now is not None:
            self.db.executemany("INSERT OR REPLACE INTO away VALUES (?, ?)",
                                [(os.fsencode(p), json.dumps(a)) for p, a in now.items()])
            self["away"] = time.time_ns()
        return {os.fsdecode(p): json.loads(a) for p, a in self.db.execute(
            "SELECT CASE WHEN w.path IS NULL THEN a.path ELSE w.place END AS at, about FROM away a JOIN photos p USING (path) "
            "LEFT JOIN wants w USING (path) WHERE here = 0 AND at IS NOT NULL ORDER BY w.path IS NOT NULL")}     # as find()

    def known(self):
        """away() by the paths in the cloud, the deleted ones too"""
        return {os.fsdecode(p): json.loads(a) for p, a in self.db.execute("SELECT path, about FROM away")}

    def unseen(self):
        """How many aren't here that nothing is known of, or that no timeline shows: videos and raw files"""
        return self.db.execute("SELECT count(*) FROM photos p WHERE here = 0 AND NOT EXISTS (SELECT 1 FROM away WHERE path = p.path) "
                               "AND NOT EXISTS (SELECT 1 FROM wants WHERE path = p.path AND place IS NULL)").fetchone()[0]

    def came(self, paths):
        """Photos that are here again"""
        for table in ("away", "wants"):
            self.db.executemany(f"DELETE FROM {table} WHERE path = ?", [(os.fsencode(p),) for p in paths])
        self["away"] = time.time_ns()

    # ── Where the library has a photo that isn't here ──

    def wants(self):
        """{path in the cloud: its place in the library, None once deleted}, where the two differ"""
        return {os.fsdecode(a): b and os.fsdecode(b) for a, b in self.db.execute("SELECT path, place FROM wants")}

    def want(self, path, place):
        """The library has the photo at place from now on; within at_once(), as it is more than one change"""
        self._want(path, place)
        self["away"] = time.time_ns()

    def _want(self, path, place):
        self.db.execute("DELETE FROM wants WHERE path = ?", (os.fsencode(path),))
        if place != path:
            self.db.execute("INSERT INTO wants VALUES (?, ?)", (os.fsencode(path), place and os.fsencode(place)))

    def place(self, path):
        """Where the library has the photo at path in the cloud; None once deleted"""
        got = self.db.execute("SELECT place FROM wants WHERE path = ?", (os.fsencode(path),)).fetchone()
        return path if not got else got[0] and os.fsdecode(got[0])

    def find(self, place):
        """The Row of the photo that the library has at place and that isn't here; None when there is none"""
        # One statement, as an upload may move the photo's row between two
        at, columns = os.fsencode(place), ", ".join(COLUMNS)
        got = self.db.execute(f"SELECT {columns} FROM wants JOIN photos USING (path) WHERE place = ?1 AND here = 0 UNION ALL "
                              f"SELECT {columns} FROM photos WHERE path = ?1 AND here = 0 AND NOT EXISTS (SELECT 1 FROM wants WHERE path = ?1)",
                              (at,)).fetchone()
        return got and Row(os.fsdecode(got[0]), *got[1:])

    def at(self, place):
        """find(), or the Row of the one that is here, or was when it was last looked at"""
        return self.find(place) or ((row := self.row(place)) and row.here and row or None)

    def arrived(self, was, row):
        """A photo that isn't here has moved in the cloud, from was to row.path; within at_once(). The library has it where it
        had, which the user may have changed while it moved"""
        place = self.place(was)
        self.db.execute("UPDATE OR REPLACE away SET path = ? WHERE path = ?", (os.fsencode(row.path), os.fsencode(was)))
        self.drop([was])
        self.put([row])
        self._want(row.path, place)

    # ── Moves under way ──

    def moves(self):
        """[(from, to, whether to the trash)]"""
        return [(os.fsdecode(a), os.fsdecode(b), bool(t)) for a, b, t in self.db.execute("SELECT src, dst, trash FROM moves")]

    def begin(self, pairs, trash):
        with self.at_once():
            self.db.executemany("INSERT INTO moves VALUES (?, ?, ?)",
                                [(os.fsencode(a), os.fsencode(b), trash) for a, b in pairs])

    def settled(self, src):
        self.db.execute("DELETE FROM moves WHERE src = ?", (os.fsencode(src),))

    # ── The rest ──

    def problems(self, now=None):
        """{path: why it isn't in the cloud as it is here}; now: the new ones in their place"""
        if now is not None:
            with self.at_once():
                self.db.execute("DELETE FROM problems")
                self.db.executemany("INSERT INTO problems VALUES (?, ?)", [(os.fsencode(p), w) for p, w in now.items()])
        return {os.fsdecode(p): w for p, w in self.db.execute("SELECT path, why FROM problems ORDER BY path")}

    @staticmethod
    def mounts_of(file):
        """mounts() of a record that may be broken or of another version; None when it can't tell"""
        try:
            with contextlib.closing(sqlite3.connect(f"{file.absolute().as_uri()}?mode=rw", uri=True, timeout=20)) as db:
                return State(db).mounts()
        except (sqlite3.Error, ValueError):
            return None

    def forget_mount(self, folder):
        """Whether there was one"""
        return bool(self.db.execute("DELETE FROM mounts WHERE folder = ?", (os.fsencode(folder),)).rowcount)

    def mounts(self, now=None):
        """The library's folders that have been another disk's; now: those that are, added"""
        if now:
            self.db.executemany("INSERT OR IGNORE INTO mounts VALUES (?)", [(os.fsencode(f),) for f in now])
        return [os.fsdecode(f) for (f,) in self.db.execute("SELECT folder FROM mounts")]


@contextlib.contextmanager
def using(cloud):
    """The record, its lock held"""
    with locked(cloud), beside(cloud) as st:
        yield st


@contextlib.contextmanager
def beside(cloud):
    """The record without its lock, as an upload may take days: for what changes only a photo that isn't here. Its own errors
    stop the run (a full disk here): photos.py would take a broken database for its index"""
    st = State.open(cloud)
    try:
        yield st
    except sqlite3.Error as e:
        raise Stop("state", f"The record of what the cloud has can't be written: {e}") from None
    finally:
        st.close()
