"""A note's pictures (#4162): since #4141 a picture put in the text is copied into the note's folder and linked relative
to it (![](cat.png)), so a note moved to another folder or to the trash must take them along, or its links break and
the picture is left behind as clutter.

- move: a picture in the note's own folder that no other note links goes with it (into the new folder, its name
  numbered when taken there by other bytes); any other picture stays where it is and the link is written to reach it
  from the new folder. The move back (the undo) does the same the other way.
- trash: the pictures in the note's own folder that no other note links go to the trash with it, so Undo (restore)
  puts them all back together.

Only links that are relative paths are touched: a web address, an absolute path and ~/… reach the same file from any
folder. A link to a file that isn't there stays as it is.
"""

import filecmp
import os
import re
from pathlib import Path

import limit
import store

# As the editor reads a picture (kit/LiveMarkdown.js IMAGE): ![alt](path "title"), the path without spaces
IMAGE = re.compile(r'!\[([^\]\n]*)\]\(([^)\s]+)((?:\s+"[^"]*")?)\)')
EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif", ".heic", ".svg")
# As kit/markdown_image.py writes a link: the characters a Markdown link's path can't hold as they are
ESCAPE = {c: "%%%02X" % ord(c) for c in " ()<>[]%\t"}
PERCENT = re.compile(r"%([0-9A-Fa-f]{2})")


def local(src, folder):
    """A relative link's file as a normalised path (not resolved: a link stays a link), or None for one that reaches
    the same file from anywhere (a web address, /…, ~/…)."""
    if re.match(r"[a-z][a-z0-9+.-]*:", src, re.I) or src.startswith(("/", "~")):
        return None
    # Only %XX: unquote would also take a "+" for a space
    path = PERCENT.sub(lambda m: chr(int(m.group(1), 16)), src)
    return Path(os.path.normpath(folder / path))


def link(path, folder):
    rel = Path(os.path.relpath(path, folder)).as_posix()
    return "".join(ESCAPE.get(c, c) for c in rel)


def linked(text, folder):
    """The pictures a text links (relative links only), by their normalised paths."""
    return {p for m in IMAGE.finditer(text) if (p := local(m.group(2), folder)) is not None}


def own(note, text, skip=()):
    """The pictures that are the note's alone: files in its own folder, not links, linked by no other note (skip: the
    note's other paths, as its new one after a move)."""
    folder = note.parent
    mine = {p for p in linked(text, folder)
            if p.parent == folder and p.suffix.lower() in EXTS and p.is_file() and not p.is_symlink()}
    if not mine:
        return set()
    for other in store.all_paths(everywhere=True):
        if other == note or other in skip or other.is_symlink():
            continue
        try:
            mine -= linked(text_of(other), other.parent)
        except OSError:     # gone since the walk: it links nothing now (#4784)
            continue
        if not mine:
            break
    return mine


def free(folder, src):
    """Where src goes in folder: its own name, or "name 2.ext" … when another file has it (case aside, as
    store.names_in says). A file there with the same bytes is the place: nothing to copy. A link never is, as it may
    lead to src itself, which carry then deletes."""
    stem, ext = os.path.splitext(src.name)
    taken = store.names_in(folder)
    for n in range(1, 10000):
        p = folder / (src.name if n == 1 else f"{stem} {n}{ext}")
        if os.path.lexists(p):
            if not p.is_symlink() and p.is_file() and filecmp.cmp(p, src, shallow=False):
                return p
        elif p.name.casefold() not in taken:
            return p
    raise store.NoteError(f"No free name for {src.name} in {folder}.")


def carry(old, new, text):
    """After the note's file moved from old to new: its own pictures moved beside it and its links written to reach
    every picture from there. The text is written back only if a link changed, its time kept so the move doesn't make
    it the newest note. The answer: the pictures moved, as {from, to} paths relative to the notes' folder."""
    if new.is_symlink() or old.parent == new.parent:
        return []
    mine = own(old, text, skip=(new,))
    moved, where = [], {}
    for pic in sorted(mine):
        dst = free(new.parent, pic)
        if os.path.lexists(dst):
            # The same bytes are there already: one copy is enough, unless it is this very file (the note was reached
            # through a link to its folder)
            if not os.path.samefile(pic, dst):
                pic.unlink()
        else:
            os.rename(pic, dst)
        where[pic] = dst
        moved.append({"from": store.note_id(pic), "to": store.note_id(dst)})

    def relink(m):
        p = local(m.group(2), old.parent)
        # Under a limit every link is written anew: one left as it was would tell Claude there's no such file outside
        if p is None or not (p in where or limit.current() is not None or os.path.lexists(p)):
            return m.group(0)
        return f"![{m.group(1)}]({link(where.get(p, p), new.parent)}{m.group(3)})"

    changed = IMAGE.sub(relink, text)
    if changed != text:
        rewrite(new, changed)
    return moved


def rewrite(note, text):
    """The note's text with only its links changed, its time kept."""
    st = note.stat()
    tmp = note.with_name(f".{note.name}.pictures.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.chmod(tmp, st.st_mode & 0o7777)
    os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
    os.replace(tmp, note)


def relink(moves):
    """After files were renamed ({old: new}, paths in the notes' folder; the Hub's sync, #4566): every note's links to
    them written anew. A note may have moved itself (its folder's name changed): its links are read from where it was."""
    where = {store.ROOT / old: store.ROOT / new for old, new in moves.items()}
    was = {new: old for old, new in where.items()}
    for note in store.all_paths():
        if note.is_symlink():
            continue
        before = was.get(note, note).parent

        def fresh(m, note=note, before=before):
            p = local(m.group(2), before)
            if p is None or (p not in where and before == note.parent):
                return m.group(0)
            return f"![{m.group(1)}]({link(where.get(p, p), note.parent)}{m.group(3)})"

        try:
            text = note.read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue        # not a text to write back whole
        changed = IMAGE.sub(fresh, text)
        if changed != text:
            try:
                rewrite(note, changed)
            except OSError:
                continue        # this note keeps its old links; the others follow


def text_of(path):
    """The note's text as bytes decoded, \r\n and all, as the window writes it (store.read_text may normalise)."""
    return path.read_bytes().decode("utf-8", "replace")
