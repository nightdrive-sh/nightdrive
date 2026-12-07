"""Files' own places, the sidebar's first group: folders in the order the user put them, kept in
~/.config/nightdrive/files/places.json ({"places": [path, ...]}). Until it is written, home and home's own folders
(places.standard). The second group, the bookmarks, stays GTK's (places.bookmarks), so the apps' Open dialogs list
them too: a quick place for a project's folders. A folder is dragged within a group or from one to the other (move).
"""
import json, os
from pathlib import Path

import places


def places_file():
    return places.config_home() / "nightdrive" / "files" / "places.json"


def paths():
    try:
        d = json.loads(places_file().read_text())
        if isinstance(d.get("places"), list):
            return [str(p) for p in d["places"] if isinstance(p, str) and p]
    except (OSError, ValueError, AttributeError):
        pass
    return [r["path"] for r in places.standard()]


def _save(ps):
    f = places_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps({"places": ps}, indent=2) + "\n")
    os.replace(tmp, f)


def rows():
    """[{name, path, glyph, missing}]: home is "Home", home's own folders keep their glyphs, the KNOWN ones theirs
    (places.known_glyph), any other a folder's"""
    home = str(Path.home())
    glyphs = {home: "house"}
    dirs = places.user_dirs()
    for key, glyph in places.XDG:
        if key in dirs:
            glyphs[str(dirs[key])] = glyph
    out = []
    drives = places.netdrives.mounted()   # a folder in one isn't looked at (places.missing)
    for p in paths():
        missing = places.missing(p, drives)
        out.append({"name": "Home" if p == home else Path(p).name or p, "path": p,
                    "glyph": "folder-x" if missing else glyphs.get(p) or places.known_glyph(p), "missing": missing})
    return out


def remove(path):
    """Takes path out of the first group; {removed: path}"""
    path = str(Path(path))
    _save([p for p in paths() if p != path])
    return {"removed": path}


def _spots():
    """[{path, group, next, line}]: every folder of the two groups, the one after it and a bookmark's line in GTK's file"""
    out = []
    marks = [(places._path_of(line), line) for line in places._lines()]
    for group, rows in (("places", [(p, "") for p in paths()]), ("bookmarks", [m for m in marks if m[0]])):
        for i, (path, line) in enumerate(rows):
            out.append({"path": path, "group": group, "next": rows[i + 1][0] if i + 1 < len(rows) else "", "line": line})
    return out


def _put(path, to, before):
    had = paths()
    own = [p for p in had if p != path]
    if to == "places":
        places.bookmark(path, False)
        own.insert(own.index(before) if before in own else len(own), path)
    else:
        places.bookmark_at(path, before)
    if own != had:              # until it differs, the group stays home's own folders (paths)
        _save(own)


def move(moved, to, before=""):
    """Puts the folders moved (a path or several, in their order) in group to ("places" or "bookmarks") before before (a
    folder of that group), or at its end, and out of the other group; {placed, to, before, added: those the sidebar
    didn't have, undo: the command that puts it back, when anything changed}. A bookmark keeps the name GTK's line gave it."""
    if to not in ("places", "bookmarks"):
        raise places.trash.Refused(f"No group {to}.")
    moved = list(dict.fromkeys(str(Path(p)) for p in ([moved] if isinstance(moved, (str, Path)) else moved)))
    before = str(Path(before)) if before else ""
    was = _spots()
    nexts = {s["path"]: s["next"] for s in was if s["group"] == to}
    while before in moved:      # dropped beside one of themselves: before the first one that stays
        before = nexts.pop(before, "")
    for path in moved:
        _put(path, to, before)
    had = {s["path"] for s in was}
    result = {"placed": moved, "to": to, "before": before, "added": [p for p in moved if p not in had]}
    if _spots() != was:
        spots = [s for s in was if s["path"] in moved]
        result["undo"] = ["place-back", json.dumps({"paths": moved, "spots": spots})]
    return result


def back(step):
    """A move's undo: each folder to the place it had, or out of the sidebar; {back: paths}. The others stay as they are
    now, so a change made since is kept."""
    step = json.loads(step)
    for path in step["paths"]:
        places.bookmark(path, False)
    own = [p for p in paths() if p not in step["paths"]]
    if own != paths():
        _save(own)
    for s in reversed(step["spots"]):       # the last first: the one after it is then in its place already
        if s["group"] == "places":
            own.insert(own.index(s["next"]) if s["next"] in own else len(own), s["path"])
            _save(own)
        else:
            places.bookmark_at(s["path"], s["next"], s["line"])
    return {"back": step["paths"]}
