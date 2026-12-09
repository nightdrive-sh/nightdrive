"""Notes' side of the Hub (#3399): which files in ~/Notes travel, how a renamed note is known again, and the copy a
conflict leaves. The Hub client's rule (config/hub/lib/notes_rule.py) calls these; they are here, beside store.py and
rename.py, because they are Notes' own idea of a note: what its title is and how its file is named after it.

- What travels: notes (.md) and the pictures put in them (pictures.EXTS, #4141), nothing hidden. Folders aren't files,
  so an empty folder stays on its computer.
- A rename is a new file and a deletion on the Hub. A note's file follows its title, so the new file is either the same
  bytes (the window's refile) or the same text under another heading (`notes rename`): same() knows it by that, so an
  edit made meanwhile on another computer goes into the note's new name instead of bringing the old one back.
- A conflict that can't be settled keeps both: this computer's side becomes a note of its own beside the other,
  "Title (laptop).md", its heading saying the same, so the list tells them apart (copy()). The phone's is
  "Title (iPhone).md" the same way (#4074).
"""

import os
from pathlib import Path

import pictures
import rename
import store


def accept(path):
    """Whether a path in the collection is Notes': a note or a picture, nowhere hidden."""
    rel = Path(path)
    return store.visible(rel) and (rel.suffix == store.SUFFIX or rel.suffix.lower() in pictures.EXTS)


def is_note(path):
    return Path(path).suffix == store.SUFFIX


def text(data):
    return data.decode("utf-8", "replace")


def body(data):
    """The note without its heading line: what stays the same when only the title changes."""
    return rename.split_head(text(data))[3]


def head(data):
    return rename.split_head(text(data))[1]


def same(path, old, other, other_path):
    """Whether `other` (at other_path) is `old` (path's content) under another name: the same bytes, or, for a note,
    the same text under another heading. A note with nothing but a heading isn't known by its text: two of them say
    nothing alike."""
    if Path(path).suffix.lower() != Path(other_path).suffix.lower():
        return False
    if old == other:
        return True
    return is_note(path) and bool(body(old).strip()) and body(old) == body(other)


def moved(path, old, candidates, read):
    """Of candidates (paths new on one side), the one that is `old` moved there, or None. The same folder first, then
    the same bytes before the same text: a note moved to another folder keeps its name and its bytes."""
    folder = path.rpartition("/")[0]
    found = []
    suffix = Path(path).suffix.lower()
    for c in candidates:
        if c == path or Path(c).suffix.lower() != suffix:
            continue        # never the same (same): not read, as the candidates may be a whole first sync's (#4685)
        try:
            data = read(c)
        except OSError:
            continue
        if same(path, old, data, c):
            found.append((c.rpartition("/")[0] != folder, data != old, c))
    return min(found)[2] if found else None


def carried(path, old, moved_now, edit):
    """The text to put in the note's new name: `edit` (the other side's edit of the old name) when the note there is
    still `old` as it moved, under its new heading when only the heading changed with the move and the edit kept the
    old one. None when the moved note was edited too: then both are kept as without a move."""
    if moved_now == old:
        return edit
    if not (is_note(path) and is_note_data(old) and is_note_data(edit)) or body(moved_now) != body(old):
        return None
    if head(edit) != head(old):
        return edit         # retitled on both sides: the edit's title wins
    return rename.with_head(text(edit), head(moved_now)).encode("utf-8")


def is_note_data(data):
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def copy(root, path, data, device):
    """Writes this computer's side of a conflict as a file of its own beside path; returns its path in the
    collection. A note gets "(device)" after its title, in its heading too when it has one (else its title is its file
    name already), named as a new note is (store.new_path: "Plan (laptop) 2.md" when that is taken); a picture after
    its name."""
    full = Path(root, *path.split("/"))
    folder = full.parent
    folder.mkdir(parents=True, exist_ok=True)
    if is_note(path) and is_note_data(data):
        t = text(data)
        title = "%s (%s)" % (store.title_of(full, t), device)
        if head(data):
            t = rename.titled(t, title)[0]
        out = t.encode("utf-8")
        names = (store.new_path(title, folder) for _ in range(1000))
    else:
        out = data
        names = (folder / ("%s (%s)%s%s" % (full.stem, device, " %d" % n if n > 1 else "", full.suffix))
                 for n in range(1, 1000))
    for target in names:
        try:
            # "x": never over a file made meanwhile (the person saving a note of that name), the next name instead
            with open(target, "xb") as f:
                f.write(out)
            return target.relative_to(Path(root)).as_posix()
        except FileExistsError:
            continue
    raise OSError("no free name for a copy of %s" % path)


def remove(root, path):
    """Unlinks a note whose content is in its new name already (moved on another computer), and its folders left
    empty, as a move in Notes leaves none; the root stays."""
    full = Path(root, *path.split("/"))
    try:
        full.unlink()
    except FileNotFoundError:
        return
    top, d = os.path.realpath(root), os.path.realpath(full.parent)
    while d != top and d.startswith(top + os.sep):
        try:
            os.rmdir(d)
        except OSError:
            return
        d = os.path.dirname(d)
