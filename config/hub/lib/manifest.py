"""What this computer last agreed with the Hub on, per collection, and what has changed here since.

The manifest (state_dir/<collection>.json) holds, for each path, the version the Hub gave it and the hash of the
content this computer had then (null for a deletion), with the Hub's id and the changes cursor. Comparing it with the
files on disk tells a sync what to send: a hash that differs is an edit made here, a path that is gone is a deletion
made here. It never decides anything about files it has no entry for: those are new here, or new to this computer.

Each entry also keeps a few of the contents agreed on before ("p", newest first): what the file was on its way here.

A manifest made with another Hub (another server id), or with this Hub before it went back in time (put back from a
copy by hand: its newest version is older than one this computer has seen), is no guide to it, so it starts empty: a
"fresh" sync, which only adds and merges and deletes nothing (sync.py, fresh.py; protocol.md › Info). The entries it
had are kept as `before` until that sync is done, to tell which side of a difference is the newer one.

The folder it was made with is kept as `place` (root_check.py): in another folder, or on another disk, the files it
lists aren't missing but elsewhere, and the collection starts afresh there (restart, #4674).

A change on the Hub that couldn't be taken in here (trouble.py) is kept as `held` and tried again on every sync, as the
cursor goes past it and the Hub wouldn't tell of it again (#4676).

The paths that came new from the Hub in the last ten minutes are kept as `arrived` (#4685): a rename on another device is its
new name written and then its old name deleted, and a live sync may take the two in syncs of their own, seconds apart
(more for a big folder moved); the deletion still finds where the file went. Not longer: each is a candidate a
deletion reads, and one with the same text that isn't the note renamed (a copy) would take its place.
"""
import hashlib
import os
import stat
import time
from pathlib import Path

import settings
import trouble

CHUNK = 1 << 20
PAST = 8        # earlier contents remembered per file: enough to know an old copy, small for thousands of files
CACHED = 1 << 20    # bytes: a file this big or bigger has its hash kept by its stat (Hashes)
ARRIVED_FOR = 600   # seconds a path new from the Hub stays a place a rename there may have gone (arrived)


def file_hash(path):
    """SHA-256 of a file as lowercase hex (protocol.md › Terms), or None when there is no such file."""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while True:
                chunk = f.read(CHUNK)
                if not chunk:
                    break
                h.update(chunk)
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return None
    return h.hexdigest()


def data_hash(data):
    return hashlib.sha256(data).hexdigest()


class Hashes:
    """Hashes of a collection's big files as last scanned, by their size, times and inode (state_dir/hashes/): a
    sync, and `hub live` after every write, scans the whole folder, and hashing hundreds of megabytes of recordings
    each time would take seconds (#3400). A small file is hashed every time, which costs nothing and can't be fooled.
    The stat is taken before the read, so a file written meanwhile differs from its entry next time and is hashed
    again."""

    def __init__(self, collection):
        self.path = settings.state_dir() / "hashes" / ("%s.json" % collection)
        self.old = settings.read_json(self.path, {}) or {}
        self.new = {}

    def get(self, rel, full):
        try:
            st = os.stat(full)
        except (FileNotFoundError, NotADirectoryError):
            return None
        if st.st_size < CACHED:
            return file_hash(full)
        key = [st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino]
        e = self.old.get(rel)
        h = e[4] if e and e[:4] == key else file_hash(full)
        if h is not None:
            self.new[rel] = key + [h]
        return h

    def save(self):
        if self.new != self.old:
            settings.write_json(self.path, self.new)


class Files(dict):
    """A scan's {path: hash}, and what is there but couldn't be read or isn't a file. A path in or under one of those
    isn't here, but it isn't deleted either: taken for that, a folder without permission would go from every computer.

    blocked: {path: why}, a file or folder the collection wants; the status tells of it.
    aside: {path: why}, a link and the like, left out on purpose: told of only where the Hub has a file of the name."""

    def __init__(self, files=()):
        super().__init__(files)
        self.blocked, self.aside = {}, {}

    def hidden_by(self, path):
        """(the path in or under which `path` is out of the scan's sight, why), or None."""
        while True:
            for found in (self.blocked, self.aside):
                if path in found:
                    return path, found[path]
            if not path:
                return None
            path = path.rpartition("/")[0]


def scan(root, accept, collection=None, flat=False):
    """Files ({path: hash}) of the files under root that the collection's rule accepts. Hidden files and folders are left out:
    an app's half-written temporary (`.x.tmp`), an editor's swap file, `.DS_Store`; the protocol refuses such names
    anyway. Links are left out too: a link to a file outside the folder would send that file. With `collection`, big
    files' hashes come from its Hashes when they haven't changed. One that can't be read is in the answer's `blocked`.
    flat: the root's own files only (Rule.flat), its folders not looked into."""
    root = Path(root)
    cache = Hashes(collection) if collection else None
    out = Files()

    def rel_of(full):
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        return "" if rel == "." else rel

    def unlisted(e):
        if not isinstance(e, (FileNotFoundError, NotADirectoryError)):      # gone since its name was read
            out.blocked[rel_of(e.filename)] = trouble.why(e)

    for d, dirs, files in os.walk(root, onerror=unlisted):
        seen = [] if flat else sorted(x for x in dirs if not x.startswith("."))
        dirs[:] = [x for x in seen if not os.path.islink(os.path.join(d, x))]
        out.aside.update((rel_of(os.path.join(d, x)), trouble.LINK) for x in seen if x not in dirs)
        for name in sorted(files):
            full = os.path.join(d, name)
            rel = rel_of(full)
            if name.startswith(".") or not accept(rel):
                continue
            try:
                rel.encode("utf-8")
                mode = os.lstat(full).st_mode
                if not stat.S_ISREG(mode):      # a pipe would be waited on without end
                    out.aside[rel] = trouble.LINK if stat.S_ISLNK(mode) else trouble.NOT_A_FILE
                    continue
                h = cache.get(rel, full) if cache else file_hash(full)
            except UnicodeEncodeError:
                out.blocked[rel] = trouble.NOT_UTF8     # the Hub's names are UTF-8: there is no way to send this one
            except (FileNotFoundError, NotADirectoryError):
                pass
            except OSError as e:
                out.blocked[rel] = trouble.why(e)
            else:
                if h is not None:       # gone between the listing and the read: the next sync sees it
                    out[rel] = h
    if cache:
        cache.save()
    return out


class Manifest:
    """One collection's manifest. entries: {path: {"v": version, "h": hash or None, "p": [earlier hashes]}}."""

    def __init__(self, collection):
        self.collection = collection
        self.path = settings.state_dir() / ("%s.json" % collection)
        data = settings.read_json(self.path, {}) or {}
        self.server = data.get("server")
        self.cursor = int(data.get("cursor") or 0)
        self.entries = data.get("files") or {}
        self.before = data.get("before") or {}      # the entries of the Hub before a fresh start (fresh.py)
        self.held = data.get("held") or {}          # {path: the Hub's change} not taken in yet (hold)
        self.place = data.get("place")              # the folder's root_check.place when it last synced
        self.arrived = data.get("arrived") or {}    # {path: time} new from the Hub lately (arrive)

    def start(self, server, newest=None):
        """Make this manifest the one for `server`, whose newest version in the collection is `newest` (None: not
        known). Returns True when it was made with another Hub (or none), or this Hub has gone back to before the
        cursor: then it starts over, empty and from cursor 0, so nothing is taken for a deletion. The entries it had
        stay as `before` until finish()."""
        # Every version this computer has from the Hub (the cursor, its own writes' answers) is at most the Hub's
        # newest, unless the Hub went back
        seen = max([self.cursor] + [e["v"] for e in self.entries.values()])
        went_back = newest is not None and seen > newest
        if self.server == server and not went_back:
            return False
        self.restart(server)
        return True

    def restart(self, server):
        """Starts over with `server`, empty and from cursor 0: a fresh start. The entries it had stay as `before`."""
        # A fresh start broken off and started again keeps the entries of the one before it too
        self.before.update(self.entries)
        self.server, self.cursor, self.entries, self.held, self.arrived = server, 0, {}, {}, {}

    def ancestor(self, path):
        """The content this computer last agreed on for `path` before a fresh start (a hash), or None."""
        return (self.before.get(path) or {}).get("h")

    def finish(self):
        """A sync went through: the fresh start, if there was one, is done and `before` is no longer needed, but for the
        files still held, whose two sides are yet to be compared."""
        self.before = {p: e for p, e in self.before.items() if p in self.held}

    def hold(self, change, kept=None):
        """The Hub's change (a row of its changes) couldn't be taken in: the next sync tries it again. kept: the hash of
        this side when it was put aside already (Sync.keep_both)."""
        c = {k: change.get(k) for k in ("path", "version", "hash", "size", "deleted")}
        self.held[change["path"]] = dict(c, kept=kept) if kept else c

    def arrive(self, path):
        """path came new to this computer from the Hub: a rename there may have gone to it (Sync.made_there)."""
        self.arrived[path] = int(time.time())

    def recent_arrivals(self):
        """The paths that came new from the Hub in the last ARRIVED_FOR seconds, oldest first."""
        now = time.time()
        self.arrived = {p: t for p, t in self.arrived.items() if 0 <= now - t < ARRIVED_FOR}
        return sorted(self.arrived, key=self.arrived.get)

    def get(self, path):
        return self.entries.get(path)

    def set(self, path, version, hash_):
        old = self.entries.get(path) or self.before.get(path) or {}
        past = old.get("p") or []
        if old.get("h") and old["h"] != hash_:
            past = [old["h"]] + [h for h in past if h != old["h"]]
        e = {"v": int(version), "h": hash_}
        if past:
            e["p"] = past[:PAST]
        self.entries[path] = e

    def drop(self, path):
        self.entries.pop(path, None)

    def live(self):
        """{path: hash} of the files this computer and the Hub last agreed exist."""
        return {p: e["h"] for p, e in self.entries.items() if e.get("h")}

    def save(self):
        data = {"server": self.server, "cursor": self.cursor, "files": self.entries}
        if self.before:
            data["before"] = self.before
        if self.held:
            data["held"] = self.held
        if self.place:
            data["place"] = self.place
        if self.arrived:
            data["arrived"] = self.arrived
        settings.write_json(self.path, data)

    def pending(self, local):
        """(edited or new here, deleted here) against `local` (scan's Files): what the next sync sends. Not a path the scan
        couldn't see, which may well be there, nor a held one, whose change from the Hub comes first."""
        live = self.live()
        changed = sorted(p for p, h in local.items()
                         if (self.entries.get(p) or {}).get("h") != h and p not in self.held)
        gone = sorted(p for p in live if p not in local and p not in self.held and not local.hidden_by(p))
        return changed, gone
