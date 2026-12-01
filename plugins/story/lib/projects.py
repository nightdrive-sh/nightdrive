"""Story's projects: each a folder in the stories folder (~/Documents/Stories, or $STORIES_DIR), with Overview.md (what
the story is), Characters/ (a file per character) and the story's own files, and .story.json, the order of its tree
(tree.py). The window's last project and the file open in each are kept in the state folder, not in the project, so a
project stays only the story's files."""

import json
import os
import re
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
    tmp = STATE.with_name(STATE.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, STATE)


def current():
    """The project the window had last, or the first there is; None without any."""
    names = project_names()
    last = read_state().get("project")
    return last if last in names else names[0] if names else None


def pick(name, file_id=None):
    """The window's project, and the file open in it, for next time."""
    project_path(name)
    state = read_state()
    state["project"] = name
    if file_id is not None:
        state.setdefault("open", {})[name] = file_id
    write_state(state)
    return {"project": name, "open": state.get("open", {}).get(name, "")}


def prefs(**given):
    """The window's own choices (the Claude pane shown or hidden), kept with its state; given ones (not None) set"""
    state = read_state()
    kept = state.get("prefs") if isinstance(state.get("prefs"), dict) else {}
    changed = {k: v for k, v in given.items() if v is not None}
    if changed:
        state["prefs"] = kept = dict(kept, **changed)
        write_state(state)
    return dict({"claude": "shown"}, **kept)


def list_projects():
    cur = current()
    return [dict(brief(n), current=n == cur, open=read_state().get("open", {}).get(n, "")) for n in project_names()]


def home(path):
    return str(path).replace(str(Path.home()), "~", 1)
