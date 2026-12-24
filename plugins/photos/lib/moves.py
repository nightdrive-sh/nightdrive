"""A photo's file from one place in the library to another, never over what is there: by a rename on the same disk, else
(a folder linked in from another one) as a copy that is whole before the original goes. Its own time stays, as a photo
without EXIF is dated by it. The rename is the kit's (noreplace.py)."""
import errno
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import noreplace  # noqa: E402

NAME_MAX = 255          # bytes of a file's name


def names(name, room=0):
    """name, then "name (2)" and so on, each cut to leave room bytes of the longest a file may have"""
    stem, end = os.path.splitext(name)
    for n in range(1, 10000):
        tail = os.fsencode(f" ({n}){end}" if n > 1 else end)
        yield os.fsdecode(_cut(os.fsencode(stem), NAME_MAX - room - len(tail)) + tail)
    raise OSError(errno.EEXIST, "too many of one name", name)


def _cut(raw, most):
    """At most so many bytes, no letter's bytes left halfway"""
    if len(raw) <= most:
        return raw
    while most and raw[most] & 0xC0 == 0x80:
        most -= 1
    return raw[:most]


def _link(src, dst):
    """A photo that is a link: the link is what moves, and still leads where it did"""
    os.symlink(os.path.join(os.path.realpath(os.path.dirname(src)), os.readlink(src)), dst)
    _gone(src, dst)


def _gone(src, dst):
    """The original away after its copy; where it can't go (a read-only disk) the copy does, and the photo is there once"""
    try:
        os.unlink(src)
    except OSError:
        os.unlink(dst)
        raise


def exact(src, dst):
    """src to dst; FileExistsError when something is at dst"""
    if os.path.islink(src):
        return _link(src, dst)
    try:
        noreplace.rename_noreplace(src, dst)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        copy(src, dst)
        try:
            named(dst)
        except OSError:         # the original stays, so its copy doesn't: each try would leave another
            os.unlink(dst)
            raise
        _gone(src, dst)


def named(path):
    """The name of a new file on the disk too, not only its bytes, before the original on another disk goes: a power cut
    could keep the deletion and lose the copy"""
    fd = os.open(os.path.dirname(path), os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    except OSError as e:
        if e.errno not in (errno.EINVAL, errno.ENOTSUP):        # a file system that can't sync a folder (some FUSE)
            raise
    finally:
        os.close(fd)


def copy(src, dst, times=True):
    """A copy of src at dst, on the disk before it has its name; FileExistsError when something is there. times: with
    src's own time, not today's"""
    if os.path.lexists(dst):    # known before the bytes are copied; the rename settles it
        raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), dst)
    fd, part = tempfile.mkstemp(dir=os.path.dirname(dst), prefix=".photos-", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as out, open(src, "rb") as f:
            shutil.copyfileobj(f, out, 1 << 20)
            out.flush()
            if times:           # before the sync: a power cut would otherwise date the photo by today
                shutil.copystat(src, part)
            else:
                os.chmod(part, 0o666 & ~umask())
            os.fsync(out.fileno())
        noreplace.rename_noreplace(part, dst)
    except BaseException:
        if os.path.lexists(part):
            os.unlink(part)
        raise


def umask():
    mask = os.umask(0o077)
    os.umask(mask)
    return mask


def free(folder, name, taken):
    """into()'s new path for a photo that isn't on this disk"""
    return next(p for n in names(name) if not os.path.lexists(p := os.path.join(folder, n)) and not taken(p))


def into(src, folder, name=None, taken=None):
    """src into folder under its name, or the first numbered one free there; returns the new path. taken(path): whether a
    name is another photo's though nothing is there"""
    for candidate in names(name or os.path.basename(src)):
        dst = os.path.join(folder, candidate)
        if taken and taken(dst):
            continue
        try:
            exact(src, dst)
            return dst
        except FileExistsError:
            pass
