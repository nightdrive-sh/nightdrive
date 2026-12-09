"""The trash, freedesktop.org's way, so Files, Nautilus and `gio trash` share it: a file goes to Trash/files and a
NAME.trashinfo beside it in Trash/info says where it was and when it went. Home's disk uses ~/.local/share/Trash;
another disk (a USB stick) its own .Trash-UID at its top, where the info's path is relative to that top, so the
stick's trash goes with it.

A trashed thing is named by its info file's full path (an id), which tells the trash and the name apart: restore and
delete take those, and Undo keeps them. Nothing here follows a link: a link is trashed as the link.
"""
import datetime, os, shutil
from pathlib import Path
from urllib.parse import quote, unquote_to_bytes

from fsops import Refused, free_name, numbered


def home_trash():
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Trash"


def mount_point(path):
    """The top of the disk path is on: the last folder up from it on the same device."""
    path = Path(os.path.abspath(path))
    dev = path.lstat().st_dev
    while path.parent != path:
        try:
            if path.parent.lstat().st_dev != dev:
                return path
        except OSError:
            return path
        path = path.parent
    return path


def trash_for(path):
    """(trash folder, topdir or None) for path: home's trash when it is on home's disk, else its disk's own."""
    home = home_trash()
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    if Path(path).lstat().st_dev == home.stat().st_dev:
        return home, None
    top = mount_point(path)
    uid = os.getuid()
    shared = top / ".Trash"
    # The spec's shared .Trash/UID: only when .Trash is a real folder with the sticky bit, else .Trash-UID
    if shared.is_dir() and not shared.is_symlink() and shared.stat().st_mode & 0o1000:
        return shared / str(uid), top
    return top / f".Trash-{uid}", top


# A name in the trash with ".trashinfo" after it must fit a file name (255 bytes); " (999)" may come on it too
NAME_ROOM = 255 - len(".trashinfo") - len(" (999)")


def _fit(name, is_dir):
    """name cut to fit NAME_ROOM, its suffix kept: the info file's Path= keeps the whole one, so restore and the
    listing still have it."""
    if len(os.fsencode(name)) <= NAME_ROOM:
        return name
    p = Path(name)
    stem, suffix = (name, "") if is_dir or len(os.fsencode(p.suffix)) > 16 else (p.stem, p.suffix)
    cut = os.fsencode(stem)[:NAME_ROOM - len(os.fsencode(suffix))]
    try:
        name.encode()
    except UnicodeEncodeError:
        return os.fsdecode(cut) + suffix          # not UTF-8 anyway: cut by bytes (#4721)
    # UTF-8: a character cut in half is left out, as a stray byte would be refused on a FAT stick's trash
    return cut.decode(errors="ignore") + suffix


def _write_info(info_dir, name, origin):
    """Claims name in the trash with its info file (O_EXCL, so two at once never take the same); False if taken."""
    when = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    # The path's bytes, escaped (the spec's way): a name that isn't UTF-8 (surrogateescape) stays as it is (#4721).
    # Made before the file, so a failure leaves no empty info behind.
    text = f"[Trash Info]\nPath={quote(os.fsencode(origin), safe='/')}\nDeletionDate={when}\n"
    try:
        fd = os.open(info_dir / f"{name}.trashinfo", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w") as f:
        f.write(text)
    return True


def _refuse_kept(path):
    """Home, the folders above it, and the trash (or a folder it is in) never go to the trash, whoever asks: the window
    asks first for home's own folders, but this holds for a drop, a script or a slip too. A link is judged as itself,
    not as where it points."""
    real = Path(os.path.realpath(path.parent)) / path.name
    home = Path(os.path.realpath(Path.home()))
    trash = Path(os.path.realpath(home_trash()))
    if real == home:
        raise Refused("Home can't go to the trash.")
    if home.is_relative_to(real):
        raise Refused(f"{path.name} holds your home: it can't go to the trash.")
    if trash.is_relative_to(real):
        raise Refused(f"{path.name} holds the trash: it can't go to the trash.")
    if real.is_relative_to(trash):
        raise Refused(f"{path.name} is in the trash already.")


def trash_one(path):
    """Moves one path to its trash; the id (info file) it has there."""
    path = Path(os.path.abspath(path))
    if not os.path.lexists(path):
        raise Refused(f"{path.name} isn't there any more.")
    _refuse_kept(path)
    trash, top = trash_for(path)
    files, info = trash / "files", trash / "info"
    try:
        files.mkdir(parents=True, exist_ok=True, mode=0o700)
        info.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as e:
        raise Refused(f"{path.name} can't go to the trash on that disk ({e.strerror}).")
    origin = str(path) if top is None else str(path.relative_to(top))
    is_dir = path.is_dir() and not path.is_symlink()
    base = _fit(path.name, is_dir)
    for n in range(1, 1000):
        name = numbered(base, n, is_dir)
        if not os.path.lexists(files / name) and _write_info(info, name, origin):
            break
    else:
        raise Refused(f"The trash has too many named {path.name}.")
    try:
        os.rename(path, files / name)
    except OSError as e:
        (info / f"{name}.trashinfo").unlink()
        raise Refused(f"{path.name} couldn't go to the trash ({e.strerror}).")
    return str(info / f"{name}.trashinfo")


def trash(paths):
    """{trashed: [ids], names: [their names]}: stops at the first that can't go, keeping those that went (and their
    Undo). An OSError that isn't a Refused (a full disk, a name the trash can't take) stops it the same way."""
    ids = []
    try:
        for p in paths:
            try:
                ids.append(trash_one(p))
            except OSError as e:
                raise Refused(f"{Path(p).name} couldn't go to the trash ({e.strerror or e}).")
    except Refused as e:
        if not ids:
            raise
        return {"trashed": ids, "names": [Path(p).name for p in paths[:len(ids)]], "error": str(e)}
    return {"trashed": ids, "names": [Path(p).name for p in paths]}


def read_info(info_file):
    """(where it was, when it went: "YYYY-MM-DDTHH:MM:SS") from an info file; a relative path is the disk's."""
    origin, when = None, ""
    for line in Path(info_file).read_text(errors="replace").splitlines():
        if line.startswith("Path="):
            # Bytes, as _write_info escapes them: one that isn't UTF-8 named as Python names the file (#4721)
            origin = os.fsdecode(unquote_to_bytes(line[5:]))
        elif line.startswith("DeletionDate="):
            when = line[13:]
    if origin is None:
        raise Refused(f"{Path(info_file).name} says nothing of where it was.")
    if not origin.startswith("/"):
        trash = Path(info_file).parent.parent
        top = trash.parent.parent if trash.parent.name == ".Trash" else trash.parent
        origin = str(top / origin)
    return origin, when


def _parts(item_id):
    info = Path(item_id)
    if info.suffix != ".trashinfo" or info.parent.name != "info":
        raise Refused(f"{info.name} isn't in a trash.")
    return info, info.parent.parent / "files" / info.name[:-len(".trashinfo")]


def restore(ids):
    """Each back where it was; {restored: [paths], left: [names that couldn't]}. One whose place is taken now goes back
    beside it with " (2)", as Nautilus does, rather than staying away."""
    restored, left = [], []
    for item_id in ids:
        try:
            info, files = _parts(item_id)
            origin, _ = read_info(info)
            target = Path(origin)
            target.parent.mkdir(parents=True, exist_ok=True)
            if os.path.lexists(target):
                target = target.parent / free_name(target.parent, target.name)
            os.rename(files, target)
            info.unlink()
            restored.append(str(target))
        except (OSError, Refused):
            left.append(Path(item_id).name[:-len(".trashinfo")])
    return {"restored": restored, "left": left}


def _ours(mount, home, uid):
    """A disk whose trash we look into: where removable disks mount, anything under home (a network drive, #4720:
    trash_for puts a file trashed there in that disk's own trash), and a mount point the user owns. Not every mount:
    /proc, /sys and an autofs one would only cost a look, or wake up."""
    if mount.startswith(("/run/media/", "/media/", "/mnt/")):
        return True
    if mount == home or mount.startswith(home.rstrip("/") + "/"):
        return True
    try:
        return os.stat(mount).st_uid == uid
    except OSError:
        return False


def trashes(mounts=None):
    """Home's trash and those of the disks mounted now that have one of this user's."""
    out = [home_trash()]
    uid = os.getuid()
    if mounts is None:
        try:
            with open("/proc/self/mounts") as f:
                mounts = [line.split()[1].replace("\\040", " ") for line in f]
        except OSError:
            mounts = []
    home = os.path.realpath(Path.home())
    for m in mounts:
        if not _ours(m, home, uid):
            continue
        for t in (Path(m) / f".Trash-{uid}", Path(m) / ".Trash" / str(uid)):
            if t not in out and t.is_dir():
                out.append(t)
    return out


def listing():
    """Every trashed thing, newest first: [{id, name, origin, deleted, size, dir, path}]."""
    rows = []
    for t in trashes():
        info = t / "info"
        if not info.is_dir():
            continue
        for f in info.glob("*.trashinfo"):
            files = t / "files" / f.name[:-len(".trashinfo")]
            if not os.path.lexists(files):
                continue
            try:
                origin, when = read_info(f)
                st = files.lstat()
            except (OSError, Refused):
                continue
            is_dir = files.is_dir() and not files.is_symlink()
            rows.append({"id": str(f), "name": Path(origin).name, "origin": origin, "deleted": when,
                         "size": 0 if is_dir else st.st_size, "dir": is_dir, "path": str(files)})
    rows.sort(key=lambda r: r["deleted"], reverse=True)
    return rows


def count():
    return len(listing())


def _writable(folder):
    """u+rwx on every folder of folder the user owns, so rmtree can empty it: a Go module cache is read-only (555).
    Its links are left as they are (chmod would change where they point)."""
    uid = os.getuid()

    def own(p):
        st = os.lstat(p)
        if st.st_uid == uid and (st.st_mode & 0o700) != 0o700:
            os.chmod(p, st.st_mode | 0o700)
    own(folder)
    for root, dirs, _ in os.walk(folder):
        for d in dirs:
            p = os.path.join(root, d)
            if not os.path.islink(p):
                try:
                    own(p)
                except OSError:
                    pass


def _remove(files):
    if not os.path.lexists(files):
        return
    if files.is_dir() and not files.is_symlink():
        try:
            shutil.rmtree(files)
        except PermissionError:
            _writable(files)
            shutil.rmtree(files)
    else:
        files.unlink()


def delete(ids):
    """For good, from the trash: {deleted: n}, and left (names) and error (the first's reason) when some couldn't
    be: one that can't doesn't stop the rest, so Empty empties what it can."""
    n, left, error = 0, [], ""
    for item_id in ids:
        try:
            info, files = _parts(item_id)
            _remove(files)
            info.unlink(missing_ok=True)
            n += 1
        except (OSError, Refused) as e:
            name = Path(item_id).name.removesuffix(".trashinfo")
            left.append(name)
            if not error:
                why = e.strerror if isinstance(e, OSError) and e.strerror else str(e)
                error = f"{name}: {why}"
    out = {"deleted": n}
    if left:
        out["left"], out["error"] = left, error
    return out


def empty():
    """Every trash emptied for good: {deleted: n}."""
    return delete([r["id"] for r in listing()])
