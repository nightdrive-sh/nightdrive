#!/usr/bin/python3 -I
"""The entries of a folder that Qt's FolderListModel leaves out, for Files' folder view (Folder.qml runs it):

  listing.py --wire FOLDER [--all]

FOLDER comes as Format.wire writes it ("%25" a "%", "%XX" a byte that isn't UTF-8), as Qt drops such a byte from
argv. FolderListModel decodes a name as UTF-8 and leaves out the file it then can't find: a Latin-1 name (an old USB
stick, a Windows zip) wasn't in the folder view at all (#4900). Without --all only such names are listed; with --all
(a folder whose own path isn't UTF-8, which FolderListModel can't open, or one on a network drive or with one's
mount point in it, where FolderListModel would hold up the window, #6171) every entry is.

One JSON line now and another each time the list changes (inotify: a file made, removed, renamed or written):

  {"folder": FOLDER, "there": whether it is a folder that is there, "rows": [{"name", "path", "dir", "size", "modified"}, …]}

and without --all, for the other files, whose rows are the model's, those made, moved in or written since, and the names
no longer there. The model watches the folder's entries, not what is written in them (a picture saved in place kept its
old time and thumbnail, #5785), and may lose a change that comes as it reads (sixteen pictures trashed at once stayed in
the list, #6176), so Folder.qml checks its rows against these:

  {"folder": FOLDER, "written": [row, …]}
  {"folder": FOLDER, "gone": [name, …]}

With no inotify to be had (the user's instances or watches all taken: every app, sandbox and test shares them) the
folder is compared every few seconds instead, until it can be watched. The model is as blind then (Qt's own fallback
sees names come and go, not a file changed), and stays so for as long as its window is open. So without --all a change
seen that way, and a chmod or a touch always, is told for it to read the folder again (#5848):

  {"folder": FOLDER, "changed": true}

and before all else, for a folder that is on a network drive through a link, as its path doesn't tell (#6171):

  {"folder": FOLDER, "drive": its mount point}

Rows as Folder.qml's have them ("modified" in ms). The JSON is ASCII, a name's bytes as its lone surrogates (cli.py
says why). Hidden names are listed too: the window leaves them out as its . says. When the folder goes a line says so,
and once one is there again (a build or a sync made it anew) it is told as at first, with "changed" for the model, whose
watch was the old one's (#6176). It ends on SIGTERM and with the window (PR_SET_PDEATHSIG, and a closed stdout on the
next print).
"""
import errno
import json
import os
import re
import signal
import stat
import sys
import threading
import time
from urllib.parse import unquote_to_bytes

for _lib in ("../../../config/quickshell/kit", "../../netdrive/lib"):
    sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), _lib))
import folderwatch  # noqa: E402
import rclonefs  # noqa: E402

QUIET = 0.15        # seconds without an event before the folder is read again: one read for a burst (a copy)
BURST = 1.0         # but no longer than this after its first: a file written on and on still shows as it grows
MASK = folderwatch.Tree.MASK
# What may change a file's row, or whether it has one
NAMED = (folderwatch.CLOSE_WRITE | folderwatch.CREATE | folderwatch.DELETE | folderwatch.MOVED_FROM
         | folderwatch.MOVED_TO)
# The folder itself deleted or moved, or the watch dropped
GONE = folderwatch.DELETE_SELF | folderwatch.MOVE_SELF | folderwatch.IGNORED
# The file systems that ask a server or another program (Mounts.qml has the same)
REMOTE = re.compile(r"(fuse\.(?!portal$).+|nfs4?|cifs|smb3|smbfs|9p|davfs|ceph|afs|autofs)$")
POLL = 2.0          # seconds between two looks at a folder that can't be watched
ANSWER = 0.5        # seconds a mount point in the folder has to answer: its row comes without its time otherwise
AGAIN = 3.0         # seconds between two tries at a drive that gives an error
# What a folder itself answers, not its drive: gone, no folder, not the user's to read; and a drive unmounted meanwhile
ITS_OWN = (errno.ENOENT, errno.ENOTDIR, errno.EACCES, errno.EPERM, errno.ENOTCONN)
REST_SHARE = 4      # after a slow read, a rest of this many times what it took (REST_MAX at most): a big folder on a
REST_MAX = 30.0     # drive that a copy fills changes all the time
POLL_SHARE = 20     # and at least this many times what a look took: a big or slow folder isn't read all the time


def odd(name):
    """A name FolderListModel can't show: not UTF-8"""
    try:
        name.decode("utf-8")
        return False
    except UnicodeDecodeError:
        return True


def mounted_in(folder):
    """The names in folder that are mount points, by the kernel's list"""
    here = os.path.realpath(folder)
    return {os.path.basename(p) for p in (os.fsencode(m[0]) for m in rclonefs.mounts()) if os.path.dirname(p) == here}


def drive_of(folder):
    """The network drive's mount point the folder is on, by way of a link too, or \"\""""
    m = rclonefs.mount_of(os.path.realpath(os.fsdecode(folder)))
    return m[0] if REMOTE.match(m[1]) else ""


def answering(path):
    """The stat of a mount point, or None when what is mounted there doesn't answer: the folder it is in is still listed"""
    got = []

    def ask():
        try:
            got.append(os.stat(path))
        except OSError:
            pass
    t = threading.Thread(target=ask, daemon=True)
    t.start()
    t.join(ANSWER)
    return got[0] if got else None


def row(folder, name, mount=False):
    """One entry as the window's row: what it points to for a link, as FolderListModel's QFileInfo has it; mount: it is
    a mount point"""
    path = os.path.join(folder, name)
    if mount:
        st = answering(path)
        return {"name": os.fsdecode(name), "path": os.fsdecode(path), "dir": st is None or stat.S_ISDIR(st.st_mode),
                "size": 0 if st is None or stat.S_ISDIR(st.st_mode) else st.st_size,
                "modified": int((time.time() if st is None else st.st_mtime) * 1000)}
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
    """The folder's entries FolderListModel leaves out (all of them with everything), sorted for a stable compare. A
    drive that gives an error (its server is gone) is asked until it answers: an empty list would say "Empty folder\""""
    while True:
        try:
            names = os.listdir(folder)
            break
        except OSError as e:
            if not everything or e.errno in ITS_OWN:
                return []
            time.sleep(AGAIN)
    mounts = mounted_in(folder) if everything else ()
    out = [row(folder, n, n in mounts) for n in sorted(names) if everything or odd(n)]
    return [r for r in out if r]


def emit(folder, found, key="rows"):
    """The folder too, so the window knows a line of the folder it left (a stopped helper's last) from its own"""
    print(json.dumps({"folder": os.fsdecode(folder), "there": os.path.isdir(folder), key: found}), flush=True)     # ASCII: a byte as \udcXX (#4721)


def watch(folder):
    """An inotify fd on folder, or None where it can't be watched (then main() polls)"""
    try:
        fd = folderwatch.instance()
    except OSError:
        return None
    try:
        folderwatch.add(fd, folder, MASK)
    except OSError:
        os.close(fd)
        return None
    return fd


def events(fd, timeout, named, touched):
    """(any event, the folder gone) within timeout seconds (None: wait for one); the names that came, went or were
    written go in named, those whose mode or time was set in touched"""
    got = folderwatch.read(fd, timeout)
    for _, name, mask, _ in got:
        for bits, names in ((NAMED, named), (folderwatch.ATTRIB, touched)):
            if mask & bits and name:
                names.add(name)
        if mask & folderwatch.OVERFLOW:
            touched.add(b"")        # some names weren't kept: the folder is read again whole
    return bool(got), any(mask & GONE for _, _, mask, _ in got)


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


def wait_for(folder):
    """Until the folder is there and can be read"""
    while True:
        try:
            os.scandir(folder).close()
            return
        except OSError:
            time.sleep(POLL)


def main(argv):
    if len(argv) < 2 or argv[0] != "--wire" or any(a not in ("--all",) for a in argv[2:]):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    folder = unquote_to_bytes(argv[1])
    everything = "--all" in argv[2:]
    folderwatch.end_with_parent()
    drive = "" if everything else drive_of(folder)
    if drive:
        print(json.dumps({"folder": os.fsdecode(folder), "drive": drive}), flush=True)
    follow(folder, everything)
    while True:
        wait_for(folder)
        follow(folder, everything, True)


def follow(folder, everything, anew=False):
    """Tells the folder's rows and its changes until it goes; anew: it has come back"""
    fd = watch(folder)
    seen = look(folder) if fd is None else None
    last = rows(folder, everything)
    emit(folder, last)
    if anew and not everything:
        emit(folder, True, "changed")
    if fd is None:
        fd, last = poll(folder, everything, last, seen)
    if fd is None:
        return
    while True:
        named, touched = set(), set()
        hit, gone = events(fd, None, named, touched)
        # A burst (a copy, an unzip): read once it is quiet
        end = time.monotonic() + BURST
        while hit and not gone and time.monotonic() < end:
            hit, gone = events(fd, QUIET, named, touched)
        if gone:
            os.close(fd)
            emit(folder, [])
            return
        start = time.monotonic()
        now = rows(folder, everything)
        took = time.monotonic() - start
        # With everything, any change is told, as the model tells it: a chmod is in no row, but the preview shows it
        if everything or now != last:
            emit(folder, now)
            last = now
        if not everything:
            found = {n: row(folder, n) for n in sorted(named) if not odd(n)}
            here = [r for r in found.values() if r]
            left = [os.fsdecode(n) for n, r in found.items() if not r]
            if here:
                emit(folder, here, "written")
            if left:
                emit(folder, left, "gone")
            if touched:
                emit(folder, True, "changed")
        elif took > ANSWER:
            time.sleep(min(took * REST_SHARE, REST_MAX))


if __name__ == "__main__":
    # The signal's own end, not a handler: Python would run one only once a call on a drive that doesn't answer returns,
    # and it would stay for as long (#6171). One rclone has begun to answer stays all the same: Folder.qml waits for none
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    try:
        sys.exit(main(sys.argv[1:]))
    except (BrokenPipeError, KeyboardInterrupt):
        sys.exit(0)
