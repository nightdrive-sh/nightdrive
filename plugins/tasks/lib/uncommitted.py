"""A run in a project's own folder that left its changes uncommitted (#4303): Ready only once they are committed.

A run in a worktree has Land for its commits (landing.py). One in the project's folder itself (worktrees off, a
folder that isn't the repo's checkout of Tasks' own) commits only with the user's permission, so it may say ✅ with
the commit still waiting: Ilmoituspalvelu's #4302 ended "✅ #4302 tehty devissä, odottaa committia ja julkaisua", and
Tasks showed it Ready. Here: the files the run itself wrote (its Edit, Write, MultiEdit and NotebookEdit calls in its
transcript) that git still shows as changed in that folder. Others' changes in a shared tree aren't the run's, and
don't count. A file changed only through a shell command isn't seen: the run's own tools are what its transcript says
for certain.

of() gives {count, folder, files} or None; Status.js's state shows such a run's Ready (or Finished) as Uncommitted,
in Needs you, and the user's Done asks first (cli.py's done, the window's TaskEdits, Companion's page).
"""
import json
import os
import subprocess
from pathlib import Path

import remote
import runs
import store
import worktree

WRITERS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SHOWN = 5           # files named in the row's field: the count says the rest
GIT_SECONDS = 5
TOUCHED = store.STATE / "touched.json"    # {transcript: [mtime_ns, size, [paths]]}, as work.py's LAST_LINES
TOUCHED_KEPT = 500

_status = {}        # top → set of changed paths, once per command: list reads many rows of one repo
_touched = None
_dirty = []


def of(task, last="", always=False):
    """The run's uncommitted files, or None. Looked at only for an open task Claude said is done (ready, or its last
    line a ✅; always: whatever it said, for Done's question) whose session works in a git folder here that isn't a
    worktree of Tasks'"""
    import track
    import work
    sid = task.get(work.SESSION)
    if not sid or not (always or track.ready(task) or last.startswith("✅")):
        return None
    where = runs.settings(sid).get("dir", "")
    if not where or remote.parse(where) or worktree.ours(where) or not os.path.isdir(where):
        return None
    top = _top(where)
    if not top:
        return None
    changed = _changed(top)
    if not changed:
        return None
    path = work.transcript(sid)
    mine = sorted(p for p in touched(path) if p in changed) if path else []
    if not mine:
        return None
    return {"count": len(mine), "folder": _home(top), "files": [os.path.relpath(p, top) for p in mine[:SHOWN]]}


def words(u):
    """"2 files uncommitted in ~/Projects/x" for Done's question"""
    n = u["count"]
    return f"{n} file{'' if n == 1 else 's'} uncommitted in {u['folder']}"


def _home(p):
    home = str(Path.home())
    return "~" + p[len(home):] if p == home or p.startswith(home + os.sep) else p


def _git(args, cwd):
    try:
        # No optional locks: a status refreshing the index takes index.lock in the live checkout, and another
        # session's commit at that moment would fail (#4709)
        r = subprocess.run(["git", "--no-optional-locks", *args], cwd=cwd, capture_output=True, timeout=GIT_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def _top(where):
    out = _git(["rev-parse", "--show-toplevel"], where)
    return os.path.realpath(out.strip()) if out and out.strip() else ""


def _changed(top):
    """Every path git shows as changed or new in the repo (untracked ones each, not their folder)"""
    if top not in _status:
        out = _git(["status", "--porcelain", "-z", "--untracked-files=all"], top) or ""
        paths, parts = set(), out.split("\0")
        i = 0
        while i < len(parts):
            entry = parts[i]
            i += 1
            if len(entry) < 4:
                continue
            paths.add(os.path.join(top, entry[3:]))
            if entry[0] in "RC":    # a rename's source follows it: not a file of the run's now
                i += 1
        _status[top] = paths
    return _status[top]


def touched(path):
    """The absolute paths the session's own tools wrote, from its transcript; kept on disk by its size and time"""
    try:
        st = os.stat(path)
    except OSError:
        return set()
    cache = _cache()
    hit = cache.get(path)
    if hit and hit[:2] == [st.st_mtime_ns, st.st_size]:
        return set(hit[2])
    found = set()
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                # Most lines are text and results: only a tool call with a path is parsed
                if '"tool_use"' not in line or ('"file_path"' not in line and '"notebook_path"' not in line):
                    continue
                found |= _paths(line)
    except OSError:
        return set()
    cache[path] = [st.st_mtime_ns, st.st_size, sorted(found)]
    if not _dirty:
        _dirty.append(True)
        import atexit
        atexit.register(_save)
    return found


def _paths(line):
    try:
        msg = json.loads(line).get("message") or {}
    except (ValueError, AttributeError):
        return set()
    out = set()
    for part in msg.get("content") or [] if isinstance(msg, dict) else []:
        if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") in WRITERS:
            given = (part.get("input") or {}).get("file_path") or (part.get("input") or {}).get("notebook_path")
            if isinstance(given, str) and os.path.isabs(given):
                out.add(os.path.realpath(given))
    return out


def _cache():
    global _touched
    if _touched is None:
        try:
            _touched = json.loads(TOUCHED.read_text())
        except (OSError, ValueError):
            _touched = {}
        if not isinstance(_touched, dict):
            _touched = {}
    return _touched


def _save():
    kept = dict(list(_touched.items())[-TOUCHED_KEPT:])
    try:
        TOUCHED.parent.mkdir(parents=True, exist_ok=True)
        tmp = TOUCHED.with_name(f".{TOUCHED.name}.{os.getpid()}")
        tmp.write_text(json.dumps(kept))
        os.replace(tmp, TOUCHED)
    except OSError:
        pass
