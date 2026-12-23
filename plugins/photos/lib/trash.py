"""Photos' own Trash (#3284): a hidden folder in the library, not the system's trash, so emptying that leaves it be.

  ~/Pictures/.photos-trash/files/NAME        the photo, under its own name (" (2)" when another has it)
                          /info/NAME.json    {"from": its path in the library, "deleted": "2026-12-23T01:27:00Z",
                                              "size": the photo's, in bytes}

A photo deleted DAYS days ago or earlier goes for good, by when it was deleted: `photos purge`, run daily by
nightdrive-photos-trash.timer whether the window is open or not. The info is written before the photo comes and goes after
it has left, so a run cut short leaves a photo that Trash knows of, or an info of nothing, never a photo lost.

~/Pictures may come from elsewhere (a sync, an archive unpacked into it), links and all, and the clean-up runs with nobody
watching. So nothing here goes through a link: a Trash whose folders are links is refused (library.trash_ok), and an info
is never read or written through one."""
import contextlib
import datetime
import errno
import json
import math
import os
import stat
import tempfile
import time

import library
import moves

DAYS = 30
DAY = 86400
STALE = 3600            # s an info may wait for its photo: a copy from another disk takes a while


def now():
    return time.time()


def _place(root, name=""):
    return os.path.join(root, library.TRASH, name)


def _info(root, name):
    return os.path.join(root, library.TRASH_INFO, f"{name}.json")


def said(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _size(path):
    """A photo's size, to know its info by; None of a linked one, whose own size isn't the photo's"""
    st = os.lstat(path)
    return st.st_size if stat.S_ISREG(st.st_mode) else None


def _write(f, origin, deleted, size):
    json.dump({"from": origin, "deleted": said(deleted), "size": size}, f)
    f.write("\n")
    f.flush()
    os.fsync(f.fileno())


def _load(root, name):
    """An info as it is written; {} when nothing readable tells"""
    try:
        # Not through a link, nor waiting for a pipe's other end
        fd = os.open(_info(root, name), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd) as f:
            got = json.load(f) if stat.S_ISREG(os.fstat(fd).st_mode) else {}
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def read(root, name):
    """(where it was, when it was deleted as a time) of a photo in the Trash; None when nothing readable tells, or what
    does is of another photo: two machines' Trashes synced into one can pair one's old info with the other's new photo"""
    got = _load(root, name)
    try:
        size = got.get("size")
        if size is not None and size != _size(_place(root, name)):
            return None
        t = datetime.datetime.fromisoformat(got["deleted"])
        if t.tzinfo is None:
            t = t.replace(tzinfo=datetime.timezone.utc)
        return str(got["from"]), t.timestamp()
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None


def _anew(root, name):
    """An info that starts the photo's days now, in place of what is there, not written into it: that could be a link"""
    fd, part = tempfile.mkstemp(dir=os.path.join(root, library.TRASH_INFO), prefix=".info-", suffix=".part")
    try:
        with os.fdopen(fd, "w") as f:
            _write(f, "", now(), _size(_place(root, name)))
        os.replace(part, _info(root, name))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(part)
        raise


def left(deleted):
    """The days until it goes: DAYS on the first, 1 on the last, 0 once the clean-up may take it"""
    return max(0, min(DAYS, math.ceil((deleted + DAYS * DAY - now()) / DAY)))


def _safe(origin, name):
    """Where to put it back: an info that leads out of the library, or into a hidden folder, is no place, and neither is
    one that would make the photo another kind of file (x/evil.desktop, where x is a folder linked in)"""
    parts, end = origin.split("/"), os.path.splitext(origin)[1].lower()
    ok = origin and "\0" not in origin and not any(p in ("", "..") or p.startswith(".") for p in parts) \
        and end in library.PHOTOS and end == os.path.splitext(name)[1].lower()
    return origin if ok else ""


def put(root, file):
    """The photo at file in the library into the Trash; its name there"""
    src = os.path.join(root, file)
    size = _size(src)
    library.trash_ok(root)
    os.makedirs(_place(root), mode=0o700, exist_ok=True)
    os.makedirs(os.path.join(root, library.TRASH_INFO), mode=0o700, exist_ok=True)
    for name in moves.names(os.path.basename(file), room=len(".json")):
        info = _info(root, name)
        try:
            with open(info, "x") as f:              # the name is this photo's from here on
                _write(f, file, now(), size)
        except FileExistsError:
            continue
        except OSError:                             # a full disk: no half an info left behind
            with contextlib.suppress(OSError):
                os.unlink(info)
            raise
        try:
            moves.exact(src, _place(root, name))
            return name
        except FileExistsError:                     # a photo whose info was lost
            os.unlink(info)
        except OSError:
            os.unlink(info)
            raise


def restore(root, name):
    """Back where it was, in a folder made anew if that has gone; its path in the library"""
    library.trash_ok(root)
    src = _place(root, name)
    os.lstat(src)
    known = read(root, name)
    origin = _safe(known[0], name) if known else ""
    folder, base = os.path.split(origin or name)
    os.makedirs(os.path.join(root, folder), exist_ok=True)
    dst = moves.into(src, os.path.join(root, folder), base)
    with contextlib.suppress(FileNotFoundError):
        os.unlink(_info(root, name))
    return os.path.relpath(dst, root)


def delete(root, name):
    """Gone for good"""
    library.trash_ok(root)
    os.unlink(_place(root, name))
    with contextlib.suppress(FileNotFoundError):
        os.unlink(_info(root, name))


def purge(root):
    """Deletes for good what was deleted DAYS days ago or earlier. Returns (the names gone, [(name, why)] of those that
    couldn't be). A photo that nothing tells of (put there by hand, its info lost) starts its days now"""
    gone, failed = [], []
    try:
        library.trash_ok(root)
    except OSError as e:
        return gone, [(library.HIDDEN, e.strerror)]
    try:
        names = os.listdir(_place(root))
    except (FileNotFoundError, NotADirectoryError):
        return gone, failed
    os.makedirs(os.path.join(root, library.TRASH_INFO), mode=0o700, exist_ok=True)
    for name in names:
        known = read(root, name)
        try:
            if name.startswith("."):        # a copy from another disk under way, or one that was cut short
                if os.lstat(_place(root, name)).st_ctime < now() - DAY:
                    os.unlink(_place(root, name))
            elif not known:
                _anew(root, name)
            elif known[1] + DAYS * DAY <= now():
                delete(root, name)
                gone.append(name)
        except OSError as e:
            if e.errno == errno.ENOENT:
                continue
            failed.append((name, e.strerror or str(e)))
    for end in os.listdir(os.path.join(root, library.TRASH_INFO)):      # infos of nothing, and those cut short
        info, name = os.path.join(root, library.TRASH_INFO, end), end.removesuffix(".json")
        ours = end.endswith(".json") or end.startswith(".info-") and end.endswith(".part")
        with contextlib.suppress(OSError):
            if ours and not os.path.lexists(_place(root, name)) and os.lstat(info).st_mtime < now() - STALE:
                os.unlink(info)
    return gone, failed
