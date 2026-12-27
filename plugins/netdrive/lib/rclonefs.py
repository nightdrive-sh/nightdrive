"""What a program that moves folders must know of an rclone mount (a network drive, or one the user mounted): Files'
fsops.py and trash.py ask here, and Claude's files_move.py.

A folder must not get another name while files under it are uploading. rclone renames the folder on the server first
and then its cache's files one by one (~500/s), and goes on uploading meanwhile, under the old name: those files stay
in a folder of the old name on the server, while the rename says it went well. A copy of 89 550 files left 7 947 in
its hidden .part folder so, and a move had then removed its original (#6171; seen again with a made-up drive in
plugins/files/lib/drivecopy_test.py). The mount answers nobody else for as long as the rename takes, either.
So a copy there writes each file under its final folder (Files' drivecopy.py), and a folder is renamed only once nothing
under it waits (settle) and no copy fills it (copying).
Only our own drives say what they have to upload: on an rclone mount the user made themselves a folder still uploading
is renamed as by any other program.
"""
import contextlib
import fcntl
import os
import re
import sys
import time

FSTYPE = "fuse.rclone"
DEVICE = "netdrive:"         # our drives' mount source (rclone's --devname, mountcmd.argv)
WAIT = 10                    # s: uploads this close to done are waited for: a small folder just copied, then renamed
PARTLY_KEPT = 60             # s
QUEUE_TIMEOUT = 15           # s: vfs/queue of 80 000 files is ~15 MB of JSON


class Uploading(Exception):
    """Files under the folder are still uploading, in words for the user"""


def mounts():
    """[(mount point, file system's type, what is mounted)], the later ones over the earlier"""
    try:
        with open("/proc/self/mountinfo", encoding="utf-8", errors="surrogateescape") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        head, _, tail = line.partition(" - ")
        where, what = head.split(), tail.split()
        if len(where) > 4 and len(what) > 1:
            out.append(tuple(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), s)      # a space is \040 there
                             for s in (where[4], what[0], what[1])))
    return out


def mount_of(path, table=None):
    """The (mount point, type, source) path is on, by its text alone: nothing asks the drive"""
    best = ("", "", "")
    for m in mounts() if table is None else table:
        if (path == m[0] or path.startswith(m[0].rstrip("/") + "/")) and len(m[0]) >= len(best[0]):
            best = m
    return best


def rclone_mount(path):
    """The rclone mount the thing at path is on (a link itself, not where it leads), or None"""
    table = mounts()
    if not any(m[1] == FSTYPE for m in table):
        return None                            # nearly everyone's every call: not a folder looked at
    path = os.path.abspath(path)
    m = mount_of(_real(path), table)
    return m if m[1] == FSTYPE else None


def _real(path):
    """path with the links before its last part followed: the thing itself, not what it leads to"""
    return os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))


def _notes():
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive-copying") if base else ""


@contextlib.contextmanager
def copying(path):
    """While a copy fills the folder path: said to the other programs that ask settle, in a file locked for as long as
    this process lives. A file being written is in no queue yet, so rclone doesn't tell of it."""
    folder = _notes()
    if not folder:
        yield
        return
    os.makedirs(folder, mode=0o700, exist_ok=True)
    note = os.path.join(folder, f"{os.getpid()}-{time.monotonic_ns()}")
    with open(note, "wb") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(os.fsencode(_real(os.path.abspath(path))))
        f.flush()
        try:
            yield
        finally:
            os.unlink(note)


def being_filled(path):
    """Whether a copy is filling the folder path, one in it or one it is in"""
    path = _real(path)
    folder = _notes()
    try:
        notes = os.listdir(folder) if folder else []
    except OSError:
        return False
    for n in notes:
        try:
            with open(os.path.join(folder, n), "rb") as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    continue                   # nobody holds it: its copy was killed
                except BlockingIOError:
                    to = os.fsdecode(f.read())
        except OSError:
            continue                           # over this moment
        if to and (to == path or to.startswith(path + "/") or path.startswith(to + "/")):
            return True
    return False


def not_whole(drive):
    """A copy into the drive failed partway: told by partly to every window of Files, one opened later too"""
    folder = _notes()
    if folder:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        with open(os.path.join(folder, f"{drive}.partly"), "w"):
            pass


def partly(drive, left):
    """Whether a copy into the drive wasn't whole. Forgotten a while after its queue (left: how many) is empty: the
    windows have said it by then"""
    note = os.path.join(_notes(), f"{drive}.partly")
    try:
        if left:
            os.utime(note)
        elif time.time() - os.stat(note).st_mtime > PARTLY_KEPT:
            os.unlink(note)
            return False
        return True
    except OSError:
        return False


def pending(path, mount):
    """How many files under path wait to upload or are uploading; None when rclone doesn't say (its remote control
    doesn't answer). A mount that isn't ours has none we know of: 0."""
    if not mount[2].startswith(DEVICE):
        return 0
    if os.path.dirname(__file__) not in sys.path:
        sys.path.append(os.path.dirname(__file__))
    import state                               # here: only for a folder on a drive
    d = {"name": mount[2][len(DEVICE):]}
    stats = (state.rc(d, "vfs/stats") or {}).get("diskCache")
    if stats is None:
        return None
    waiting = stats.get("uploadsInProgress", 0) + stats.get("uploadsQueued", 0)
    if not waiting:
        return 0
    queue = state.rc(d, "vfs/queue", timeout=QUEUE_TIMEOUT)
    if queue is None:                          # an rclone before 1.68 has no such call: any of the drive's may be here
        return waiting
    under = os.path.relpath(_real(path), mount[0]) + "/"
    try:
        under.encode()
    except UnicodeEncodeError:                 # not UTF-8, and JSON has U+FFFD for such a byte: any of the drive's again
        return waiting
    return sum(q.get("name", "").startswith(under) for q in queue.get("queue") or [])


def settle(path, wait=WAIT, stop=lambda: False):
    """Returns when the thing at path can get another name or folder: at once unless it is a folder on an rclone mount.
    Uploads under it are waited for a moment, then refused (Uploading)."""
    path = os.path.abspath(path)
    mount = rclone_mount(path)
    if not mount or os.path.islink(path) or not os.path.isdir(path):
        return                                 # one file rclone can rename: it stops its upload first
    name, drive = os.path.basename(path), os.path.basename(mount[0])
    end = time.monotonic() + wait
    none = 0
    while True:
        if being_filled(path):                 # each time: a copy may begin while the uploads are waited for
            raise Uploading(f"{name} is still being copied to {drive}: it can be moved or renamed once that is done.")
        n = pending(path, mount)
        none = none + 1 if n == 0 else 0
        if none == 2:                          # twice: a file closed this moment joins the queue a little later
            return
        if n == 0:
            time.sleep(0.2)
            continue
        if time.monotonic() >= end or stop():
            break
        time.sleep(0.5)
    if n is None:
        raise Uploading(f"{name} can't be moved or renamed now: {drive} doesn't say what it is still uploading.")
    raise Uploading(f"{name} is still uploading to {drive} ({n} file{'' if n == 1 else 's'} left): "
                    "it can be moved or renamed once that is done.")
