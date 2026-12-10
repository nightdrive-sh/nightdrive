#!/usr/bin/env python3
"""A task's attachments (#3894): files kept in a folder beside the task's own file, `<list>/<task>.files/`.

Claude's screenshots and the files a task is about lived in /tmp, which a reboot or a clean empties, and a task that
named them lost them. attach() copies a file in, where it stays as long as the task: the folder moves with the task to
another list (cli.py's edit) and to the trash and back (store.py), and the Hub syncs it with the task's file
(config/hub/lib/tasks_rule.py). The folder's name ends `.files`, not `.ics`, so the window, the store and a CalDAV
sync (vdirsyncer reads only `*.ics` in a list's folder) don't take it for a task.

    cli.py attach [--json] ID FILE...       copies the files in; a name taken gets " 2" before its suffix
    cli.py attachments [--json] ID          the task's attachments: {name, path, size, image}
    cli.py detach [--json] ID NAME...       to the trash (Tasks' state folder), not unlinked
"""

import shutil
import unicodedata
from pathlib import Path

import store

SUFFIX = ".files"
MAX_BYTES = 50 * 1024 * 1024    # a file the Hub carries whole, every version kept: a screenshot, a PDF, not a video
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"}


def folder(path):
    """The attachments' folder of the task whose file is `path` (it may not exist)"""
    return Path(path).with_suffix(SUFFIX)


def listing(path):
    """[{name, path, size, image}] by name: the files in the task's folder; hidden ones (a copy half made) left out"""
    d = folder(path)
    if not d.is_dir():
        return []
    out = []
    for f in sorted(d.iterdir(), key=lambda p: p.name.lower()):
        if f.name.startswith(".") or not f.is_file() or f.is_symlink():
            continue
        out.append({"name": f.name, "path": str(f), "size": f.stat().st_size,
                    "image": f.suffix.lower() in IMAGES})
    return out


def counts(lists):
    """{folder: (how many attachments, "n:mtime")} of every task's folder in these lists, by one look at each list
    rather than one per task. The folder's mtime changes with a file added, removed or renamed in it, which a count
    alone misses. A folder that can't be read, or went meanwhile (a task trashed during the read), is left out: one
    such mustn't fail the read of every list."""
    out = {}
    for lst in lists:
        for d in Path(lst["path"]).glob("*" + SUFFIX):
            try:
                if d.is_dir():
                    n = sum(1 for f in d.iterdir() if not f.name.startswith(".") and f.is_file() and not f.is_symlink())
                    out[d] = (n, f"{n}:{d.stat().st_mtime_ns}")
            except OSError:
                continue
    return out


def mark(rows, loaded):
    """Each row its `attached` (a count) and `attached_sig`, from which the window reads a task's attachments again
    only when it changes, not on every read of the lists (#4769). rows are store.load()'s tasks (loaded), in order"""
    n = counts({lst["id"]: lst for lst, _, _ in loaded}.values())
    for r, (_, path, _) in zip(rows, loaded):
        r["attached"], r["attached_sig"] = n.get(folder(path), (0, ""))


def free_name(d, name):
    """name, or "name 2.png", "name 3.png" … when that is taken: an attachment never replaces another"""
    if not (d / name).exists():
        return name
    stem, ext = Path(name).stem, Path(name).suffix
    n = 2
    while (d / f"{stem} {n}{ext}").exists():
        n += 1
    return f"{stem} {n}{ext}"


def clean_name(name):
    """A file name the Hub takes (protocol.md: NFC, no leading dot, no control characters, ≤255 bytes). macOS writes
    "ä" in a screenshot's name as two characters (NFD), which the Hub refuses (#4566)."""
    name = unicodedata.normalize("NFC", name)
    name = "".join(ch for ch in name if ch >= " " and ch not in "/\\").strip().lstrip(".") or "file"
    while len(name.encode("utf-8")) > 200:
        stem, ext = Path(name).stem, Path(name).suffix
        # The stem keeps its first character: a name cut down to its extension would start with a dot, hidden
        name = stem[:-1] + ext if len(stem) > 1 else name[:-1]
    return name


def attach(path, files):
    """Copies each file into the task's folder; returns the names it got. Checks every file before copying any, so a
    wrong one leaves nothing half done."""
    srcs = []
    for f in files:
        src = Path(f).expanduser()
        if not src.is_file():
            raise ValueError(f"{f} isn't a file: nothing was attached.")
        if src.stat().st_size > MAX_BYTES:
            raise ValueError(f"{src.name} is over {MAX_BYTES // 1024 // 1024} MB, too big to keep with a task "
                             "(the Hub syncs it to every computer): nothing was attached.")
        srcs.append(src)
    if not srcs:
        raise ValueError("No file to attach.")
    copies, names = [], []
    try:
        # Copied before the lock, as a big file from a slow disk takes its time; hidden, so the Hub and the window skip it
        for src in srcs:
            copies.append(store.temporary(path.parent))
            shutil.copyfile(src, copies[-1])
        with store.locked():
            if not path.is_file():
                raise ValueError("The task was moved or trashed meanwhile: nothing was attached. Try again.")
            d = folder(path)
            d.mkdir(parents=True, exist_ok=True)
            for src, tmp in zip(srcs, copies):
                names.append(free_name(d, clean_name(src.name)))
                tmp.replace(d / names[-1])
    finally:
        for tmp in copies:
            tmp.unlink(missing_ok=True)
    return names


@store.locked()
def detach(path, names):
    """Moves the named attachments to Tasks' trash (store.TRASH, kept 30 days); the folder goes when it is empty"""
    d = folder(path)
    found = []
    for n in names:
        f = d / n
        if "/" in n or n.startswith(".") or not f.is_file():
            raise ValueError(f"The task has no attachment {n!r}: nothing was removed.")
        found.append(f)
    dest = store.TRASH / d.relative_to(store.DATA)
    dest.mkdir(parents=True, exist_ok=True)
    for f in found:
        to = dest / free_name(dest, f.name)
        shutil.move(str(f), to)
        to.touch()      # the trash's age counts from now
    tidy(path)
    return [f.name for f in found]


def tidy(path):
    """An empty attachments' folder away, so a task without attachments has none"""
    try:
        folder(path).rmdir()
    except OSError:
        pass


def move(old, new):
    """The attachments follow the task's file to another folder (a list, the trash, back)"""
    src, dest = folder(old), folder(new)
    if not src.is_dir() or src == dest:
        return
    if dest.exists():
        # A folder there already (a trashed task's, back again): its files join, none replaced
        for f in src.iterdir():
            shutil.move(str(f), dest / free_name(dest, f.name))
        src.rmdir()
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), dest)


def prune_trash(cutoff):
    """Attachments' folders in the trash older than the cutoff go, as the trashed tasks do"""
    for d in store.TRASH.glob(f"*/*{SUFFIX}"):
        for f in d.iterdir():
            if f.stat().st_mtime < cutoff:
                f.unlink(missing_ok=True)
        try:
            d.rmdir()
        except OSError:
            pass


# The commands -------------------------------------------------------------------------------------------------------

def _row(lst, task, extra):
    import cli   # here: cli imports this file
    from datetime import datetime
    r = cli.row(lst, task, datetime.now().replace(second=0, microsecond=0))
    r.update(extra)
    return r


def cmd_attach(a):
    lst, path, task = store.find(a.id)
    names = attach(path, a.files)
    if a.json:
        return _row(lst, task, {"attached": names, "attachments": listing(path)})
    return "Attached: " + ", ".join(names)


def cmd_attachments(a):
    lst, path, task = store.find(a.id)
    files = listing(path)
    if a.json:
        return _row(lst, task, {"attachments": files})
    return "\n".join(f["path"] for f in files) or "No attachments."


def cmd_detach(a):
    lst, path, task = store.find(a.id)
    names = detach(path, a.names)
    if a.json:
        return _row(lst, task, {"detached": names, "attachments": listing(path)})
    return "To the trash: " + ", ".join(names)


def add_commands(command):
    """The commands in cli.py's parser: command(name, fn) gives a subparser with --json"""
    c = command("attach", cmd_attach)
    c.add_argument("id")
    c.add_argument("files", nargs="+")
    command("attachments", cmd_attachments).add_argument("id")
    c = command("detach", cmd_detach)
    c.add_argument("id")
    c.add_argument("names", nargs="+")
