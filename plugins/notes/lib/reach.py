"""Where a command of Claude's would reach (#6069): `notes within -- COMMAND ARG…`, which the MCP server runs before a call
that would ask or be refused (config/mcp/free_folders.py; the folders are Access's, in NIGHTDRIVE_MCP_OPTIONS). It prints

    inside    every note and folder it names is in the folders Claude uses without asking
    enters    a move of a note from outside into one of them
    outside   anything else: also a note that isn't there and a command it doesn't know, so an answer never tells what
              there is outside

It reads the command as notes.py will: a change to a command's words there is a change here. What it lets through runs
under limit.py, so a mistake here can't reach outside either.
"""

import configparser
import json
import os
from pathlib import Path
from urllib.parse import unquote

import limit
import store
from store import NoteError


def note_in(who, free):
    """Whether the words name a note inside and no other: a title that also fits one outside names both."""
    try:
        found = store.matching(who)
        return bool(found) and all(limit.holds(p, free, store.ROOT) for p in found)
    except (NoteError, OSError):
        return False


def folder_in(name, free):
    """Whether a folder's name is of one inside, there already or made by the call."""
    import folders
    try:
        path = folders.checked(name, must_exist=False)
    except NoteError:
        return False
    return bool(path) and limit.holds(store.ROOT / path, free, store.ROOT)


def id_in(nid, free):
    """A note's id whose file needn't be there: where an undo puts it back."""
    return limit.holds(store.ROOT / nid, free, store.ROOT)


def after_dashes(rest):
    return rest[rest.index("--") + 1:] if "--" in rest else [a for a in rest if a != "--json"]


def flag(rest, name):
    return rest[rest.index(name) + 1] if name in rest[:-1] else ""


def trash_info(name):
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return data / "Trash/info" / f"{name}.trashinfo"


def trashed_from(name):
    """Where a thing in the trash was, by its .trashinfo (config/hypr/scripts/files › trashed_at)."""
    info = configparser.ConfigParser(interpolation=None, strict=False)
    info.read_string(trash_info(name).read_text(encoding="utf-8"))
    path = Path(unquote(info["Trash Info"]["Path"]))
    # files writes the real path: ~/Notes may be a link to a folder a sync keeps
    top = store.ROOT.resolve()
    return store.ROOT / path.relative_to(top) if path.is_relative_to(top) else path


def restored_in(names, free):
    try:
        return bool(names) and all("/" not in n and limit.holds(trashed_from(n), free, store.ROOT) for n in names)
    except (OSError, ValueError, KeyError, configparser.Error):
        return False


def of(argv, stdin, free):
    """inside, enters or outside, for `notes ARGV` with this text on stdin."""
    if not argv or not free:
        return "outside"
    command, rest = argv[0], argv[1:]
    words = [a for a in rest if a != "--json"]
    if command in ("list", "search", "create"):
        ok = folder_in(flag(rest, "--folder"), free)
    elif command in ("read", "append", "trash"):
        ok = note_in(" ".join(words), free)
    elif command == "rename":
        words = after_dashes(rest)
        ok = len(words) == 2 and note_in(words[0], free)
    elif command == "move":
        words = after_dashes(rest)
        ok = len(words) == 2 and note_in(words[0], free)
        if len(words) == 2 and folder_in(words[1], free):
            return "inside" if ok else "enters"
        ok = False
    elif command in ("correct", "change"):
        try:
            asked = json.loads(stdin)
            ok = isinstance(asked["note"], str) and note_in(asked["note"], free)
        except (ValueError, KeyError, TypeError):
            ok = False
    # The undos, by an id each
    elif command == "unappend":
        words = [w for w in words if w not in ("--expect", flag(rest, "--expect"))]
        ok = bool(words) and note_in(words[0], free)
    elif command == "unchange":
        ok = len(words) == 4 and words[0] == "--expect" and note_in(words[2], free)
    elif command == "unrename":
        words = after_dashes(rest)
        ok = len(words) == 3 and note_in(words[0], free) and id_in(words[1], free)
    elif command == "restore":
        ok = restored_in(after_dashes(rest), free)
    else:
        ok = False
    return "inside" if ok else "outside"


def main(rest, stdin):
    argv = rest[1:] if rest[:1] == ["--"] else rest
    print(of(argv, stdin(exact=True) if argv[:1] in (["correct"], ["change"]) else "", limit.chosen()))
