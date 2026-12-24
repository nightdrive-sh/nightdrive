"""A rename that never writes over anything, for what moves the user's own files (Files, Photos): #5837. How it is imported
from outside the kit: folderwatch.py's first lines."""
import ctypes
import errno
import os

AT_FDCWD = -100
RENAME_NOREPLACE = 1
_libc = ctypes.CDLL(None, use_errno=True)


def rename_noreplace(src, dst):
    """src to dst, never over what is at dst"""
    fn = getattr(_libc, "renameat2", None)
    if fn is not None:
        if fn(AT_FDCWD, os.fsencode(src), AT_FDCWD, os.fsencode(dst), RENAME_NOREPLACE) == 0:
            return
        err = ctypes.get_errno()
        if err not in (errno.EINVAL, errno.ENOSYS):     # a disk without it (some network ones): checked by hand
            raise OSError(err, os.strerror(err), str(src))
    if os.path.lexists(dst):
        raise OSError(errno.EEXIST, os.strerror(errno.EEXIST), str(dst))
    os.rename(src, dst)
