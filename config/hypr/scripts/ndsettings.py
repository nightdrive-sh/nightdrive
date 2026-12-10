#!/usr/bin/python3 -I
"""Nightdrive's shared settings (#3358, docs/sync.md): one home, ~/.config/nightdrive/settings/, a JSON file per area
(theme.json, bar.json), and one way to read and write them, so that `nightdrive sync` can later carry the folder as it is.

- A file is written the same way every time (keys sorted, two-space indent, a newline at the end), so a change is one
  readable line in sync's history. QML writes the same text (quickshell/NdSettings.qml's canonical()).
- A change is read-modify-write under a lock and lands with a rename, so a reader (Quickshell's FileView, Hyprland's
  corners.lua) never sees half a file and two of these writers never lose each other's key. QML can't take the lock: it
  reads the file again just before its write, which leaves a window of a few milliseconds (NdSettings.qml).
- An area's files from before (~/.local/state/theme-color …: LEGACY) are moved in the first time the area is read,
  and by `nightdrive update` (`migrate`). Repeatable: a key the new file already has wins, unless the old file is newer
  than it (the code before this wrote it since: the stable channel until the release that brings this), and the old
  file goes.
- A key that isn't set reads as missing: each program keeps its own defaults and checks the values it reads.
- Pilot: only the theme and the top bar live here so far; the rest of docs/sync.md's table follows. The folder is a
  git repository that `nightdrive sync` carries (ndsync.py, #3359). The per-machine overlay (machines/<machine>/)
  is still to come: it goes inside read() and update(), so their callers stay as they are.

Imported by the scripts beside it (theme; sys.path gets this folder) and config/mcp/status.py; the shell scripts and
QML run it as a command:

  ndsettings.py path [AREA]              the folder, or an area's file
  ndsettings.py get AREA [KEY]           the area as JSON ({} when empty), or a key's value (a string as it is, else
                                         JSON; nothing and exit 1 when it isn't set)
  ndsettings.py set AREA KEY=VALUE…      VALUE as JSON when it is that (80, true, ["a"]), else a string; KEY= unsets
  ndsettings.py migrate [AREA…]          moves the files from before into the folder (all areas without one); prints
                                         each it moved
"""
import contextlib
import copy
import fcntl
import json
import os
import re
import sys

AREA_RE = re.compile(r"^[a-z][a-z0-9-]*$")

# The files each area had before (#3358), under ~/.local/state: KEY -> (file, kind). kind: "text" (a line), "int",
# "json" (the whole file is the value) or "keys" (a JSON object whose keys are the area's: bar-items.json's hidden and
# order). Paths are HOME's, as the scripts that wrote them had them.
LEGACY = {
    "theme": {
        "color": ("theme-color", "text"),
        "look": ("nightdrive/theme-look.json", "json"),
        "name": ("nightdrive/theme-name", "text"),
    },
    "bar": {
        "opacity": ("bar-opacity", "int"),
        "icons": ("bar-icons", "text"),
        "highlight": ("bar-highlight", "text"),
        "icon_opacity": ("bar-icon-opacity", "int"),
        "hidden order": ("nightdrive/bar-items.json", "keys"),
    },
}


class SettingsError(Exception):
    """A request that can't be done (an unknown area name, a value that isn't an object), said for the user."""


def home():
    # Read at each call, not at import: the tests point HOME elsewhere
    return os.path.expanduser("~")


def folder():
    return os.path.join(home(), ".config/nightdrive/settings")


def path(area):
    if not AREA_RE.match(area or ""):
        raise SettingsError(f"not an area's name: {area!r}")
    return os.path.join(folder(), f"{area}.json")


def dumps(values):
    """The text a file holds: the same for the same values, whoever writes it."""
    return json.dumps(values, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


@contextlib.contextmanager
def _locked():
    # Outside the folder, which becomes a git repository that syncs: the lock is this machine's own
    lock = os.path.join(home(), ".local/state/nightdrive/settings.lock")
    os.makedirs(os.path.dirname(lock), exist_ok=True)
    with open(lock, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _load(area):
    try:
        with open(path(area)) as f:
            v = json.load(f)
    except (OSError, ValueError):
        return {}
    return v if isinstance(v, dict) else {}


def _write(area, values):
    p = path(area)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.tmp{os.getpid()}"
    with open(tmp, "w") as f:
        f.write(dumps(values))
    os.replace(tmp, p)


def _legacy_files(area):
    return [os.path.join(home(), ".local/state", f) for f, _ in LEGACY.get(area, {}).values()]


def _old_value(file, kind):
    """(found, value) from a file from before; a broken one reads as not found (its readers took it as unset too)."""
    try:
        with open(file) as f:
            text = f.read()
    except OSError:
        return False, None
    try:
        if kind == "text":
            return bool(text.strip()), text.strip()
        if kind == "int":
            return True, int(text.strip())
        v = json.loads(text)
        return isinstance(v, dict), v
    except ValueError:
        return False, None


def _migrate(area):
    """Moves an area's files from before into its file; the caller holds the lock. Returns the files moved."""
    old = [(keys, os.path.join(home(), ".local/state", f), kind) for keys, (f, kind) in LEGACY.get(area, {}).items()]
    old = [o for o in old if os.path.lexists(o[1])]
    if not old:
        return []
    values = _load(area)
    try:
        since = os.path.getmtime(path(area))
    except OSError:
        since = None
    for keys, file, kind in old:
        found, v = _old_value(file, kind)
        if not found:
            continue
        # Written after the area's file: by the code before this one (a switch to the stable channel and back), so
        # it is the user's latest choice
        newer = since is not None and os.path.getmtime(file) > since
        if kind == "keys":
            for k in keys.split():
                if k in v and (newer or k not in values):
                    values[k] = v[k]
        elif newer or keys not in values:
            values[keys] = v
    _write(area, values)
    # Only once the new file holds them: a failed write above leaves the old files where they were
    for _, file, _ in old:
        os.remove(file)
    return [file for _, file, _ in old]


def migrate(areas=None):
    """Moves the files from before of the areas given (default: all) into the folder, which it makes too (QML's
    FileView can't). Returns the files moved."""
    os.makedirs(folder(), exist_ok=True)
    moved = []
    with _locked():
        for area in areas or LEGACY:
            moved += _migrate(area)
    return moved


def read(area):
    """The area's values as a dict ({} when it has none yet or its file is broken)."""
    if any(os.path.lexists(f) for f in _legacy_files(area)):
        migrate([area])
    return _load(area)


def get(area, key, default=None):
    return read(area).get(key, default)


def update(area, changes):
    """Sets the keys of changes in the area's file, None unsetting one; the other keys stay as they are, a newer
    Nightdrive's among them. changes may be a function of the values now that returns them, for a change that depends
    on what is there (theme set's one key of the look), read under the same lock. Written only when something changed.
    Returns the values now."""
    with _locked():
        _migrate(area)
        values = _load(area)
        if callable(changes):
            changes = changes(copy.deepcopy(values))   # a copy: values must stay as read, to tell a change
        new = dict(values)
        for k, v in changes.items():
            if v is None:
                new.pop(k, None)
            else:
                new[k] = v
        if new != values or not os.path.exists(path(area)):
            _write(area, new)
    return new


def _parse(value):
    try:
        return json.loads(value)
    except ValueError:
        return value


def main(args):
    if args[:1] == ["path"] and len(args) <= 2:
        print(path(args[1]) if len(args) == 2 else folder())
    elif args[:1] == ["get"] and len(args) in (2, 3):
        values = read(args[1])
        if len(args) == 2:
            print(dumps(values), end="")
        elif args[2] in values:
            v = values[args[2]]
            print(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
        else:
            return 1
    elif args[:1] == ["set"] and len(args) >= 3:
        changes = {}
        for a in args[2:]:
            k, eq, v = a.partition("=")
            if not eq or not k:
                raise SettingsError(f"KEY=VALUE, not {a!r}")
            changes[k] = _parse(v) if v else None
        update(args[1], changes)
    elif args[:1] == ["migrate"]:
        for file in migrate(args[1:] or None):
            print(f"moved {file.replace(home(), '~', 1)}")
    else:
        print(__doc__.split("\n\n")[-1], file=sys.stderr, end="")
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SettingsError as e:
        sys.exit(f"ndsettings: {e}")
