#!/usr/bin/env python3
"""Prints "changed" once an app's QML has changed and settled, for AppReload to reload the window then (#3821).

Quickshell's own watcher reloads on every write: a `git apply`, a checkout or `nightdrive update` rewriting twenty files
reloaded the window twenty times, each on a half-changed set (a file torn mid-write, a component newer than the file
using it). Most of those failed and kept what ran, some loaded and left the window on a mix of old and new files, and
the window could close. Here a change is reported only when

- the app's files have been quiet for QUIET seconds, so a burst of writes is one reload, on the finished set;
- and no git command is busy in the repo they live in (its index.lock: a checkout or pull between two files).

What counts: every .qml, .js and qmldir the app's folder reaches, following its links (kit/, Theme.qml), by the real
folder each is in; and a new one in a folder of the app's or the kit's own (a component added). A folder reached only
through a linked file (config/quickshell for Theme.qml) counts only for that file, or the desktop's other QML would
reload the app too. Folders are watched rather than files: a checkout replaces a file (unlink, create), which a watch
on the file itself loses.

Usage: reload_watch.py SHELL_DIR [SINCE]: SINCE (epoch seconds) is when the window's code was read; a file written
after it, during that reload, is reported once it settles, as it would have been to the watcher before.
inotify through ctypes, as Fedora has no inotify-tools by default (plugins/tasks/lib/watch.py). It ends with the window:
SIGTERM when its parent dies, and a closed stdout on the next print.
"""
import ctypes
import ctypes.util
import os
import select
import signal
import struct
import sys
import time

QUIET = 1.0         # seconds without a write before a burst is reported
LOCK_POLL = 0.25    # seconds between looks at a git lock still held
LOCK_STALE = 30     # seconds after which a lock is a crashed git's, left behind, and no longer waited for
EXTS = (".qml", ".js")
# IN_CLOSE_WRITE, IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE
MASK = 0x8 | 0x40 | 0x80 | 0x100 | 0x200
IN_ISDIR = 0x40000000
IN_IGNORED = 0x8000
EVENT = struct.Struct("iIII")       # wd, mask, cookie, len; then the name, len bytes
PR_SET_PDEATHSIG = 1


def code(name):
    """A file Quickshell reads as code: not an editor's swap file or backup, nor git's temporary"""
    return (name.endswith(EXTS) or name == "qmldir") and not name.startswith(".")


def scan(shell_dir):
    """({real folder: None for all its code, or the set of names that count}, [real paths of the code files])"""
    dirs, files = {}, []
    for d, subs, names in os.walk(shell_dir, followlinks=True):
        subs[:] = [s for s in subs if not s.startswith((".", "__"))]
        dirs[os.path.realpath(d)] = None
        for n in names:
            if not code(n):
                continue
            real = os.path.realpath(os.path.join(d, n))
            files.append(real)
            where, base = os.path.split(real)
            if dirs.get(where, set()) is not None:      # a folder reached only through linked files
                dirs.setdefault(where, set()).add(base)
    return dirs, files


def git_lock(path):
    """The index.lock of the git checkout path is in (a worktree's own), or None outside one"""
    d = path
    while d != os.path.dirname(d):
        dot = os.path.join(d, ".git")
        if os.path.isdir(dot):
            return os.path.join(dot, "index.lock")
        if os.path.isfile(dot):
            try:
                with open(dot) as f:
                    line = f.read().strip()
            except OSError:
                return None
            if line.startswith("gitdir:"):
                return os.path.join(os.path.normpath(os.path.join(d, line[7:].strip())), "index.lock")
            return None
        d = os.path.dirname(d)
    return None


def locked(lock):
    """A git command is writing: its lock is there, and new enough to be a running one's"""
    try:
        return time.time() - os.path.getmtime(lock) < LOCK_STALE
    except OSError:
        return False


class Watcher:
    def __init__(self, shell_dir):
        self.libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        self.shell_dir = shell_dir
        self.wds = {}       # wd: real folder
        self.dirs = {}
        self.rescan()

    def rescan(self):
        """Watches each folder the app reaches now; only adds, as watch.py explains (an IN_IGNORED loop otherwise)"""
        self.dirs, files = scan(self.shell_dir)
        have = set(self.wds.values())
        for d in self.dirs:
            if d not in have:
                wd = self.libc.inotify_add_watch(self.fd, os.fsencode(d), MASK)
                if wd >= 0:
                    self.wds[wd] = d
        return files

    def counts(self, folder, name, mask):
        names = self.dirs.get(folder, set())
        if names is not None:
            return name in names
        return code(name) or bool(mask & IN_ISDIR) and not name.startswith((".", "__"))

    def changes(self, timeout):
        """Whether a write that counts came within timeout seconds (None: wait for one)"""
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return False
        data = os.read(self.fd, 64 * 1024)
        hit, i, folders = False, 0, False
        while i < len(data):
            wd, mask, _, n = EVENT.unpack_from(data, i)
            name = data[i + EVENT.size:i + EVENT.size + n].rstrip(b"\0").decode("utf-8", "replace")
            i += EVENT.size + n
            if mask & IN_IGNORED:
                self.wds.pop(wd, None)
                continue
            folder = self.wds.get(wd)
            if folder is not None and self.counts(folder, name, mask):
                hit = True
                folders = folders or bool(mask & IN_ISDIR)
        if folders:
            self.rescan()   # a folder made in the app's: watched from now on
        return hit


def newer(path, since):
    """Changed after since; a file a checkout unlinks meanwhile is not: exists() then getmtime() raced it, and the
    FileNotFoundError ended the watcher at start (#4775)."""
    try:
        return os.path.getmtime(path) > since
    except OSError:
        return False


def main():
    shell_dir = sys.argv[1]
    since = float(sys.argv[2]) if len(sys.argv) > 2 else 0
    w = Watcher(shell_dir)
    w.libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM)
    lock = git_lock(os.path.realpath(shell_dir))
    # Written while the window was reloading, before this watcher was there: as if seen now
    pending = since > 0 and any(newer(f, since) for f in w.rescan())
    last = time.monotonic()
    while True:
        wait = max(0.0, last + QUIET - time.monotonic()) if pending else None
        if w.changes(wait):
            pending, last = True, time.monotonic()
            continue
        if not pending or time.monotonic() < last + QUIET:
            continue
        if lock and locked(lock):
            last = time.monotonic() - QUIET + LOCK_POLL     # git is still writing: look again shortly
            continue
        print("changed", flush=True)    # BrokenPipeError when the window has gone: the end
        pending = False


if __name__ == "__main__":
    try:
        main()
    except (BrokenPipeError, KeyboardInterrupt):
        sys.exit(0)
