"""Small pictures from the cloud, of photos whose originals aren't here: on a computer that only looks at it (browse.py), and on the
one that writes it when its cache has been lost. The larger of the two sizes is what is there; the smaller is made of it."""
import contextlib
import os
import shutil
import tempfile
import time
from pathlib import Path

import index
import library
import thumbs

from . import Stop, conf, remote

BATCH = 300
STALE = 86400           # s after which a folder of these is nobody's
PREFIX = ".pictures-"


def _sweep():
    for p in library.cache().glob(f"{PREFIX}*"):
        with contextlib.suppress(OSError):
            if p.stat().st_mtime < time.time() - STALE:
                shutil.rmtree(p, ignore_errors=True)


def bring(source, there, keys, done=None, hold=None):
    """How many of keys came; done(their keys) after each batch. hold: why no more is to come now"""
    keys, n = [k for k in dict.fromkeys(keys) if remote.KEY.fullmatch(k)], 0
    if not keys:
        return 0
    library.cache().mkdir(parents=True, exist_ok=True, mode=0o700)
    _sweep()
    for i in range(0, len(keys), BATCH):
        if why := hold and hold():
            raise Stop("held", why)
        # Beside the thumbnails, so on the same disk
        with tempfile.TemporaryDirectory(dir=library.cache(), prefix=PREFIX) as d:
            there.bring_thumbs(keys[i:i + BATCH], d)
            came = [k for k in keys[i:i + BATCH] if thumbs.take(source, Path(d) / k, k)]
        n += len(came)
        if came and done:
            done(came)
        if there.fault and not came:
            there.names(remote.CONTROL)     # Stop when it is the remote that has gone
    return n


def wanted(db, source, files=None):
    """The keys of the photos only in the cloud that have no small picture here: files' (what a window shows now), or all, newest
    first, but for those that couldn't be drawn, which have none there either"""
    have = thumbs.made(source)
    if files is not None:
        rows = [db.execute("SELECT key FROM photos WHERE file = ? AND store = ?", (os.fsencode(f), index.ELSEWHERE)).fetchone() for f in files]
    else:
        rows = db.execute("SELECT key FROM photos WHERE store = ? AND broken IS NULL ORDER BY taken DESC", (index.ELSEWHERE,)).fetchall()
    return [k for k in dict.fromkeys(r[0] for r in rows if r) if k not in have]


def shown(db, source, files, done):
    """What a window shows now, ahead of the rest. Without the cloud there is nothing to show, and nothing to be said of it either"""
    if not (keys := wanted(db, source, files)):
        return
    with contextlib.suppress(Stop):
        if got := conf.get(source.root):
            bring(source, remote.Remote(got["remote"], reads=True), keys, done)
