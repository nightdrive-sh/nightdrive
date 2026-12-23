"""A photo's file from one place in the library to another, never over what is there: by a rename on the same disk, else
(a folder linked in from another one) as a copy that is whole before the original goes. Its own time stays, as a photo
without EXIF is dated by it. The primitives are Files' (plugins/files/lib/fsops.py)."""
import errno
import importlib.util
import os
import shutil
import tempfile
from pathlib import Path

FSOPS = Path(__file__).resolve().parents[2] / "files/lib/fsops.py"
NAME_MAX = 255          # bytes of a file's name


def _fsops():
    spec = importlib.util.spec_from_file_location("files_fsops", FSOPS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fsops = _fsops()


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
        fsops.rename_noreplace(src, dst)
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
        copy(src, dst)
        try:
            _named(dst)
        except OSError:         # the original stays, so its copy doesn't: each try would leave another
            os.unlink(dst)
            raise
        _gone(src, dst)


def _named(path):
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
                os.chmod(part, 0o666 & ~_umask())
            os.fsync(out.fileno())
        fsops.rename_noreplace(part, dst)
    except BaseException:
        if os.path.lexists(part):
            os.unlink(part)
        raise


def _umask():
    mask = os.umask(0o077)
    os.umask(mask)
    return mask


def into(src, folder, name=None):
    """src into folder under its name, or the first numbered one free there; returns the new path"""
    for candidate in names(name or os.path.basename(src)):
        dst = os.path.join(folder, candidate)
        try:
            exact(src, dst)
            return dst
        except FileExistsError:
            pass
