"""What has been fetched, an SQLite file in ~/.local/state/nightdrive/photos: not in the cache, as it can't be made again. Without it a photo
deleted or moved here would look new, so a ledger that is missing or broken stops the fetch.

files     each file of a photo that is here, or was: the library it is in and its id there, which file (names.py's parts), iCloud's checksum
          of it, and the place it had then. how: fetched; here, cloud or trash, where it was found already; dated, one found by its name and
          time, whose bytes have changed (an edit's by its size or its picture too); same, one that another photo has. An edit has another checksum, so it is a new file
failed    photos that couldn't be fetched, and since when
zones     whole: when a library was last gone through to its end"""
import contextlib
import hashlib
import json
import os
import sqlite3

from cloud import conf as states

from . import Stop, clock

VERSION = 1
TABLES = """
CREATE TABLE files (zone TEXT, id TEXT, part TEXT, sum TEXT, size INTEGER NOT NULL, path BLOB, how TEXT NOT NULL, at INTEGER NOT NULL,
  PRIMARY KEY (zone, id, part, sum)) WITHOUT ROWID;
CREATE INDEX files_sum ON files (sum, size);
CREATE INDEX files_path ON files (path);
CREATE TABLE failed (zone TEXT, id TEXT, name TEXT NOT NULL, added INTEGER NOT NULL, why TEXT NOT NULL, since INTEGER NOT NULL, tries INTEGER NOT NULL,
  PRIMARY KEY (zone, id)) WITHOUT ROWID;
CREATE TABLE zones (zone TEXT PRIMARY KEY, whole INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
"""


def path(root):
    return states.states() / f"icloud-{hashlib.md5(os.fsencode(root), usedforsecurity=False).hexdigest()[:8]}.db"


class Ledger:
    def __init__(self, db):
        self.db = db

    # ── Files ──

    def has(self, zone, photo, part, r):
        return self.db.execute("SELECT 1 FROM files WHERE zone = ? AND id = ? AND part = ? AND sum = ?", (zone, photo, part, r["sum"])).fetchone() is not None

    def same(self, r):
        """The place of the same file under another id, as (path,): a photo moved to the Shared Library has a new one, and a duplicate its own"""
        return self.db.execute("SELECT path FROM files WHERE sum = ? AND size = ? AND sum != '' LIMIT 1", (r["sum"], r["size"])).fetchone()

    def knows(self, place):
        return self.db.execute("SELECT 1 FROM files WHERE path = ? LIMIT 1", (os.fsencode(place),)).fetchone() is not None

    def place(self, zone, photo):
        """Where the photo's original was put or found, as a path in the library; None when it isn't known"""
        got = self.db.execute("SELECT path FROM files WHERE zone = ? AND id = ? AND part = 'original' ORDER BY at DESC LIMIT 1", (zone, photo)).fetchone()
        return os.fsdecode(got[0]) if got and got[0] is not None else None

    def times(self, zone, photo, part):
        """How many versions of a part have come: a photo edited twice has two"""
        return self.db.execute("SELECT count(*) FROM files WHERE zone = ? AND id = ? AND part = ?", (zone, photo, part)).fetchone()[0]

    def put(self, zone, photo, part, r, place, how):
        if place is not None:       # one that was there before has gone, and its place to this: what is done to it later isn't to land beside this one
            self.db.execute("UPDATE files SET path = NULL WHERE path = ? AND (zone != ? OR id != ?) AND (sum != ? OR sum = '')",
                            (os.fsencode(place), zone, photo, r["sum"]))
        self.db.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (zone, photo, part, r["sum"], r["size"], None if place is None else os.fsencode(place), how, clock.now()))

    # ── Photos that didn't come ──

    def fail(self, zone, photo, name, added, why):
        self.db.execute("INSERT INTO failed VALUES (?1, ?2, ?3, ?4, ?5, ?6, 1) ON CONFLICT DO UPDATE SET name = ?3, why = ?5, tries = tries + 1",
                        (zone, photo, name, added, why, clock.now()))

    def settled(self, zone, photo):
        self.db.execute("DELETE FROM failed WHERE zone = ? AND id = ?", (zone, photo))

    def gone(self, zone, first, since, seen):
        """Those that iCloud no longer has, when the library has been gone through down to first (ms): deleted there, or moved to another.
        Nor are those from before since wanted any more"""
        self.db.execute("DELETE FROM failed WHERE added < ?", (since,))
        for (photo,) in self.db.execute("SELECT id FROM failed WHERE zone = ? AND added >= ?", (zone, first)).fetchall():
            if (zone, photo) not in seen:
                self.settled(zone, photo)

    def libraries(self, zones):
        """The libraries there are now: of one the user has left nothing fails any more"""
        self.db.execute(f"DELETE FROM failed WHERE zone NOT IN ({','.join('?' * len(zones))})", zones)

    def failed(self):
        return [{"file": n, "why": w, "since": s, "tries": t} for n, w, s, t in
                self.db.execute("SELECT name, why, since, tries FROM failed ORDER BY since, name")]

    # ── Libraries ──

    def whole(self, zone, at=None):
        """When the library was last gone through to its end, s; 0 for never. at: now it was"""
        if at is not None:
            self.db.execute("INSERT OR REPLACE INTO zones VALUES (?, ?)", (zone, at))
        got = self.db.execute("SELECT whole FROM zones WHERE zone = ?", (zone,)).fetchone()
        return got[0] if got else 0

    def again(self):
        """Every library is gone through to its end next time: more of it is wanted than before"""
        self.db.execute("DELETE FROM zones")

    def count(self):
        """How many photos have been fetched, those that were here already apart"""
        return self.db.execute("SELECT count(DISTINCT zone || '/' || id) FROM files WHERE how = 'fetched'").fetchone()[0]

    # ── Single values: mounts, the library's folders that are other disks' ("" the library itself); clear, when they were last all there;
    # account, a hash of whose libraries these are ──

    def __getitem__(self, key):
        got = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return json.loads(got[0]) if got else None

    def __setitem__(self, key, what):
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, json.dumps(what)))


def _make(db):
    db.execute("BEGIN IMMEDIATE")
    for statement in filter(str.strip, TABLES.split(";")):
        db.execute(statement)
    db.execute(f"PRAGMA user_version={VERSION}")
    db.execute("COMMIT")


def make(root):
    """A new ledger, unless there is one; whether it was made"""
    p = path(root)
    if p.exists():
        with using(root):       # one that can't be read isn't made anew by itself: it says so
            return False
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Whole or not there at all: one with no tables would say that nothing has been fetched
    part = p.with_name(f".{p.name}-{os.getpid()}")
    with contextlib.suppress(FileNotFoundError):
        part.unlink()
    os.close(os.open(part, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    with contextlib.closing(sqlite3.connect(part, isolation_level=None)) as db:
        _make(db)
    os.rename(part, p)
    return True


@contextlib.contextmanager
def using(root):
    """The ledger; its own errors as Stop, as photos.py would take a broken database for its index"""
    p = path(root)
    if not p.exists():
        raise Stop("state", f"The record of what has been downloaded from iCloud is missing ({p}). photos icloud setup --since DATE begins a new "
                            "one: photos from that day on that you have deleted here come again.")
    db = None
    try:
        db = sqlite3.connect(f"{p.absolute().as_uri()}?mode=rw", uri=True, timeout=20, isolation_level=None)
        if db.execute("PRAGMA user_version").fetchone()[0] != VERSION:
            raise Stop("state", f"The record of what has been downloaded from iCloud is another version's ({p}).")
        db.execute("PRAGMA synchronous=FULL")
        yield Ledger(db)
    except sqlite3.Error as e:
        raise Stop("state", f"The record of what has been downloaded from iCloud can't be used ({p}): {e}") from None
    finally:
        if db:
            db.close()


@contextlib.contextmanager
def none():
    """An empty one in memory, for a look before anything is set up"""
    with contextlib.closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
        _make(db)
        yield Ledger(db)
