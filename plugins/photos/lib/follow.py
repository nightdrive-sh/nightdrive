"""`photos watch`: keeps the index and the thumbnails up to date while a window is open, and prints a JSON line for
each change:

  {"changed": {"stamp": "17…", "added": 1, "changed": 0, "removed": 0, "folders": 0, "pending": 0}}
      read again what has another stamp (common.fresh)
  {"thumbs": ["KEY", …]}    these can be shown now

The folders are watched with inotify (Tasks' watcher); a rescan every RESCAN seconds sees what it can't tell of, such
as a network disk's changes made on another machine. It ends with the window that started it."""
import contextlib
import importlib.util
import json
import os
import signal
import sqlite3
import sys
import threading
import time
from pathlib import Path

import index
import library
import thumbs

TASKS_WATCH = Path(__file__).resolve().parents[2] / "tasks/lib/watch.py"
RESCAN = 120
OVERFLOW = 0x4000       # IN_Q_OVERFLOW: more happened than the kernel kept
LATEST = 2              # s a change waits at most, while more keep coming (a long copy)
TELL = 0.4              # s between two lines of thumbnails


def _tasks_watch():
    spec = importlib.util.spec_from_file_location("tasks_watch", TASKS_WATCH)
    mod = importlib.util.module_from_spec(spec)
    was = list(sys.path)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path[:] = was       # it puts Tasks' lib first, whose names (store, index…) aren't ours
    return mod


watch = _tasks_watch()


class Watcher(watch.Watcher):
    """Every folder a scan goes into, those linked in from another disk too"""

    def __init__(self, source):
        super().__init__(source.root)
        self.source = source
        self.trash = os.path.join(self.root, library.TRASH)

    def trash_new(self):
        return self.trash not in self.dirs.values() and os.path.isdir(self.trash)

    def setup(self):
        if not os.path.isdir(self.root):
            return super().setup()
        want = {self.root, *(os.path.join(self.root, d) for d in self.source.walk(photos=False).dirs)}
        if os.path.isdir(self.trash):       # the clean-up empties it with the window open
            want.add(self.trash)
        for wd, path in list(self.dirs.items()):
            if path not in want:
                watch.libc.inotify_rm_watch(self.fd, wd)
                del self.dirs[wd]
        for path in want - set(self.dirs.values()):
            self.add(path)
        return True


_out = threading.Lock()


def say(what):
    with _out:
        try:
            print(json.dumps(what), flush=True)
        except BrokenPipeError:         # the window has gone; from the drawing thread too, which can't end the rest
            os._exit(0)


class Teller:
    """Says when the index answers something else than when it last said so, whichever process changed it: a command
    may read a new photo in before the watch does"""

    def __init__(self):
        self.lock, self.last = threading.Lock(), None

    def look(self, db, got=None):
        with self.lock:
            now = index.stamp(db)
            if now != self.last:
                self.last = now
                say({"changed": {"stamp": str(now), **(got or {"added": 0, "changed": 0, "removed": 0, "folders": 0, "pending": 0})}})


class Drawer(threading.Thread):
    """Draws what is missing each time it is woken, beside the watch, which goes on meanwhile"""

    def __init__(self, source, teller):
        super().__init__(daemon=True)
        self.source, self.teller, self.wake = source, teller, threading.Event()
        self.known, self.keys, self.told = thumbs.made(source), [], 0

    def done(self, _file, key):
        self.keys.append(key)
        if time.monotonic() - self.told > TELL:
            self.tell()

    def tell(self):
        if self.keys:
            say({"thumbs": self.keys})
            self.known.update(self.keys)
            self.keys = []
        self.told = time.monotonic()

    def others(self):
        """Those another process drew (a command's background run)"""
        self.keys = list(thumbs.made(self.source) - self.known)
        self.tell()

    def run(self):
        while True:
            self.wake.wait()
            self.wake.clear()
            try:
                with contextlib.closing(index.connect(self.source)) as db:
                    while thumbs.fill(db, self.source, self.done, wait=TELL) is None:
                        self.others()
                    self.tell()
                    self.others()
                    self.teller.look(db)        # a size only the drawing told
            except Exception as e:      # a full disk: said, and tried again at the next change
                self.tell()
                print(f"photos: thumbnails: {e}", file=sys.stderr)


def run(source):
    watch.libc.prctl(watch.PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0)
    w, teller = Watcher(source), Teller()
    drawer = Drawer(source, teller)
    whole = w.setup()           # before the first scan: what comes during it is seen by one or the other
    drawer.start()

    def scan():
        # Opened each time: the cache may have been deleted meanwhile, and the old file would still answer
        try:
            with contextlib.closing(index.connect(source)) as db:
                def told(got):
                    teller.look(db, got)
                    drawer.wake.set()
                index.whole(db, source, told)
        except (OSError, sqlite3.Error) as e:
            if isinstance(e, sqlite3.DatabaseError) and index.damaged(e):
                index.discard(source)
            print(f"photos: {e}", file=sys.stderr)      # tried again at the next change or rescan

    scan()
    pending, last = None, time.monotonic()      # pending: when the first change not scanned yet came
    while True:
        evs = w.events(watch.QUIET if pending else max(0.0, RESCAN - (time.monotonic() - last)))
        again = False
        for path, name, mask in evs:
            if mask & OVERFLOW:
                pending, again = pending or time.monotonic(), True
            elif not whole:
                again = again or name == w.toward
            elif not mask & watch.IN_IGNORED and watch.relevant(name):
                pending = pending or time.monotonic()
                again = again or bool(mask & watch.IN_ISDIR) or not name
        if again:
            was, whole = whole, w.setup()
            if whole and not was:
                pending = pending or time.monotonic()
        # The Trash's folder comes with the first photo put there, under a dot name nothing is told of
        if pending and w.trash_new():
            w.setup()
        now = time.monotonic()
        if pending and (not evs or now - pending > LATEST) or now - last >= RESCAN:
            if not pending:
                whole = w.setup()
            scan()
            pending, last = None, time.monotonic()
