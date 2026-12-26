"""An entry of a list in Access that is one folder and no other (areas.py's `bound`, #6069): Notes' folders Claude uses
without asking. What the user ticked is that folder, so its name alone isn't enough: rename Shared to Old and make a new
Shared, and the new one was never allowed. Access keeps, beside the name, the folder's inode and the time it was made,
which a rename keeps, a new folder never has (ext4 gives a freed inode number out again, hence the time) and nothing
has to be written into the user's folder for. An entry whose folder isn't that one any more is stale: it allows
nothing, Settings says so, and ticking it again makes it the folder there now.
"""

import os
import subprocess
from pathlib import Path


def notes_root():
    return Path(os.environ.get("NOTES_DIR") or Path.home() / "Notes")   # plugins/notes/lib/store.py's ROOT


ROOTS = {"notes": notes_root}


def folder(kind, item):
    """The entry's folder, or None: one really there under that very name (a disk that ignores case would find another
    spelling too), with no link on the way, which could lead anywhere."""
    path = ROOTS[kind]()
    for part in Path(item).parts:
        try:
            if part in ("..", "/") or part not in os.listdir(path):
                return None
        except OSError:
            return None
        path = path / part
        if path.is_symlink() or not path.is_dir():
            return None
    return path


def identity(kind, item):
    """What tells the entry's folder from another of its name, "INODE:MADE"; None when it isn't there."""
    path = folder(kind, item)
    if path is None:
        return None
    try:
        # stat, as Python doesn't give the time a file was made; C, as some locales write its decimals with a comma
        out = subprocess.run(["stat", "--printf=%i:%.9W", "--", str(path)], capture_output=True, text=True, timeout=5,
                             env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 and out.stdout else None
