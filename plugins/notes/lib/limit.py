"""The folders Claude uses without asking (#6069; config/mcp/free_folders.py): whether a path is in them, and the limit a
call let through without a card runs under. store.py and folders.py ask limit.allows for every note and folder they name,
so such a call finds, counts and changes nothing outside, whatever its words have come to mean since it was let through.

A path is judged where it really is and as it is written, both: a link in an allowed folder to a note outside is
outside, and so is a link outside to a note in it, as renaming or trashing the link changes the outside.
"""

import json
import os
from pathlib import Path


def current():
    """The folders this call keeps to, by their paths in the notes' folder; None for no limit (the window, a terminal,
    a call the user allowed). A limit that can't be read allows nothing."""
    given = os.environ.get("NIGHTDRIVE_MCP_WITHIN")
    return None if given is None else named(given)


def chosen():
    """The folders Access lets Claude use freely, as run.environment gives Notes' choices."""
    try:
        options = json.loads(os.environ.get("NIGHTDRIVE_MCP_OPTIONS") or "{}")
    except ValueError:
        return []
    return named(json.dumps(options.get("folders"))) if isinstance(options, dict) else []


def named(text):
    try:
        found = json.loads(text)
    except ValueError:
        return []
    return [f for f in found if isinstance(f, str) and f] if isinstance(found, list) else []


def holds(path, folders, root):
    """Whether path (there or not, so also where a new note would go) is one of the folders or in one."""
    path = Path(path)
    if ".." in path.parts or not path.is_relative_to(root):
        return False
    try:
        real, top = path.resolve(), root.resolve()
    except (OSError, RuntimeError):     # a link in a circle
        return False
    for f in folders:
        own = Path(f)
        if ".." in own.parts or own.is_absolute() or not own.parts:
            continue
        # The folder itself must be a real one: a link of its name leads where the user never picked
        if (root / own).resolve() == top / own and path.is_relative_to(root / own) and real.is_relative_to(top / own):
            return True
    return False


def allows(path, root):
    folders = current()
    return folders is None or holds(path, folders, root)
