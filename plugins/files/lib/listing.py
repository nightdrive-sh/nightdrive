#!/usr/bin/python3 -I
"""The entries of a folder that Qt's FolderListModel leaves out, for Files' folder view (Folder.qml runs it):

  listing.py --wire FOLDER [--all]

FOLDER comes as Format.wire writes it ("%25" a "%", "%XX" a byte that isn't UTF-8), as Qt drops such a byte from
argv. FolderListModel decodes a name as UTF-8 and leaves out the file it then can't find: a Latin-1 name (an old USB
stick, a Windows zip) wasn't in the folder view at all (#4900). Without --all only such names are listed; with --all
(a folder whose own path isn't UTF-8, which FolderListModel can't open) every entry is.

One JSON line now and another each time the list changes (inotify: a file made, removed, renamed or written):

  {"folder": FOLDER, "there": whether it is a folder that is there, "rows": [{"name", "path", "dir", "size", "modified"}, …]}

and without --all, for the other files (whose rows are the model's, which watches the folder's entries, not what is
written in them: a picture saved in place kept its old time and thumbnail, #5785), those written and closed since:

  {"folder": FOLDER, "written": [row, …]}

With no inotify to be had (the user's instances or watches all taken: every app, sandbox and test shares them) the
folder is compared every few seconds instead, until it can be watched. The model is as blind then (Qt's own fallback
sees names come and go, not a file changed), and stays so for as long as its window is open. So without --all a change
seen that way, and a chmod or a touch always, is told for it to read the folder again (#5848):

  {"folder": FOLDER, "changed": true}

Rows as Folder.qml's have them ("modified" in ms). The JSON is ASCII, a name's bytes as its lone surrogates (cli.py
says why). Hidden names are listed too: the window leaves them out as its . says. It ends when the folder goes (a
last line says so), on SIGTERM, and with the window (PR_SET_PDEATHSIG, and a closed stdout on the next print).
"""
import ctypes
import ctypes.util
import json
import os
import select
import signal
import stat
import struct
import sys
import time
from urllib.parse import unquote_to_bytes

QUIET = 0.15        # seconds without an event before the folder is read again: one read for a burst (a copy)
BURST = 1.0         # but no longer than this after its first: a file written on and on still shows as it grows
# IN_ATTRIB, IN_CLOSE_WRITE, IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE, IN_DELETE_SELF, IN_MOVE_SELF
MASK = 0x4 | 0x8 | 0x40 | 0x80 | 0x100 | 0x200 | 0x400 | 0x800
ATTRIB = 0x4                       # IN_ATTRIB
WRITTEN = 0x8                      # IN_CLOSE_WRITE
GONE = 0x400 | 0x800 | 0x8000      # the folder itself deleted or moved, or the watch dropped (IN_IGNORED)
EVENT = struct.Struct("iIII")      # wd, mask, cookie, len; then the name, len bytes
PR_SET_PDEATHSIG = 1
POLL = 2.0          # seconds between two looks at a folder that can't be watched
POLL_SHARE = 20     # and at least this many times what a look took: a big or slow folder isn't read all the time


def odd(name):
    """A name FolderListModel can't show: not UTF-8"""
    try:
        name.decode("utf-8")
        return False
    except UnicodeDecodeError:
        return True


def row(folder, name):
    """One entry as the window's row: what it points to for a link, as FolderListModel's QFileInfo has it"""
    path = os.path.join(folder, name)
    try:
        st = os.stat(path)
    except OSError:
        try:
            st = os.lstat(path)     # a broken link: still listed
        except OSError:
            return None             # gone meanwhile
    is_dir = stat.S_ISDIR(st.st_mode)
    return {"name": os.fsdecode(name), "path": os.fsdecode(path), "dir": is_dir,
            "size": 0 if is_dir else st.st_size, "modified": int(st.st_mtime * 1000)}


def rows(folder, everything):
    """The folder's entries FolderListModel leaves out (all of them with everything), sorted for a stable compare"""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    out = [row(folder, n) for n in sorted(names) if everything or odd(n)]
    return [r for r in out if r]


def emit(folder, found, key="rows"):
    """The folder too, so the window knows a line of the folder it left (a stopped helper's last) from its own"""
    print(json.dumps({"folder": os.fsdecode(folder), "there": os.path.isdir(folder), key: found}), flush=True)     # ASCII: a byte as \udcXX (#4721)


def watch(folder):
    """An inotify fd on folder, or None where it can't be watched (then main() polls)"""
    libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
    libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM)
    fd = libc.inotify_init1(os.O_CLOEXEC)
    if fd < 0:
        return None
    if libc.inotify_add_watch(fd, folder, MASK) < 0:
        os.close(fd)
        return None
    return fd


def events(fd, timeout, written, touched):
    """(any event, the folder gone) within timeout seconds (None: wait for one); the names written go in written, those
    whose mode or time was set in touched"""
    r, _, _ = select.select([fd], [], [], timeout)
    if not r:
        return False, False
    data = os.read(fd, 64 * 1024)
    gone, i = False, 0
    while i < len(data):
        _, mask, _, n = EVENT.unpack_from(data, i)
        for bit, names in ((WRITTEN, written), (ATTRIB, touched)):
            if mask & bit and n:
                names.add(data[i + EVENT.size:i + EVENT.size + n].rstrip(b"\0"))
        gone = gone or bool(mask & GONE)
        i += EVENT.size + n
    return True, gone


def look(folder):
    """What tells one state of the folder from another, by name; None when it can't be read (gone)"""
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    out = {}
    for name in names:
        path = os.path.join(folder, name)
        try:
            st = os.stat(path)
        except OSError:
            try:
                st = os.lstat(path)
            except OSError:
                continue
        out[name] = (st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    return out


def poll(folder, everything, last, seen):
    """Tells the changes to a folder that can't be watched until it can: the inotify fd, or None once it is gone; and
    the rows told last. seen: look()'s from before they were read"""
    took = 0.0
    while seen is not None:
        time.sleep(max(POLL, took * POLL_SHARE))
        # Tried before the look, so a change between the two is in one of them
        fd = watch(folder)
        start = time.monotonic()
        now = look(folder)
        took = time.monotonic() - start
        if now is None:
            if fd is not None:
                os.close(fd)
            emit(folder, [])
            break
        if now != seen:
            found = rows(folder, everything)
            if everything or found != last:
                emit(folder, found)
                last = found
            if not everything:
                emit(folder, True, "changed")
            seen = now
        if fd is not None:
            return fd, last
    return None, last


def main(argv):
    if len(argv) < 2 or argv[0] != "--wire" or any(a not in ("--all",) for a in argv[2:]):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    folder = unquote_to_bytes(argv[1])
    everything = "--all" in argv[2:]
    fd = watch(folder)
    seen = look(folder) if fd is None else None
    last = rows(folder, everything)
    emit(folder, last)
    if fd is None:
        fd, last = poll(folder, everything, last, seen)
    if fd is None:
        return 0
    while True:
        written, touched = set(), set()
        hit, gone = events(fd, None, written, touched)
        # A burst (a copy, an unzip): read once it is quiet
        end = time.monotonic() + BURST
        while hit and not gone and time.monotonic() < end:
            hit, gone = events(fd, QUIET, written, touched)
        if gone:
            emit(folder, [])
            return 0
        now = rows(folder, everything)
        # With everything, any change is told, as the model tells it: a chmod is in no row, but the preview shows it
        if everything or now != last:
            emit(folder, now)
            last = now
        if not everything:
            found = [r for r in (row(folder, n) for n in sorted(written) if not odd(n)) if r]
            if found:
                emit(folder, found, "written")
            if touched:
                emit(folder, True, "changed")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        sys.exit(main(sys.argv[1:]))
    except (BrokenPipeError, KeyboardInterrupt):
        sys.exit(0)
