"""Story's projects: each a folder in the stories folder (~/Documents/Stories, or $STORIES_DIR), with Overview.md (what
the story is), Characters/ (a file per character) and the story's own files, and .story.json, the order of its tree
(tree.py). The window's last project and the file open in each are kept in the state folder, not in the project, so a
project stays only the story's files."""

import fcntl
import json
import os
import re
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(os.environ.get("STORIES_DIR") or Path.home() / "Documents" / "Stories")
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "nightdrive" / "story.json"
ORDER_FILE = ".story.json"
OVERVIEW = "Overview.md"
CHARACTERS = "Characters"
NAME_MAX = 120

OVERVIEW_TEXT = """# {name}

What this story is: its world, its tone, where it starts and where it is going. Claude reads this beside the
characters when it helps you write.
"""


# The folders this thread holds locked, and how deep: a command's lock and Tree.save's inside it. Per thread, as
# another thread's flock (an fd of its own) must wait as another process's does.
_local = threading.local()


@contextmanager
def locked(path):
    """One writer at a time over a file kept as JSON (#4795): the story's .story.json (tree.py, drafts.py) or the
    window's state, read and written back inside, so two commands at once don't lose what the other wrote. The lock is
    on the folder itself (flock), so a story gets no lock file of its own; taken again inside, it is already held (a
    second flock of this process's would wait for itself)."""
    key = os.path.realpath(path)
    _held = _local.__dict__.setdefault("held", {})
    if key in _held:
        _held[key][1] += 1
        try:
            yield
        finally:
            _held[key][1] -= 1
        return
    fd = os.open(key, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        _held[key] = [fd, 1]
        try:
            yield
        finally:
            del _held[key]
    finally:
        os.close(fd)


def write_json(path, data, indent=2, ensure_ascii=True):
    """path written whole: a temporary file of its own beside it (mkstemp, never a fixed name two writers share), then
    one rename"""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=indent, ensure_ascii=ensure_ascii) + "\n")
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


class StoryError(Exception):
    """A failure with words for the user: the command prints them and exits with 1."""


class Conflict(StoryError):
    """write's --expect didn't hold: exit status 3, so the window can tell it from any other failure."""


def clean_name(text, what="name"):
    """A title or a project's name as a file name: no slashes or control characters, no leading dot (a hidden file
    wouldn't show in the tree), the spaces squeezed."""
    name = re.sub(r"[/\\\x00-\x1f]", " ", text or "")
    name = re.sub(r"^[\s.]+", "", re.sub(r"\s+", " ", name))[:NAME_MAX].strip()
    if not name:
        raise StoryError(f"The {what} is empty.")
    return name


def project_names():
    if not ROOT.is_dir():
        return []
    return sorted((p.name for p in ROOT.iterdir() if p.is_dir() and not p.name.startswith(".")), key=str.casefold)


def project_path(name):
    """The project's folder: only one directly in the stories folder."""
    if not name or "/" in name or name.startswith(".") or not (ROOT / name).is_dir():
        raise StoryError(f"No story called {name!r} in {home(ROOT)} (story projects lists them).")
    return ROOT / name


def new_project(name):
    """A new project's folder with its Overview.md and Characters/, and its order: the overview first."""
    name = clean_name(name, "story's name")
    path = ROOT / name
    if os.path.lexists(path):
        raise StoryError(f"{home(path)} is there already.")
    path.mkdir(parents=True)
    (path / OVERVIEW).write_text(OVERVIEW_TEXT.format(name=name), encoding="utf-8")
    (path / CHARACTERS).mkdir()
    (path / ORDER_FILE).write_text(json.dumps({"version": 1, "tree": [{"id": OVERVIEW}, {"id": CHARACTERS}]},
                                              indent=2) + "\n", encoding="utf-8")
    return brief(name)


def brief(name):
    path = ROOT / name
    files = sum(1 for p in path.rglob("*.md") if not any(part.startswith(".") for part in p.relative_to(path).parts))
    return {"name": name, "path": str(path), "files": files}


def read_state():
    try:
        state = json.loads(STATE.read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    write_json(STATE, state)


@contextmanager
def changing_state():
    """The state read under the lock and written back after the block changed it: `pick`s the window runs as j and k
    go by and a `prefs` at once each keep the other's (#4795)"""
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with locked(STATE.parent):
        state = read_state()
        yield state
        write_state(state)


def current():
    """The project the window had last, or the first there is; None without any."""
    names = project_names()
    last = read_state().get("project")
    return last if last in names else names[0] if names else None


def pick(name, file_id=None):
    """The window's project, and the file open in it, for next time."""
    project_path(name)
    with changing_state() as state:
        state["project"] = name
        if file_id is not None:
            if not isinstance(state.get("open"), dict):
                state["open"] = {}
            state["open"][name] = file_id
    return {"project": name, "open": state.get("open", {}).get(name, "")}


def prefs(**given):
    """The window's own choices (the Claude pane shown or hidden), kept with its state; given ones (not None) set"""
    changed = {k: v for k, v in given.items() if v is not None}
    if not changed:
        state = read_state()
        kept = state.get("prefs") if isinstance(state.get("prefs"), dict) else {}
        return dict({"claude": "shown"}, **kept)
    with changing_state() as state:
        kept = state.get("prefs") if isinstance(state.get("prefs"), dict) else {}
        state["prefs"] = kept = dict(kept, **changed)
    return dict({"claude": "shown"}, **kept)


def list_projects():
    cur = current()
    return [dict(brief(n), current=n == cur, open=read_state().get("open", {}).get(n, "")) for n in project_names()]


def home(path):
    return str(path).replace(str(Path.home()), "~", 1)
