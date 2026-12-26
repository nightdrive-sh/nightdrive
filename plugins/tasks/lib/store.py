#!/usr/bin/env python3
"""The tasks on disk: a vdir (a folder per list, an .ics file per task, the list's name in its `displayname` file), the
layout vdirsyncer keeps a CalDAV calendar in, so a sync can be pointed at it later as it is.

Whatever reads a task to write it back holds locked() from the read to the write (#4691): the runs, the PMs, the window,
the timer and the Hub's sync change the tasks at once, and each write is of the whole file. Reading alone needs no lock,
as a write replaces the file. settle() belongs under it too: a change made in between would pass for this one's.

Every change keeps what it changed first (snapshot()) and what it left (settle()), and restore() puts the first back,
only while the files are still as the change left them: the undo of Claude's changes (mcp.json) and of the command's. A task moved to the trash goes to the state folder, out of the vdir, where a sync
wouldn't see it as a task any more.
"""

import contextlib
import json
import os
import re
import secrets
import shutil
import time
from pathlib import Path

import file_lock
from ics import Task

DATA = Path(os.environ.get("NIGHTDRIVE_TASKS_DIR")
            or Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "nightdrive/tasks")
# This computer's settings (projects' folders, PM sessions, land modes): ~/.config, unsynced. A tasks folder of its own
# (a test instance's NIGHTDRIVE_TASKS_DIR) gets its own beside it, so a test's projects never point at the real
# checkouts (#3870); NIGHTDRIVE_TASKS_CONFIG names one outright.
CONFIG = Path(os.environ.get("NIGHTDRIVE_TASKS_CONFIG")
              or (DATA.with_name(DATA.name + "-config") if os.environ.get("NIGHTDRIVE_TASKS_DIR")
                  else Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nightdrive/tasks"))
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "nightdrive/tasks"
UNDO = STATE / "undo"
TRASH = STATE / "trash"
DEFAULT = "Tasks"       # the list a task goes in when none is named, made on the first add
QUICK_MARK = "quick"    # the file that makes a folder the quick tasks' (quick.py), not a list
KEEP_UNDO = 200         # snapshots kept, the newest
KEEP_TRASH = 30 * 86400  # seconds a trashed task stays in the state folder


class NotFound(Exception):
    pass


@contextlib.contextmanager
def locked():
    """The tasks and Tasks' own settings and state files, one change at a time: `with store.locked():`, or
    `@store.locked()` on a function that is one. Held for the files only, never over ssh, git, a question, a
    notification or a command: everyone else waits (file_lock.py). one_run.starting is taken before it, never inside."""
    with file_lock.hold(STATE / "store.lock"):
        yield


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "list"


def write(path, text):
    """Atomically, with a hidden temporary name a sync skips"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = temporary(path.parent)
    try:
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def raw(path):
    """A file's text as it is, None when there is none: an undo puts back the bytes it kept, and read_text's newline
    translation would turn an iCalendar file's CRLF into LF"""
    if not path.is_file():
        return None
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def same(now, kept):
    """A file as a snapshot kept it. One kept before #4709 was read with its CRLF made LF: its LF text is the same"""
    if now == kept or now is None or kept is None:
        return now == kept
    return "\r" not in kept and now.replace("\r\n", "\n") == kept


def read_json(path):
    """A state file's object, read for a change to it: {} when there is none. One that is there but can't be read
    stops the change (#4699): read as {} and written back, it lost every landing remembered but the newest"""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise ValueError(f"{path} can't be read ({e}): nothing was changed.") from None
    try:
        got = json.loads(text)
    except ValueError:
        got = None
    if not isinstance(got, dict):
        raise ValueError(f"{path} is broken: nothing was changed. Mend it, or move it away to start it again.")
    return got


def kept(path):
    """A JSON file's object to go by: {} when there is none or it can't be read"""
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def keep(path, key, value):
    """One key of kept(path) set, or with None taken away: a project's (list's) setting on this computer, by the list's
    id. Under the caller's lock"""
    every = kept(path)
    if value is None:
        every.pop(key, None)
    else:
        every[key] = value
    write(path, json.dumps(every, ensure_ascii=False, indent=1) + "\n")


def temporary(folder):
    """A hidden name of this write's own: one for the file was shared by two writes at once, and the second failed"""
    return folder / f".{secrets.token_hex(8)}.tmp"


def is_quick(d):
    """The quick tasks' folder (quick.py, #4488): a vdir like a list's, so the Hub and undo take it as one, but no list:
    its marker file keeps it out of every list, Today and Companion's projects"""
    return (d / QUICK_MARK).is_file()


def lists():
    """[{id, name, path}] by name: every folder of DATA that isn't hidden, nor the quick tasks'"""
    if not DATA.is_dir():
        return []
    out = []
    for d in DATA.iterdir():
        if d.is_dir() and not d.name.startswith(".") and not is_quick(d):
            named = d / "displayname"
            try:
                name = named.read_text(encoding="utf-8").strip() if named.is_file() else ""
            except (OSError, ValueError):
                name = ""       # a name that can't be read leaves the folder's, not every list unread (#4676)
            out.append({"id": d.name, "name": name or d.name, "path": d})
    return sorted(out, key=lambda l: l["name"].lower())


def find_list(name, make=False):
    """A list by its id or name; make: a new one with that name when there is none.
    A rename keeps the folder, the list's id (lists.py), so a list's old name is still some list's id: the exact id
    comes first (the window gives it), then a name in any case, so a list called so now wins over an old name (#4693),
    and an id in any case last, which keeps the default list (id "tasks") reached by DEFAULT however it's renamed,
    and an old name reaching the list it was, rather than making a second one beside it"""
    want = (name or DEFAULT).strip()
    every = lists()
    for match in (lambda l: l["id"] == want, lambda l: l["name"].lower() == want.lower(),
                  lambda l: l["id"].lower() == want.lower()):
        for l in every:
            if match(l):
                return l
    if not make:
        raise NotFound(f"No list called {want!r}. The lists: " + (", ".join(l["name"] for l in every) or "none yet"))
    return make_list(want)


def make_list(name):
    """A new list's folder, named from its name, beside any other: an old list's folder keeps its id after a rename,
    so a free folder name is found, never an existing list taken for the new one (#4693)"""
    d = DATA / slug(name)
    while d.exists():
        d = d.with_name(d.name + "-1")
    write(d / "displayname", name + "\n")
    return {"id": d.name, "name": name, "path": d, "made": True}


# A file's text as parsed before in this process, by the text itself: a change reads every task several times (find,
# the tasks inside, the quick tasks), and `cli.py batch` does it for each of its tasks; parsing ~1600 files took
# ~220 ms each time (#4940). Keyed by the text, so a file written since is parsed again
_PARSED = {}


def parsed(text):
    t = _PARSED.get(text)
    if t is None:
        t = _PARSED[text] = Task(text)
    return t.copy()


def load(lst=None):
    """[(list, path, Task)] of every list, or of one; a file that isn't a VTODO (an event, a broken file) is skipped"""
    out = []
    for l in ([lst] if lst else lists()):
        # By name: the same order as the paths', in one folder, without comparing Path objects (#4940)
        for f in sorted(l["path"].glob("*.ics"), key=lambda f: f.name):
            try:
                out.append((l, f, parsed(f.read_text(encoding="utf-8", errors="replace"))))
            except (OSError, ValueError):
                continue
    return out


# A task's text that says it is done, looked for without parsing it. A folded line goes on after a space, so a note's own
# words are never at a line's start
_DONE = re.compile(r"^(?:STATUS:(?:COMPLETED|CANCELLED)\b|COMPLETED[:;])", re.M | re.I)
_INSIDE = re.compile(r"^RELATED-TO[^\n]*(?:\n[ \t][^\n]*)*", re.M | re.I)      # with the lines it is folded on


def load_open():
    """load() of the open tasks, and of the done ones inside them at any depth, which their counts need: what the window
    shows first (#6050). Most tasks of a list kept for long are done, and parsing them was most of load()'s time"""
    every = lists()
    order = {l["id"]: i for i, l in enumerate(every)}
    out, inner = [], {}      # inner: the done ones by the task they are inside
    for l in every:
        for f in l["path"].glob("*.ics"):
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
                if not _DONE.search(text):
                    out.append((l, f, parsed(text)))
                elif m := _INSIDE.search(text):
                    up = re.sub(r"\r?\n[ \t]", "", m[0]).rpartition(":")[2].strip()
                    inner.setdefault(up, []).append((l, f, text))
            except (OSError, ValueError):
                continue
    for _, _, up in out:         # grows on the way: those inside the ones that came
        for l, f, text in inner.pop(up.get("UID"), []):
            with contextlib.suppress(ValueError):
                out.append((l, f, parsed(text)))
    return sorted(out, key=lambda x: (order[x[0]["id"]], x[1].name))


def is_done(task):
    return task.get("STATUS").upper() in ("COMPLETED", "CANCELLED") or task.line("COMPLETED") is not None


def reopen(task):
    """Back among the open ones, as before it was ticked (`tasks undone`, a message to a done task's session)"""
    task.set("STATUS", "NEEDS-ACTION")
    task.remove("COMPLETED")
    task.remove("PERCENT-COMPLETE")


def find(uid):
    """A task by its number (#42 or 42, numbering.py), its UID, or by the start of one when only one task's starts so"""
    import numbering   # here: numbering.py reads the store
    by_number = numbering.find(uid)
    if by_number:
        return by_number
    # A whole UID, as the window gives it: its file, as Tasks names them, without reading every task (#4940)
    for l in lists():
        f = file_for(l, uid)
        try:
            task = parsed(f.read_text(encoding="utf-8", errors="replace")) if uid and f.is_file() else None
        except (OSError, ValueError):
            task = None
        if task is not None and task.get("UID") == uid:
            return l, f, task
    every = load()
    exact = [t for t in every if t[2].get("UID") == uid]
    if exact:
        return exact[0]
    near = [t for t in every if uid and t[2].get("UID").startswith(uid)]
    if len(near) == 1:
        return near[0]
    raise NotFound(f"No task with the id {uid!r}" + (" (more than one start so)" if near else "") + ": tasks list gives the ids.")


def path_for(lst, task):
    return file_for(lst, task.get("UID"))


def file_for(lst, uid):
    """Where a task of that UID is kept in lst, as Tasks names its files (one another app wrote may be named otherwise)"""
    name = re.sub(r"[^A-Za-z0-9@._-]", "_", uid or "") or "task"
    return lst["path"] / f"{name}.ics"


def snapshot(paths, made=None):
    """Keeps the files as they are now (None for one not there yet) and returns the id restore() takes. made: a list
    the change made, which its undo takes away again"""
    UNDO.mkdir(parents=True, exist_ok=True)
    sid = f"{time.time_ns():x}"
    files = [{"path": str(p.relative_to(DATA)),
              "before": raw(p)} for p in paths]
    if made:
        files.append({"path": str((made["path"] / "displayname").relative_to(DATA)), "before": None})
    write(UNDO / f"{sid}.json", json.dumps({"files": files}, ensure_ascii=False))
    for old in sorted(UNDO.glob("*.json"))[:-KEEP_UNDO]:
        old.unlink(missing_ok=True)
    return sid


def settle(sid, names=False):
    """After the change: the files as it left them (None for one it removed), so restore() can tell an edit made since.
    A list's name is left out, so a task added in a new list can be undone after the list is renamed, unless names:
    a change of the lists themselves (lists.py), whose undo mustn't write over a list made or renamed since"""
    snap = UNDO / f"{sid}.json"
    data = json.loads(snap.read_text(encoding="utf-8"))
    for f in data["files"]:
        if names or Path(f["path"]).name != "displayname":
            p = inside(f["path"])
            f["after"] = raw(p)
    write(snap, json.dumps(data, ensure_ascii=False))


def inside(rel, root=None):
    """A snapshot's path as the file it names, checked: list/file, links resolved, still in the tasks' folder (or the
    trash). The snapshot is a JSON file in the state folder, and anything that can write there (the user's own
    programs, an editor rule) could otherwise make an Undo write, unlink or rmtree any path the user can (#1925)."""
    root = (root or DATA).resolve()
    parts = Path(rel).parts if isinstance(rel, str) else ()
    if len(parts) != 2 or Path(rel).is_absolute() or any(x in (".", "..") for x in parts):
        raise NotFound(f"This undo names {rel!r}, not a file of the tasks: nothing was changed.")
    p = (root / rel).resolve()
    # Two levels below the root after resolving too: a list folder that is a link to the root itself would make the
    # rmtree of a list the rmtree of every list
    if not p.is_relative_to(root) or len(p.relative_to(root).parts) != 2:
        raise NotFound(f"This undo names {rel!r}, which leads out of the tasks' folder: nothing was changed.")
    return p


@locked()
def restore(sid):
    """Puts the files of a snapshot back as they were: a task added goes away, one done or moved is as before, one
    trashed comes back. Returns the paths. Refuses, changing nothing, when a file isn't as the change left it: an undo
    an hour later mustn't write over what the user did since (#1860)."""
    if not re.fullmatch(r"[0-9a-f]+", sid or "") or not (UNDO / f"{sid}.json").is_file():
        raise NotFound(f"Nothing to undo with {sid!r}: it is done already, or too old.")
    files = json.loads((UNDO / f"{sid}.json").read_text(encoding="utf-8"))["files"]
    # Every path checked before any is read or touched: one bad path leaves the whole snapshot undone
    paths = [(f, inside(f["path"]), inside(f["path"], TRASH)) for f in files]
    for f, p, _ in paths:
        if "after" in f and not same(raw(p), f["after"]):
            raise NotFound("The task has changed since, so the undo would lose that: nothing was changed. "
                           "Change it back by hand if need be.")
    import attach    # here: attach.py imports this file
    out, gone, made = [], [], []
    for f, p, trashed in paths:
        if f["before"] is None and p.name == "displayname":
            made.append(p)              # after the tasks: their attachments leave the list's folder first
        elif f["before"] is None:
            p.unlink(missing_ok=True)
            gone.append(p)
        else:
            write(p, f["before"])
            if trashed.is_file():
                trashed.unlink()
                attach.move(trashed, p)     # a trashed task's attachments come back with it
        out.append(p)
    # A task moved to another list and moved back: its attachments from where the undo took it to where it is again.
    # A task the undo took away altogether: its attachments to the trash, not lost with it.
    for p in gone:
        back = [q for q in out if q.name == p.name and q.is_file()]
        attach.move(p, back[0] if back else TRASH / p.relative_to(DATA.resolve()))
    for p in made:
        # The list the change made, unless a task has gone in it since
        if p.parent.is_dir() and not any(p.parent.glob("*.ics")) and not any(p.parent.glob("*" + attach.SUFFIX)):
            shutil.rmtree(p.parent)
    (UNDO / f"{sid}.json").unlink()
    return out


def save(path, task):
    task.touch()
    write(path, str(task))


def trash(path):
    """Out of the vdir, into the state folder for KEEP_TRASH; older ones go now"""
    dest = TRASH / path.relative_to(DATA)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), dest)
    os.utime(dest)   # the trash's age counts from now
    import attach    # here: attach.py imports this file
    attach.move(path, dest)     # its attachments go with it, and come back with it (restore)
    for f in attach.folder(dest).glob("*"):
        os.utime(f)
    cutoff = time.time() - KEEP_TRASH
    for old in TRASH.glob("*/*.ics"):
        if old.stat().st_mtime < cutoff:
            old.unlink(missing_ok=True)
    attach.prune_trash(cutoff)


def remove_list(lst):
    """A list's folder away, once its files are out of it (lists.py has trashed its tasks and kept the rest)"""
    d = lst["path"].resolve()
    if d.parent != DATA.resolve():
        raise NotFound(f"{lst['name']} isn't a folder of the tasks: nothing was removed.")
    shutil.rmtree(d)
