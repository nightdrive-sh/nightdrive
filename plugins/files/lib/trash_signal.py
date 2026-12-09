"""files.trashed on Nightdrive's signal bus (docs/signals.md, Dashboard #3774): files moved to the trash through Files
(d, Delete, ⌘⌫, a drop on Trash) or `nightdrive files trash` (Claude's files_trash). The catalogue entry is in
../signals.json. Restoring, emptying and deleting for good send nothing.

Sent through `signals emit` as transfer_signal.py's, which never waits; with no bus nothing happens.
"""
import json
import os
import subprocess

import transfer_signal

NAMES_MAX = 10     # names in the signal: a folder's worth of files is told by its count


def data(paths, result):
    """What the signal says, or None when nothing went (all refused)."""
    names = result.get("names") or []
    if not result.get("trashed"):
        return None
    folders = {os.path.dirname(os.path.abspath(p)) for p in paths[:len(names)]}
    return {"count": len(names), "names": names[:NAMES_MAX], "folder": folders.pop() if len(folders) == 1 else ""}


def told(paths, result):
    d = data(paths, result)
    if d is None:
        return False
    try:
        subprocess.run([transfer_signal.command(), "emit", "files.trashed", "--json", json.dumps(d),   # ASCII: a name not in UTF-8 (#4721)
                        "--src", transfer_signal.SRC, "-q"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass
    return True
