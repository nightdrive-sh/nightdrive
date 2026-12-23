"""Where an original is between its place and its deletion, and a fetched one before its place: a hidden folder in the library,
so on the same disk, which no walk goes into.

  .photos-cloud/away/PATH    an original on its way out (free.py), under its own path: a run cut short needs nothing else to
                             put it back (recover)
               /part/NAME    one on its way in (fetch.py), not yet known to be whole"""
import contextlib
import fcntl
import filecmp
import os
import shutil
import stat
import tempfile
import time

import index
import library
import moves

FOLDER = ".photos-cloud"
AWAY, PART = f"{FOLDER}/away", f"{FOLDER}/part"
STALE = 86400           # s after which a part is nobody's: a fetch was killed


def _own(top, folder):
    """The folder, made if need be; OSError when it is a link: what is deleted here would be what it leads to"""
    for d in (FOLDER, folder):
        p = os.path.join(top, d)
        with contextlib.suppress(FileExistsError):
            os.mkdir(p, 0o700)
        if not stat.S_ISDIR(os.lstat(p).st_mode):
            raise OSError(20, f"{d} is a link or a file, not Photos' own folder: remove it", d)
    return os.path.join(top, folder)


def _is(top, folder):
    """Whether there is one, and it is no link"""
    try:
        return all(stat.S_ISDIR(os.lstat(os.path.join(top, d)).st_mode) for d in (FOLDER, folder))
    except OSError:
        return False


def place(top, path):
    return os.path.join(top, AWAY, path)


def out(top, path):
    """The original from its place to here"""
    _own(top, AWAY)
    os.makedirs(os.path.dirname(place(top, path)), mode=0o700, exist_ok=True)
    moves.noreplace.rename_noreplace(os.path.join(top, path), place(top, path))


def busy(top, path, size, mtime):
    """Why the original here can't be deleted; "" when it can: it is what it was, and no program has it open to write to, by
    a lease, which the system gives only then. One that opens it by its old name now finds nothing there"""
    fd = os.open(place(top, path), os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        fcntl.fcntl(fd, fcntl.F_SETLEASE, fcntl.F_RDLCK)
        st = os.fstat(fd)
        return "" if (st.st_size, library.mtime(st)) == (size, mtime) else "it has just changed"
    except BlockingIOError:
        return "a program is writing to it"
    except OSError as e:
        return f"whether a program is writing to it can't be told: {e.strerror}"
    finally:
        os.close(fd)        # the lease goes with it


def back(top, path):
    """To its place again. Where something has come meanwhile, beside it under a number, unless that is the same photo"""
    here, dst = place(top, path), os.path.join(top, path)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        moves.exact(here, dst)
    except FileExistsError:
        if os.path.isfile(dst) and filecmp.cmp(here, dst, shallow=False):
            os.unlink(here)
        else:
            moves.into(here, os.path.dirname(dst), os.path.basename(dst))


def drop(top, path):
    """An original deleted: the one place where that is done"""
    os.unlink(place(top, path))


def recover(top):
    """Puts back what a run cut short left here, under the run's lock: another run's are on their way"""
    if _is(top, AWAY):
        with index.lock("change"):
            for folder, _, names in os.walk(os.path.join(top, AWAY)):
                for name in names:
                    back(top, os.path.relpath(os.path.join(folder, name), os.path.join(top, AWAY)))
    tidy(top)


def tidy(top):
    """The empty folders away, and the parts of fetches that were killed"""
    if _is(top, AWAY):
        for folder, _, _ in os.walk(os.path.join(top, AWAY), topdown=False):
            with contextlib.suppress(OSError):
                os.rmdir(folder)
    if _is(top, PART):
        with contextlib.suppress(OSError), os.scandir(os.path.join(top, PART)) as parts:
            for p in parts:
                # Not its mtime, which is the photo's own by the time it is whole
                if p.stat(follow_symlinks=False).st_ctime < time.time() - STALE:
                    os.unlink(p.path)


def part(top):
    """(an open file for a photo on its way in, its path in the library)"""
    fd, path = tempfile.mkstemp(dir=_own(top, PART))
    return fd, os.path.relpath(path, top)


def room(top):
    """Bytes free on the library's disk"""
    return shutil.disk_usage(top).free
