"""`photos cloud free`, and the end of an upload: originals off this computer until those left fit in the user's limit. Only when
the user has turned it on (conf.room). Losing one is what may never happen, so each goes through this:

Only photos that the timeline shows go: a video or a raw file would be gone from sight. And not one sent within a day: a copy
read back may still be in the memory of the remote's computer alone, or of this one when it is a USB disk.

1. Its copy in the cloud is read back now, whatever the record says of it (check.look_back).
2. Its thumbnail is there, and what the index knows of it is on record, so the timeline has it as before.
3. It is what was sent, by its size and times, and it moves aside (aside.py), where no program finds it. The record says that
   it is only in the cloud from here on.
4. The cloud is asked again: were the cloud's folder this library by another way in, the photo would have gone from there too.
5. No program has it open to write to, and it is still the same. Then it is deleted.

What fails at any of these goes back to its place, by this run or, after a crash, by the next (aside.recover).

Which go: first those that were fetched, the longest unasked for first, and then the oldest by the day they were taken. Never
those kept (keep.py), and not one fetched within a day, which doesn't count towards the limit either."""
import contextlib
import os
import signal
import sqlite3
import sys
import time

import index
import library
import thumbs

from . import Stop, aside, check, conf, keep, local, progress, remote, state
from .run import enter, in_step, mark

BATCH, BATCH_BYTES = 100, 2 << 30       # originals between two looks at the cloud: each is deleted soon after its own
FAILING = 3             # batches of which nothing could go, one after the other, and that is it
STAY = 86400            # s a fetched one stays, and one just sent, whatever the room


def now():
    return time.time()


@contextlib.contextmanager
def changing():
    """As acts.changing: no change of Photos' own meanwhile, and no scan, which would find the photo nowhere"""
    with index.lock("change"), index.lock("scan", 5):
        yield


class Free:
    def __init__(self, source, db, there, st, cloud, told):
        self.source, self.db, self.there, self.st, self.cloud = source, db, there, st, cloud
        self.told = told
        self.total = 0
        self.got = {"removed": 0, "bytes": 0, "over": 0, "mismatched": 0, "lost": 0, "failed": []}

    def over(self):
        """Bytes to go still, by the limit as it is now; 0 when removing has been turned off meanwhile"""
        on, limit = conf.room(self.source.root)
        return max(0, self.total - self.got["bytes"] - limit) if on else 0

    def go(self):
        if self.st["root"] != self.source.root:
            raise Stop("setup", f"This cloud has the library that was at {self.st['root']}.")
        in_step(self.source)
        aside.recover(self.source.root)
        rows = self.st.rows()
        here = local.Local(self.source, self.st)
        if here.away:
            raise Stop("library", f"{self.source.root} can't be read.")
        sizes = {p: n for p, n in here.counted().items() if not self.lately(rows.get(p))}
        self.total = sum(sizes.values())
        # A move in the cloud that was cut short is for the next upload to settle: which end has the photo isn't known
        todo = self.order(rows, here.files, sizes) if self.over() and not self.st.moves() else []
        if todo:
            check.apart(self.source, self.there)
            enter(self.cloud, self.there, self.st)
        misses = 0
        while todo and misses < FAILING and (over := self.over()):
            some = []
            while todo and len(some) < BATCH and sum(r.size for r in some) < min(over, BATCH_BYTES):
                some.append(todo.pop(0))
            some = self.pictured(some)
            if not some:
                continue
            misses = 0 if self.step(some) else misses + 1
            self.told(f"{self.got['removed']} removed from this computer", done=self.got["removed"])
        aside.tidy(self.source.root)
        self.got["over"] = self.over()
        return self.got

    @staticmethod
    def lately(row):
        return bool(row and row.fetched) and row.fetched > now() - STAY

    def order(self, rows, files, sizes):
        """The photos that may go, in the order they do"""
        index.whole(self.db, self.source)
        seen = {os.fsdecode(f): (t, b) for f, t, b in self.db.execute("SELECT file, taken, broken FROM photos")}
        kept = keep.follow(self.cloud, self.st)
        wanted = set(self.st.wants().values())      # another that is only there has that name too (moved.py): one at a time
        def key(r):
            if r.fetched:
                return 0, r.fetched, "", r.path
            return 1, 0, seen[r.path][0] or "", r.path
        # One that couldn't be drawn has no thumbnail (pictured), and isn't tried again here each time
        return sorted((r for p, r in rows.items() if p in sizes and p not in wanted and library.is_photo(p) and r.here and r.state == "verified"
                       and r.sent and r.sent <= now() - STAY and p in seen and not seen[p][1]
                       and files[p] == (r.size, r.mtime, r.ctime) and not kept.has(p, r.sha256)), key=key)

    # ── One batch ──

    def step(self, some):
        """Bytes that went"""
        looked = {"checked": 0, "bytes": 0, "mismatched": 0, "lost": 0, "unread": 0, "failed": self.got["failed"]}
        good = check.look_back(self.cloud, self.there, self.st, some, looked)
        for k in ("mismatched", "lost"):
            self.got[k] += looked[k]
        out, sure = self.aside(good), None
        try:
            # The run's number went up with the record. A record from before, brought back from a backup, would take these photos
            # for deleted: by this it is seen to be old, however far into the run it was copied
            if out:
                mark(self.there, self.st, self.cloud)
            there = self.there.sizes(out)
            sure = {p for p, r in out.items() if there.get(p) == r.size}
        finally:                # ^C and a remote that has gone too
            size = self.settle(out, sure)
        return size

    def pictured(self, some):
        """Those that the timeline can show without their originals: a photo whose thumbnail can't be drawn stays"""
        if todo := thumbs.missing(self.db, self.source, [r.path for r in some]):
            thumbs.make(self.db, self.source, todo)
        have = thumbs.made(self.source)
        return [r for r in some if (index.about(self.db, r.path) or {}).get("key") in have]

    def fail(self, path, why):
        self.got["failed"].append({"file": path, "why": f"it stays on this computer: {why}"})

    def aside(self, some):
        """{path: Row} of those that are out of their places and on record as only in the cloud"""
        top, out, about = self.source.root, {}, {}
        with changing():
            kept = keep.Kept(self.cloud)
            try:
                for r in some if self.over() else []:
                    known = self.known(r)
                    if kept.has(r.path, r.sha256) or known is None or not self.unchanged(r) or self.st.find(r.path):
                        continue
                    try:
                        aside.out(top, r.path)
                    except OSError as e:
                        self.fail(r.path, e.strerror or str(e))
                        continue
                    out[r.path] = r
                    about[r.path] = known
                    if why := aside.busy(top, r.path, r.size, r.mtime):
                        aside.back(top, r.path)
                        del out[r.path]
                        del about[r.path]
                        self.fail(r.path, why)
                with self.st.at_once():
                    self.st["run"] += bool(out)
                    self.st.put([r._replace(here=0, fetched=None) for r in out.values()])
                    self.st.away(about)
            except BaseException:
                for p in out:
                    aside.back(top, p)
                raise
            try:
                index.left(self.db, about)
            except sqlite3.Error as e:      # the next scan has it from the record
                print(f"photos: the index: {e}", file=sys.stderr)
        return out

    def known(self, r):
        """What the index knows of the photo, when that is of the file as it is now"""
        got = index.about(self.db, r.path)
        return got if got and (got["size"], got["mtime"]) == (r.size, r.mtime) else None

    def unchanged(self, r):
        """Whether the file at its place is the one that was sent, and nobody has asked for it since this began"""
        try:
            return self.st.row(r.path) == r and local.stat(os.lstat(os.path.join(self.source.root, r.path))) == (r.size, r.mtime, r.ctime)
        except OSError:
            return False

    def settle(self, out, sure):
        """Deletes those the cloud is sure to have, and puts back the rest: all when it couldn't be asked (None). Bytes that
        went"""
        top, size, stay = self.source.root, 0, []
        with changing():
            try:
                kept, on = keep.Kept(self.cloud), conf.room(self.source.root)[0]
            except Stop:                # neither can be asked: none goes
                kept, on = None, False
            for p, r in out.items():
                why = "the cloud couldn't be asked" if sure is None else "the cloud doesn't have it any more" if p not in sure else \
                    "" if on and not kept.has(p, r.sha256) else "you said so meanwhile"
                try:
                    if why := why or aside.busy(top, p, r.size, r.mtime):
                        aside.back(top, p)
                    else:
                        aside.drop(top, p)
                        self.got["removed"] += 1
                        size += r.size
                        continue
                except OSError as e:        # still aside, and the next run puts it back
                    why = e.strerror or str(e)
                stay.append(r)
                self.fail(p, why)
            if stay:
                with self.st.at_once():
                    self.st.put(stay)       # as it was: if it has changed, the next upload sees that by its times
                    self.st.came([r.path for r in stay])
        self.got["bytes"] += size
        return size


def free(source, db, told=None):
    """(what was done, the Stop that ended it or None)"""
    set_up = conf.need(source.root)
    if not conf.room(source.root)[0]:
        raise Stop("setup", "All photos stay on this computer: photos cloud free on keeps the oldest only in the cloud.")
    with contextlib.suppress(ValueError):       # not the main thread
        # What the system sends when a program opens a file whose lease is held (aside.busy); by itself it ends the process
        signal.signal(signal.SIGIO, signal.SIG_IGN)
    there = remote.Remote(set_up["remote"])
    with state.using(set_up["id"]) as st, progress.Now(set_up["id"], "free", told) as now_:
        run = Free(source, db, there, st, set_up["id"], now_)
        try:
            return run.go(), None
        except Stop as e:
            st.failed(e)
            return run.got, e
        except (OSError, library.LibraryError) as e:
            stop = Stop("failed", str(e))
            st.failed(stop)
            return run.got, stop
