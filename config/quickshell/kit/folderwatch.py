"""Folders followed with inotify, for whatever waits for files to change (Tasks, Photos, the Hub, Files, Deck's and the
downloads' signals, the controllers, AppReload): one place that knows the kernel's calls (#5837). Through ctypes, as Fedora
has no inotify-tools by default and a window shouldn't need a package for this.

- instance(), add(), remove() and read() are the calls, each failing with an OSError, for one with rules of its own.
- Tree follows a folder that may not be there yet and the folders in it that its folders() names.

Not in the kit's folder: append it to sys.path, never first, as the kit has modules of an app's names (drafts, region):

    sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/quickshell/kit"))
"""
import ctypes
import os
import select
import signal
import struct

# linux/inotify.h
MODIFY, ATTRIB, CLOSE_WRITE, MOVED_FROM, MOVED_TO = 0x2, 0x4, 0x8, 0x40, 0x80
CREATE, DELETE, DELETE_SELF, MOVE_SELF = 0x100, 0x200, 0x400, 0x800
OVERFLOW = 0x4000       # more happened than the kernel kept
IGNORED = 0x8000        # the watch is gone: its folder is, or it was taken away
ISDIR = 0x40000000
EVENT = struct.Struct("iIII")       # wd, mask, cookie, len; then the name, len bytes
READ_SIZE = 64 * 1024
PR_SET_PDEATHSIG = 1

libc = ctypes.CDLL(None, use_errno=True)


def _checked(got, path=None):
    if got < 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), path)
    return got


def instance(flags=0):
    """A new inotify fd; OSError when the user's are all taken (every app, sandbox and test shares them)"""
    return _checked(libc.inotify_init1(os.O_CLOEXEC | flags))


def add(fd, path, mask):
    """Watches path; its wd, the one it had when it was watched already"""
    return _checked(libc.inotify_add_watch(fd, os.fsencode(path), mask), path)


def remove(fd, wd):
    """Takes a watch away; one the kernel took already is no matter"""
    libc.inotify_rm_watch(fd, wd)


def read(fd, timeout=None):
    """[(wd, name in bytes, mask, cookie)] that came within timeout seconds (None: waits for one); [] when none did"""
    if not select.select([fd], [], [], timeout)[0]:
        return []
    data, out, i = os.read(fd, READ_SIZE), [], 0
    while i < len(data):
        wd, mask, cookie, n = EVENT.unpack_from(data, i)
        i += EVENT.size
        out.append((wd, data[i:i + n].rstrip(b"\0"), mask, cookie))
        i += n
    return out


def end_with_parent():
    """SIGTERM to this process when the one that started it (a window) dies, or now if it already has"""
    libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0)
    # The kernel says nothing of a death before that call, and Python takes a moment to get here (#5963). Who the parent
    # is now doesn't tell, as systemd or any subreaper may have taken this one in; stdout does: a process's files are
    # closed before its children are given away, and a pipe nobody reads any more is an error to poll
    out = select.poll()
    out.register(1, 0)
    if any(event & (select.POLLERR | select.POLLHUP) for _, event in out.poll(0)):
        os.kill(os.getpid(), signal.SIGTERM)


def nearest(path):
    """(the nearest folder above path that is there, the name in it that leads to path)"""
    up = os.path.dirname(path)
    while up != "/" and not os.path.isdir(up):
        up = os.path.dirname(up)
    return up, os.path.relpath(path, up).split(os.sep)[0]


def relevant(name):
    """A change a window would show: not a hidden temporary (`.x.ics.tmp`, a sync's `.x.hub-tmp`), whose rename into
    place is the event that counts"""
    return not name.startswith(".")


class Tree:
    """A folder and those in it that folders() names; the root alone unless a subclass says more"""
    MASK = CLOSE_WRITE | ATTRIB | MOVED_FROM | MOVED_TO | CREATE | DELETE | DELETE_SELF | MOVE_SELF

    def __init__(self, root):
        self.root = str(root)
        self.fd = instance()
        self.dirs = {}      # wd: path
        self.toward = None  # while there is no root: the name in the watched folder that leads to it

    def folders(self):
        """The paths to watch now, the root among them; best each before what is in it is read (setup)"""
        return [self.root]

    def add(self, path):
        try:
            self.dirs[add(self.fd, path, self.MASK)] = path
        except OSError:
            pass            # gone meanwhile, or not ours to read: the others are still watched

    def setup(self):
        """Watches the root and its folders() as they are now (True), or, while there is no root, the nearest folder
        above it that exists (False). To be called again when a folder came or went. A folder already watched keeps its
        watch: taking all away and adding them again would queue an IGNORED for each, which would come back here as a
        change, and again, without end."""
        if os.path.isdir(self.root):
            want = set()
            for path in self.folders():     # each as it is named: a folder read after it is watched misses none made meanwhile
                self.add(path)
                want.add(path)
            for wd, path in list(self.dirs.items()):
                if path not in want:        # moved away, or the folder above, watched while there was no root
                    remove(self.fd, wd)
                    del self.dirs[wd]
            return True
        up, self.toward = nearest(self.root)
        self.add(up)
        # The next folder made between the look and the watch sent no event: look again from there, or the root's
        # making would never be seen (#4540)
        return self.setup() if os.path.isdir(os.path.join(up, self.toward)) else False

    def events(self, timeout):
        """[(path, name, mask)] read within timeout seconds; [] when none came."""
        out = []
        for wd, name, mask, _ in read(self.fd, timeout):
            out.append((self.dirs.get(wd), name.decode("utf-8", "replace"), mask))
            if mask & IGNORED:
                self.dirs.pop(wd, None)
        return out
