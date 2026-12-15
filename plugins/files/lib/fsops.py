"""Files' changes to the file system: copying and moving into a folder, a new name, a new file or folder, and moving
back (the undo of a move or a rename). Plain Python, no Gio, so it runs and is tested anywhere; cli.py gives it its
commands and the window runs those (Ops.qml).

- Nothing is overwritten. A name already taken where a copy or move lands gets " (2)", " (3)"… before its suffix, as a
  copy pasted into its own folder does; a rename to a taken name is refused.
- A move is a rename where it can be (same disk): exact, and its undo too. Across disks it is a copy, then the
  original goes.
- A copy or move reports its progress (progress()), so a big one shows how far it is, and stops cleanly on SIGTERM
  (the toast's Stop): the file it was writing is removed, what was done stays done and is in the result for Undo.
- Each item is written under a hidden name (".NAME.….part") and renamed to its own only once whole, so a copy cut
  short in any way (killed, logged out, a full disk) leaves nothing that looks finished. One that fails is removed;
  those done before it stay in the result, with its "error", so Undo takes them back (as trash.trash does).
- What goes for good (a move's original) goes even where a folder in it is read-only (a Go module cache, an
  unpacked ISO): remove() gives such folders u+w first, as the user means them gone.
- Unlike `nightdrive files` (Claude's rules), this is the user's own hand: hidden files and folders outside home are
  theirs to move too. What the user can't write, the system refuses, and the error says so.
"""
import ctypes, errno, os, re, shutil, signal, stat, tempfile, time
from pathlib import Path

CHUNK = 1 << 20              # bytes read and written at a time: a progress line between chunks at most every TICK
TICK = 0.1                   # seconds between progress lines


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


class Refused(Exception):
    """A change that isn't made, in words for the toast."""


class Stopped(Exception):
    """SIGTERM came: what was done so far is in done."""


_stop = False


def _on_term(*_):
    global _stop
    _stop = True


def watch_stop():
    """From here on SIGTERM stops a copy between chunks instead of killing it mid-write."""
    signal.signal(signal.SIGTERM, _on_term)


def stopping():
    """SIGTERM came since watch_stop(): a long run of changes stops before its next one"""
    return _stop


def valid_name(name):
    name = (name or "").strip()
    if not name or name in (".", "..") or "/" in name or "\0" in name:
        raise Refused(f"“{name}” can't be a file's name.")
    return name


def numbered(name, n, is_dir=False):
    """name with " (n)" before its suffix: "photo (2).jpg", "backup (2).tar.gz"; a folder's at its end."""
    if n < 2:
        return name
    p = Path(name)
    stem, suffix = (name, "") if is_dir else (p.stem, p.suffix)
    if not is_dir and p.stem.endswith(".tar") and len(p.stem) > 4:     # ".tar.gz" stays together
        stem, suffix = p.stem[:-4], ".tar" + p.suffix
    return f"{stem} ({n}){suffix}"


def free_name(folder, name, is_dir=None):
    """name in folder, or the first numbered() one that isn't taken there."""
    folder = Path(folder)
    if is_dir is None:
        is_dir = (folder / name).is_dir() and not (folder / name).is_symlink()
    for n in range(1, 10000):
        candidate = numbered(name, n, is_dir)
        if not os.path.lexists(folder / candidate):
            return candidate
    raise Refused(f"Too many named {name} in {folder}.")


def size_of(path):
    """Bytes under path, links not followed: what a copy has to write."""
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        try:
            return path.lstat().st_size if not path.is_symlink() else 0
        except OSError:
            return 0
    total = 0
    for root, dirs, files in os.walk(path):
        for f in files:
            try:
                st = os.lstat(os.path.join(root, f))
                if stat.S_ISREG(st.st_mode):
                    total += st.st_size
            except OSError:
                pass
    return total


class Progress:
    """Counts bytes written and calls report(done, total, name) at most every TICK seconds."""

    def __init__(self, total, report):
        self.total, self.done, self.report, self.last = total, 0, report, 0.0

    def add(self, n, name):
        self.done += n
        now = time.monotonic()
        if self.report and now - self.last >= TICK:
            self.last = now
            self.report(self.done, self.total, name)


def _copy_file(src, dst, prog, fo=None):
    """One regular file, in chunks, its mode and times kept; fo: dst already open (a part made by mkstemp).
    Stopped or failed midway, the part written is removed."""
    try:
        with open(src, "rb") as fi, (fo or open(dst, "xb")) as out:
            while True:
                if _stop:
                    raise Stopped()
                buf = fi.read(CHUNK)
                if not buf:
                    break
                out.write(buf)
                prog.add(len(buf), src.name)
        shutil.copystat(src, dst)
    except BaseException:
        try:
            os.unlink(dst)
        except OSError:
            pass
        raise


def _copy_tree(src, dst, prog):
    """src (a file, a link or a folder) to dst, which doesn't exist yet. A link is copied as a link."""
    if src.is_symlink():
        os.symlink(os.readlink(src), dst)
    elif src.is_dir():
        os.mkdir(dst)
        for child in sorted(src.iterdir()):
            _copy_tree(child, dst / child.name, prog)
        shutil.copystat(src, dst)
    elif src.is_file():
        _copy_file(src, dst, prog)
    else:
        raise Refused(f"{src.name} isn't a file or a folder: it isn't copied.")


def _part_prefix(name):
    """The hidden part's prefix: "." and the name, cut so that the part's name stays within NAME_MAX (255 bytes)"""
    raw = name.encode("utf-8", "surrogateescape")[:200]
    return "." + raw.decode("utf-8", "ignore") + "."


def _copy_in(src, into, prog, name=None):
    """src copied into the folder into as name (src's own by default), " (2)" if taken there; its new path. It is written as a hidden part and
    renamed to its own name only once whole: stopped or failed, the part goes and nothing is left."""
    is_dir = src.is_dir() and not src.is_symlink()
    if src.is_symlink():                       # a link is made at once, whole or not at all
        dst = into / free_name(into, name or src.name)
        os.symlink(os.readlink(src), dst)
        return dst
    if not is_dir and not src.is_file():
        raise Refused(f"{src.name} isn't a file or a folder: it isn't copied.")
    if is_dir:
        part = Path(tempfile.mkdtemp(dir=into, prefix=_part_prefix(name or src.name), suffix=".part"))
    else:
        fd, part = tempfile.mkstemp(dir=into, prefix=_part_prefix(name or src.name), suffix=".part")
        part = Path(part)
    try:
        if is_dir:
            for child in sorted(src.iterdir()):
                _copy_tree(child, part / child.name, prog)
            shutil.copystat(src, part)
        else:
            _copy_file(src, part, prog, os.fdopen(fd, "wb"))
        # The name is picked now, not when the copy began: another may have taken it meanwhile
        dst = into / free_name(into, name or src.name, is_dir)
        os.rename(part, dst)
        return dst
    except BaseException:
        if os.path.lexists(part):
            remove(part)
        raise


def _writable(path):
    """u+rwx on path and every folder under it that lacks it (links not followed), so that rmtree can empty them"""
    def fix(p):
        try:
            mode = os.lstat(p).st_mode
            if stat.S_ISDIR(mode) and mode & stat.S_IRWXU != stat.S_IRWXU:
                os.chmod(p, stat.S_IMODE(mode) | stat.S_IRWXU)
        except OSError:
            pass                               # not the user's: rmtree says so
    fix(path)
    for root, dirs, _ in os.walk(path):        # top-down: a folder is fixed before os.walk lists it
        for d in dirs:
            fix(os.path.join(root, d))


def remove(path):
    """path gone for good: a file, a link, or a folder with all in it, read-only folders in it too (a Go module
    cache, an unpacked ISO), which get u+w on the way. trash.delete can use it as well."""
    path = Path(path)
    if path.is_dir() and not path.is_symlink():
        try:
            shutil.rmtree(path)
        except PermissionError:
            _writable(path)
            shutil.rmtree(path)
    else:
        path.unlink()



def _why(p, e, verb):
    """An item's failure in words for the toast"""
    if isinstance(e, Refused):
        return str(e)
    return f"{p.name} couldn't be {verb} ({getattr(e, 'strerror', None) or e})."


def _can_leave(p):
    """None, or why p can't be taken away from its folder (a read-only disk, a folder that isn't the user's): a move
    across disks asks before it copies, so it doesn't copy all only to find the original can't go"""
    if not os.access(p.parent, os.W_OK | os.X_OK):
        return f"{p.name} can't be moved away from {p.parent} (it isn't writable): copy it instead."
    return None


def _sources(paths, into):
    """The paths to copy or move into a folder, checked: each exists, none is the folder or holds it."""
    into = Path(into)
    if not into.is_dir():
        raise Refused(f"{into} isn't a folder.")
    real_into = into.resolve()
    out = []
    for p in paths:
        p = Path(p)
        if not os.path.lexists(p):
            raise Refused(f"{p.name} isn't there any more.")
        if p.is_dir() and not p.is_symlink():
            real = p.resolve()
            if real_into == real or real in real_into.parents:
                raise Refused(f"{p.name} can't go into itself.")
        out.append(p)
    return out


def _mounts():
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
            point = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), where[4])    # a space is \040 there
            out.append((point, what[0], what[1]))
    return out


def _btrfs(path, mounts):
    """The disk of the btrfs path is on, or None on another file system"""
    best = ("", "", "")
    for m in mounts:
        if (path == m[0] or path.startswith(m[0].rstrip("/") + "/")) and len(m[0]) >= len(best[0]):
            best = m
    return best[2] if best[1] == "btrfs" else None


def same_disk(paths, into):
    """Whether all paths are on the folder into's disk (file system): a drop moves there and copies elsewhere (#5028).
    The device numbers tell, but a btrfs gives each subvolume one of its own (/ and /home on Fedora), so there the
    disk mounted does. A link is where it is itself, not what it leads to."""
    try:
        dev = os.stat(into).st_dev
        others = [p for p in paths if os.path.lexists(p) and os.lstat(p).st_dev != dev]
    except OSError:
        return False
    if not others:
        return True
    mounts = _mounts()
    disk = _btrfs(os.path.realpath(into), mounts)
    return disk is not None and all(
        _btrfs(os.path.join(os.path.realpath(os.path.dirname(p)), os.path.basename(p)), mounts) == disk for p in others)


def copy(paths, into, report=None):
    """Copies paths into the folder into; {made: [new paths]}. A name taken there gets " (2)".
    Stopped: {made, stopped}. Failed after some were made: {made, error} (none made: Refused)."""
    srcs = _sources(paths, into)
    into = Path(into)
    prog = Progress(sum(size_of(p) for p in srcs), report)
    made = []
    for p in srcs:
        try:
            made.append(str(_copy_in(p, into, prog)))
        except Stopped:
            return {"made": made, "stopped": True}
        except (OSError, Refused) as e:
            if not made:
                raise Refused(_why(p, e, "copied"))
            return {"made": made, "error": _why(p, e, "copied")}
    return {"made": made}


def move(paths, into, report=None):
    """Moves paths into the folder into; {moved: [[new, old], …]}. One already there stays where it is.
    Stopped: {moved, stopped}. Failed after some were moved: {moved, error} (none moved: Refused)."""
    srcs = _sources(paths, into)
    into = Path(into)
    moved, slow = [], []

    def failed(why):
        if not moved:
            raise Refused(why)
        return {"moved": moved, "error": why}

    for p in srcs:
        if p.parent.resolve() == into.resolve():
            continue                          # cut and pasted where it is: nothing to do
        dst = into / free_name(into, p.name)
        try:
            os.rename(p, dst)
            moved.append([str(dst), str(p)])
        except OSError as e:
            if e.errno != errno.EXDEV:        # another disk: copied below
                return failed(f"{p.name} couldn't be moved ({e.strerror}).")
            slow.append(p)
    for p in slow:
        why = _can_leave(p)
        if why:
            return failed(why)
    if slow:
        prog = Progress(sum(size_of(p) for p in slow), report)
        for p in slow:
            try:
                dst = _copy_in(p, into, prog)
            except Stopped:
                return {"moved": moved, "stopped": True}
            except (OSError, Refused) as e:
                return failed(_why(p, e, "moved"))
            try:
                remove(p)
            except OSError as e:
                # The copy is whole and kept: the original's rest is what the user is told of
                moved.append([str(dst), str(p)])
                return {"moved": moved, "error": f"{p.name} was copied, but not all of it could be removed from "
                                                 f"{p.parent} ({e.strerror})."}
            moved.append([str(dst), str(p)])
    return {"moved": moved}


def _case_only(path, dst):
    """A change of case alone on a case-blind disk: dst is path itself under another case. Compared by lstat, so a
    link renamed to its target's name isn't taken for its target, which the rename would write over."""
    if path.name.lower() != dst.name.lower():
        return False
    try:
        a, b = os.lstat(path), os.lstat(dst)
    except OSError:
        return False
    return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)


def rename(path, name):
    """A new name in the same folder; {moved: [[new, old]]}. A taken name is refused."""
    path = Path(path)
    name = valid_name(name)
    if not os.path.lexists(path):
        raise Refused(f"{path.name} isn't there any more.")
    if name == path.name:
        return {"moved": []}
    dst = path.parent / name
    if os.path.lexists(dst) and not _case_only(path, dst):
        raise Refused(f"There is already a {name} here.")
    try:
        os.rename(path, dst)
    except OSError as e:
        raise Refused(f"{path.name} couldn't be renamed ({e.strerror}).")
    return {"moved": [[str(dst), str(path)]]}


def new(folder, name, is_dir):
    """A new empty file, or a folder; {made: [path]}. A taken name is refused."""
    folder = Path(folder)
    name = valid_name(name)
    dst = folder / name
    try:
        if is_dir:
            os.mkdir(dst)
        else:
            os.close(os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666))
    except FileExistsError:
        raise Refused(f"There is already a {name} here.")
    except OSError as e:
        raise Refused(f"{name} couldn't be made ({e.strerror}).")
    return {"made": [str(dst)]}


def move_back(pairs):
    """The undo of a move or rename: each [new, old] back to old, if it is still at new and old is free.
    {moved: [[old, new], …], left: [names not moved back]}."""
    moved, left = [], []
    for new_path, old in reversed(pairs):
        new_path, old = Path(new_path), Path(old)
        if not os.path.lexists(new_path) or os.path.lexists(old) or not old.parent.is_dir():
            left.append(new_path.name)
            continue
        try:
            os.rename(new_path, old)
        except OSError as e:
            if e.errno != errno.EXDEV or _can_leave(new_path):
                left.append(new_path.name)
                continue
            # Across disks: copied whole under a hidden name first, so a failed copy leaves nothing at old
            try:
                back = _copy_in(new_path, old.parent, Progress(0, None), old.name)
            except (OSError, Refused, Stopped):
                left.append(new_path.name)
                continue
            if back != old:                   # old was taken meanwhile: the copy isn't where Undo meant it
                remove(back)
                left.append(new_path.name)
                continue
            try:
                remove(new_path)
            except OSError:
                pass                          # back at old, whole; what is left at new is the user's to see
        moved.append([str(old), str(new_path)])
    return {"moved": moved, "left": left}
