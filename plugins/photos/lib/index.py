"""The library's index: a row for each photo in an SQLite file in the cache, brought up to date from a source's walk
(library.py). Only the files that are new or changed by size or time are read, so a rescan costs a stat a file.

A row says where its original is (store): a scan of the disk drops only the disk's own rows that have gone, and those whose
original is only in the cloud (ELSEWHERE) stay in the timeline, as the cloud's record has them (_elsewhere). Paths are kept as bytes, as a file's name needn't be UTF-8."""
import contextlib
import fcntl
import os
import sqlite3
import time

import library
import meta

VERSION = 1             # raised with the tables or with what meta reads: the index is made again
BATCH = 200             # photos written at a time, so a window open meanwhile fills as they come
STEP = 1.5              # s of reading in one scan of whole()
ELSEWHERE = "cloud"
KEEP_GONE = 45 * 86400  # s a thumbnail outlives its photo, which may come back (moved out and in again)

TABLES = """
CREATE TABLE photos (file BLOB PRIMARY KEY, folder BLOB, store TEXT, size INTEGER, mtime INTEGER, key TEXT,
  taken TEXT, dated TEXT, width INTEGER, height INTEGER, turn INTEGER, camera TEXT, broken INTEGER) WITHOUT ROWID;
CREATE INDEX photos_taken ON photos (taken);
CREATE INDEX photos_key ON photos (key);
CREATE TABLE dirs (folder BLOB PRIMARY KEY) WITHOUT ROWID;
CREATE TABLE gone (key TEXT PRIMARY KEY, since INTEGER) WITHOUT ROWID;
CREATE TABLE stamp (n INTEGER);
"""
COLUMNS = ("file", "folder", "store", "size", "mtime", "key", "taken", "dated", "width", "height", "turn", "camera",
           "broken")


def connect(source):
    """The index's connection, its tables made if need be"""
    p = library.index_file(source.root)
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with lock("open"):      # the change to WAL doesn't wait for another's, whatever the timeout
        try:
            return _open(p)
        except sqlite3.DatabaseError as e:
            if not damaged(e):
                raise
            discard(source)
            return _open(p)


def damaged(e):
    """The file isn't a database any more, or a part of it isn't; the subclasses are a busy one, a full disk"""
    return type(e) is sqlite3.DatabaseError


def discard(source):
    """The index away, to be made again: it is only a cache"""
    for end in ("", "-wal", "-shm"):
        with contextlib.suppress(OSError):
            os.unlink(f"{library.index_file(source.root)}{end}")


def _open(p):
    db = sqlite3.connect(p, timeout=20, isolation_level=None)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    if db.execute("PRAGMA user_version").fetchone()[0] != VERSION:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0] != VERSION:    # another process made it while this waited
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall():
                db.execute(f"DROP TABLE {name}")
            for statement in TABLES.split(";"):
                db.execute(statement)
            db.execute("INSERT INTO stamp VALUES (?)", (time.time_ns(),))   # never an earlier index's again
            db.execute(f"PRAGMA user_version={VERSION}")
        db.execute("COMMIT")
    # Not in TABLES, which would have a library's every photo read again for it
    db.execute("CREATE TABLE IF NOT EXISTS elsewhere (stamp TEXT)")
    return db


@contextlib.contextmanager
def lock(name, wait=None):
    """One at a time over processes: yields False when another held it for all of wait seconds (None: as long as it
    takes). In the cache, so each home has its own"""
    p = library.cache() / f"{name}.lock"
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(p, "a") as f:
        end = None if wait is None else time.monotonic() + wait
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | (0 if end is None else fcntl.LOCK_NB))
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    yield False
                    return
                time.sleep(0.02)
        yield True


def _row(source, file, size, mtime):
    path = source.local(file)
    if not path:
        return None
    m = meta.read(path, mtime)
    return (os.fsencode(file), os.fsencode(os.path.dirname(file)), source.name, size, mtime, meta.key(path, size),
            m["taken"], m["dated"], m["width"], m["height"], m["turn"], m["camera"], None)


def stamp(db):
    """Another number after each change to what the index answers, whichever process made it"""
    return db.execute("SELECT n FROM stamp").fetchone()[0]


def bump(db):
    db.execute("UPDATE stamp SET n = n + 1")


def _drop(db, files):
    now = int(time.time())
    for f in files:
        db.execute("INSERT OR REPLACE INTO gone SELECT key, ? FROM photos WHERE file = ?", (now, f))
        db.execute("DELETE FROM photos WHERE file = ?", (f,))


def renamed(db, pairs):
    """Photos moved by Photos itself, [(from, to)]: their rows go with them, and nothing is read again"""
    db.execute("BEGIN IMMEDIATE")
    for old, new in pairs:
        old, new = os.fsencode(old), os.fsencode(new)
        if db.execute("SELECT 1 FROM photos WHERE file = ?", (old,)).fetchone():     # else a scan has seen it already
            db.execute("DELETE FROM photos WHERE file = ?", (new,))
            # A photo that is only in the cloud may have had the same place as the one that went: the record is asked again
            db.execute("DELETE FROM elsewhere")
            db.execute("UPDATE photos SET file = ?, folder = ? WHERE file = ?", (new, os.path.dirname(new), old))
    bump(db)
    db.execute("COMMIT")


def forget(db, files):
    """Photos deleted for good, out of the index. Returns the keys no other photo has, whose pictures are to go too"""
    raw = [os.fsencode(f) for f in files]
    db.execute("BEGIN IMMEDIATE")
    keys = {k for f in raw for (k,) in db.execute("SELECT key FROM photos WHERE file = ?", (f,))}
    db.executemany("DELETE FROM photos WHERE file = ?", [(f,) for f in raw])
    keys = {k for k in keys if not db.execute("SELECT 1 FROM photos WHERE key = ?", (k,)).fetchone()}
    db.executemany("DELETE FROM gone WHERE key = ?", [(k,) for k in keys])
    bump(db)
    db.execute("COMMIT")
    return keys


def folder_made(db, folder):
    """A folder Photos made itself, and those over it that came with it"""
    with contextlib.suppress(sqlite3.Error):        # the next scan finds it
        while folder:
            db.execute("INSERT OR IGNORE INTO dirs VALUES (?)", (os.fsencode(folder),))
            folder = os.path.dirname(folder)
        bump(db)


def _write(db, rows):
    db.execute("BEGIN IMMEDIATE")
    for r in rows:
        old = db.execute("SELECT key FROM photos WHERE file = ?", r[:1]).fetchone()
        if old and old[0] != r[5]:
            _drop(db, [r[0]])
        db.execute(f"INSERT OR REPLACE INTO photos VALUES ({','.join('?' * len(COLUMNS))})", r)
        db.execute("DELETE FROM gone WHERE key = ?", (r[5],))
    bump(db)
    db.execute("COMMIT")


def elsewhere(db, file):
    """Whether a photo's original is only in the cloud"""
    return db.execute("SELECT 1 FROM photos WHERE file = ? AND store = ?", (os.fsencode(file), ELSEWHERE)).fetchone() is not None


def about(db, file):
    """What the index knows of a photo, for the time its original isn't here; None for one it doesn't have"""
    r = db.execute(f"SELECT {', '.join(COLUMNS[3:])} FROM photos WHERE file = ?", (os.fsencode(file),)).fetchone()
    return r and dict(zip(COLUMNS[3:], r))


def left(db, rows):
    """Photos whose originals went to the cloud alone, {file: about()}: they stay as they were"""
    if rows:
        _write(db, [(os.fsencode(f), os.fsencode(os.path.dirname(f)), ELSEWHERE, *(a.get(c) for c in COLUMNS[3:]))
                    for f, a in rows.items()])


def nowhere(db):
    """The photos that are only in the cloud, off the timeline: this library has none any more"""
    db.execute("BEGIN IMMEDIATE")
    _drop(db, [f for (f,) in db.execute("SELECT file FROM photos WHERE store = ?", (ELSEWHERE,)).fetchall()])
    db.execute("DELETE FROM elsewhere")
    bump(db)
    db.execute("COMMIT")


def came(db, source, file, size, mtime):
    """A photo's original is here again, the same as it was: nothing is to be read. A row that isn't of the one in the cloud is of
    another file that was at the place meanwhile: the next scan sees that by its times, and reads it"""
    db.execute("UPDATE photos SET store = ?, size = ?, mtime = ? WHERE file = ? AND store = ?",
               (source.name, size, mtime, os.fsencode(file), ELSEWHERE))
    bump(db)


def _elsewhere(db, source, walk, gone):
    """Brings the photos that are only in the cloud to what its record has; the rest of gone, which are nowhere"""
    since = db.execute("SELECT stamp FROM elsewhere").fetchone()
    try:
        got = source.elsewhere(None if gone or not since else since[0])
    except library.LibraryError:        # which of them were removed to make room can't be told: they all stay
        return []
    if not got:                 # no cloud: were it set up again, all that is only there is to be read anew
        db.execute("DELETE FROM elsewhere")
        return gone
    if got[1] is None:
        return gone
    stamp, rows = got
    rows = {f: a for f, a in rows.items() if f not in walk.files}
    have = {os.fsdecode(f): key for f, key in db.execute("SELECT file, key FROM photos WHERE store = ?", (ELSEWHERE,))}
    left(db, {f: a for f, a in rows.items() if have.get(f) != a["key"]})
    if lost := [os.fsencode(f) for f in have if f not in rows and f not in walk.files]:
        db.execute("BEGIN IMMEDIATE")
        _drop(db, lost)
        bump(db)
        db.execute("COMMIT")
    db.execute("DELETE FROM elsewhere")
    db.execute("INSERT INTO elsewhere VALUES (?)", (stamp,))
    return [f for f in gone if os.fsdecode(f) not in rows]


def _todo(db, source, walk):
    """The index's files ({file: (size, mtime)}, None for one in another store) and the walk's it has to read"""
    known = {os.fsdecode(f): (size, mtime) if store == source.name else None
             for f, store, size, mtime in db.execute("SELECT file, store, size, mtime FROM photos")}
    return known, [f for f, now in walk.files.items() if known.get(f) != now]


def unread(db, source):
    """How many photos the index has yet to read, for an answer given while another process reads them"""
    return len(_todo(db, source, source.walk())[1])


def scan(db, source, budget=None, failed=None):
    """Brings the index to what the source has now, the newest photos first. Returns {added, changed, removed,
    pending}: pending is what budget seconds left unread, which the next scan goes on with. failed, a set,
    collects the files that couldn't be read, which aren't tried again while they are in it."""
    walk = source.walk()
    known, todo = _todo(db, source, walk)
    kept = lambda f: any(not d or library.under(f, d) for d in walk.unread)     # noqa: E731
    gone = _elsewhere(db, source, walk, [os.fsencode(f) for f, now in known.items() if now and f not in walk.files and not kept(f)])
    dirs = {os.fsencode(d) for d in walk.dirs}
    old_dirs = {d for (d,) in db.execute("SELECT folder FROM dirs")}
    lost = {d for d in old_dirs - dirs if not kept(os.fsdecode(d))}
    if gone or lost or dirs - old_dirs:
        db.execute("BEGIN IMMEDIATE")
        _drop(db, gone)
        db.executemany("DELETE FROM dirs WHERE folder = ?", [(d,) for d in lost])
        db.executemany("INSERT OR IGNORE INTO dirs VALUES (?)", [(d,) for d in dirs])
        bump(db)
        db.execute("COMMIT")
    failed = set() if failed is None else failed
    todo = [f for f in todo if f not in failed]
    todo.sort(key=lambda f: -walk.files[f][1])
    out = {"added": 0, "changed": 0, "removed": len(gone), "folders": len(lost | (dirs - old_dirs)),
           "pending": len(todo)}
    rows, start = [], time.monotonic()      # after the walk, so each scan gets further however long that took
    for f in todo:
        if budget is not None and time.monotonic() - start > budget:
            break
        out["pending"] -= 1
        try:
            row = _row(source, f, *walk.files[f])
        except OSError:         # gone or unreadable meanwhile: the next scan sees what became of it
            row = None
        if not row:
            failed.add(f)
            continue
        out["changed" if f in known else "added"] += 1
        rows.append(row)
        if len(rows) == BATCH:
            _write(db, rows)
            rows = []
    if rows:
        _write(db, rows)
    return out


def whole(db, source, told=None):
    """Scans until nothing is left, a second and a half at a time: told(what a scan gives) after each, so a window
    fills during a big library's first, and others' answers get their turn at the lock"""
    total, failed = {}, set()       # failed: a slow disk's bad file, first each time, would hold up all the rest
    while True:
        with lock("scan"):
            got = scan(db, source, STEP, failed)
        if told:
            told(got)
        total = {k: total.get(k, 0) + n if k != "pending" else n for k, n in got.items()}
        if not got["pending"]:
            return total
        time.sleep(0.05)            # longer than lock() waits between its tries, or nobody else would get it


def orphans(db, made):
    """The keys whose photo went long enough ago that their thumbnails can go; forgotten here as they are given. One
    of made (all there are) that the index knows nothing of, after it was made again, starts its wait now"""
    now = int(time.time())
    old = now - KEEP_GONE
    db.execute("BEGIN IMMEDIATE")
    known = {k for (k,) in db.execute("SELECT key FROM photos UNION SELECT key FROM gone")}
    db.executemany("INSERT OR IGNORE INTO gone VALUES (?, ?)", [(k, now) for k in made - known])
    keys = [k for (k,) in db.execute("SELECT key FROM gone WHERE since < ? AND key NOT IN (SELECT key FROM photos)",
                                     (old,))]
    db.execute("DELETE FROM gone WHERE since < ?", (old,))
    db.execute("COMMIT")
    return keys
