"""What the tests of removing originals and fetching them share (cloud_free_test, cloud_fetch_test, cloud_room_fuzz_test): a
library that is in the cloud, a limit of a few bytes, and that each photo is always here or whole in the cloud"""
import contextlib
import functools
import os
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import case  # noqa: E402
import index  # noqa: E402
import library  # noqa: E402
import sample  # noqa: E402
from cloud import conf, fetch, free, remote  # noqa: E402
from cloud_case import LIB, Case  # noqa: E402

SIZE = 4000
DAY = 86400


@functools.lru_cache
def picture():
    return sample.picture(8, 6)


def data(n, more=b""):
    """The nth photo's bytes, SIZE of them, or another photo with more"""
    raw = picture() + bytes([65 + n]) + more
    return raw + b"." * (SIZE - len(raw))


@unittest.skipUnless(case.READY, "needs python3-gobject, gdk-pixbuf2 and libgexiv2")
class Room(Case):
    KEEPS = True

    def shot(self, n, folder="A", more=b""):
        """The nth, each a day newer than the one before by its file's time"""
        p = self.add(f"{folder}/{n}.jpg", data(n, more))
        os.utime(p, (1_500_000_000 + n * DAY,) * 2)
        return p

    def begin(self, n=6, keep=3):
        """n in the cloud, of which keep fit in the limit"""
        self.kept((n, keep), lambda: self.sent_away(n, keep))

    def sent_away(self, n, keep):
        for i in range(n):
            self.shot(i)
        self.set_up()
        self.photos("upload")
        self.room(keep * SIZE)
        self.mine = self.tree(self.top)

    def room(self, limit, on=True):
        conf.choose(str(self.top), free=on, limit=limit)

    def here(self):
        return sorted(int(p.stem) for p in self.top.glob("A/*.jpg"))

    def a_day_on(self):
        """What has been sent was sent a day ago"""
        with contextlib.closing(sqlite3.connect(self.record(), timeout=20)) as db, db:
            db.execute("UPDATE photos SET sent = 1")

    def free(self, ok=True):
        self.a_day_on()
        got = self.photos("free", ok=ok, changes=True)
        self.assertWhole()
        return got

    def freed(self, at=None):
        """The same in this process, for what is patched; at: the time"""
        self.a_day_on()
        with contextlib.closing(index.connect(library.DiskSource(self.top))) as db, \
                mock.patch.object(free, "now", (lambda: at) if at else free.now):
            got = free.free(library.DiskSource(self.top), db)
        self.assertSafe()
        self.assertWhole()
        return got

    def meanwhile(self, act):
        """act(paths) as the cloud is asked for the last time, the originals already out of their places"""
        real, done = remote.Remote.sizes, []

        def one(there, paths):
            if paths and not done:
                done.append(act(paths))
            return real(there, paths)
        return mock.patch.object(remote.Remote, "sizes", one)

    def fetched(self, *files):
        """photos cloud fetch in this process"""
        source = library.DiskSource(self.top)
        with contextlib.closing(index.connect(source)) as db:
            return fetch.fetch(source, db, files)

    def dying(self, how, *command):
        """photos cloud … killed at a point: how, Python that puts die in a function's place"""
        code = (f"import sys, os; sys.path.insert(0, {str(LIB)!r}); import photos; from cloud import aside, remote, state\n"
                f"def die(*_): os.kill(os.getpid(), 9)\n{how}\nsys.exit(photos.main({['cloud', *map(str, command)]!r}))")
        r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, -9, r.stderr)
        self.assertSafe()
        self.assertWhole()

    def assertWhole(self):
        """Every photo of self.mine is here, or on its way out here, or whole at its place in the cloud"""
        here, there = self.tree(self.top), self.cloud()
        places, moves = {}, {}
        with contextlib.suppress(FileNotFoundError, sqlite3.Error):
            places, moves = self.places(), self.under_way()
        for p, data in self.mine.items():
            at = places.get(p, p)
            self.assertTrue(data in (here.get(p), here.get(f".photos-cloud/away/{p}"), there.get(at), there.get(moves.get(at))), f"{p} is lost")

    def assertSettled(self, *here):
        """Nothing is left halfway, and the next upload finds nothing to do"""
        self.assertEqual([p for p in self.tree(self.top) if p.startswith(".photos-cloud/")], [])
        self.assertEqual(self.here(), sorted(here))
        self.room(10**9)
        got = self.photos("upload", changes=True)
        self.assertEqual([got[k] for k in ("uploaded", "moved", "trashed", "held", "failed")], [0, 0, 0, 0, []])
        self.assertWhole()
