"""What the commands of `photos` share: the index brought up to date before an answer, and a path's place in the library"""
import os
import subprocess
import sys

import index
import library
import thumbs

PHOTOS = os.path.join(os.path.dirname(os.path.realpath(__file__)), "photos.py")
BUDGET = 1.5        # s an answer waits for new photos to be read; the rest go on in the background
WAIT = 2            # s it waits for another scan to end


def fresh(db, source, args):
    """The index brought up to date before it answers: a stat a file, and what is new read. What there wasn't time for
    (the first run on a big library) and the missing thumbnails are made in the background. Returns what an answer starts
    with: the index's stamp, by which the window knows that it has this already, and pending. The stamp is read before the
    photos are, so it is never newer than they are; as text, as it is over what a JavaScript number holds"""
    if args.cached:
        return {"stamp": str(index.stamp(db)), "pending": 0}
    with index.lock("scan", WAIT) as mine:
        pending = index.scan(db, source, BUDGET)["pending"] if mine else index.unread(db, source)
    if (pending or thumbs.missing(db, source)) and os.environ.get("PHOTOS_BACKGROUND") != "0":
        with index.lock("sync", 0) as free:     # one is at it already, and finds these too
            pass
        if free:
            subprocess.Popen([sys.executable, "-I", PHOTOS, "sync", "--background"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
    return {"stamp": str(index.stamp(db)), "pending": pending}


def in_library(source, name):
    """A photo or a folder as its path in the library, given so, or as a path from anywhere"""
    name = name.rstrip("/") if name != "/" else name
    if os.path.isabs(name) or not os.path.lexists(os.path.join(source.root, name)) and os.path.lexists(name):
        # The folder's links are resolved, not the photo's own: a linked photo is known by its place here
        real = os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(name))), os.path.basename(name))
        for p in (os.path.abspath(name), real):
            if library.under(p, source.root):
                return os.path.relpath(p, source.root) if p != source.root else ""
        raise library.LibraryError(f"{name} isn't in {source.root}.")
    name = os.path.normpath(name)
    return "" if name == "." else name
