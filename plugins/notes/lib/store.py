"""The notes themselves: Markdown files in ~/Notes (NOTES_DIR), each one a note. notes.py (the `notes` command) and,
through it, the window and Claude's tools read them only through here, so what counts as a note, its id and its title
are the same everywhere.

A note's id is its path inside the folder, as Apostrophe and Files show it: "Shopping.md", "Work/Plan.md". Only .md
files count, and nothing hidden (no part of the path starts with a dot): Apostrophe's and git's own files stay out, and an
id can't lead out of the folder.
"""

import hashlib
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import limit
from tags import tags_of

ROOT = Path(os.environ.get("NOTES_DIR") or Path.home() / "Notes")
SUFFIX = ".md"
EXCERPT_MAX = 120     # characters of a note's first line of text in a listing
NAME_MAX = 80         # characters of a new note's file name, from its title


class NoteError(Exception):
    """A note that isn't there or can't be: the message is for a reader (or Claude) to act on."""


def visible(rel):
    return not any(part.startswith(".") for part in rel.parts)


def all_paths(everywhere=False):
    """Every note's path, newest first (by when it was last saved): under a limit (limit.py) those it allows, unless
    everywhere, for what must know of the others without telling of them (a picture another note shows too)."""
    if not ROOT.is_dir():
        return []
    found = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for f in filenames:
            p = Path(dirpath) / f
            if not f.endswith(SUFFIX) or f.startswith("."):
                continue
            # A file may go between the walk and here (refile's link-then-unlink, the Hub's sync, Files): it's simply
            # not a note any more, not an error that fails the whole listing (#4784)
            try:
                if inside(p) and (everywhere or limit.allows(p, ROOT)):
                    found.append((p.stat().st_mtime, p))
            except OSError:
                continue
    return [p for _, p in sorted(found, key=lambda m: m[0], reverse=True)]


def each_note():
    """(path, text, brief) of every note, newest first, those gone or unreadable since the walk left out (#4784)."""
    for p in all_paths():
        try:
            text = read_text(p)
            yield p, text, brief(p, text)
        except OSError:
            continue


def inside(path):
    """A link that leads out of the folder isn't a note: an id must never reach a file elsewhere. For Claude
    (NIGHTDRIVE_MCP) nor is a hard link: its other name may be anywhere (~/.ssh/id_ed25519 as Notes/key.md), and
    nothing says where (#1864)."""
    if not path.resolve().is_relative_to(ROOT.resolve()):
        return False
    if not os.environ.get("NIGHTDRIVE_MCP"):
        return True
    try:
        return os.stat(path).st_nlink <= 1
    except OSError:
        return False


def note_id(path):
    return path.relative_to(ROOT).as_posix()


def path_of(nid):
    """The file of an id, checked: inside the folder, not hidden, a .md file that is there."""
    rel = Path(nid.strip().lstrip("/"))
    if not nid.strip() or ".." in rel.parts or not visible(rel) or rel.suffix != SUFFIX:
        raise NoteError(f"{nid!r} isn't a note's id: ids are paths inside {home(ROOT)} ending in .md (notes list).")
    path = ROOT / rel
    if not path.is_file() or not inside(path):
        raise NoteError(f"There's no note {nid} in {home(ROOT)} (notes list gives the ids).")
    if not limit.allows(path, ROOT):
        raise NoteError(f"{nid} isn't in the folders you may use without asking ({', '.join(limit.current())}).")
    return path


def find(who):
    """A note by its id, else by its title (case aside), else by its id without .md: Claude and a terminal may say
    either."""
    found = next(matches(who), None)
    if found is None:
        raise NoteError(f"There's no note {who.strip()!r} in {home(ROOT)}: notes list gives the ids, notes search finds "
                        "by text.")
    return found


def matching(who):
    """Every note find could mean by it, newest first."""
    return list(matches(who))


def matches(who):
    who = who.strip()
    if who.endswith(SUFFIX):
        yield path_of(who)
        return
    want = who.lower()
    for p in all_paths():
        try:
            title = as_read(title_of(p))    # a guess at a code in it isn't found, and as Claude was given it, it is
        except OSError:     # gone since the walk (#4784)
            continue
        if title.lower() == want or note_id(p)[:-len(SUFFIX)].lower() == want:
            yield p


def read_text(path):
    return path.read_text(encoding="utf-8", errors="replace")


def holds(path, text):
    """Whether the file is this text, byte for byte; one that can't be read isn't, so a new one is made beside it."""
    try:
        return path.is_file() and not path.is_symlink() and path.read_bytes() == text.encode("utf-8")
    except OSError:
        return False


def title_of(path, text=None):
    """The note's first heading (# …) when it starts with one, else its file name."""
    if text is None:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read(4096)
    for line in text.splitlines():
        if line.strip():
            m = re.match(r"#{1,6}\s+(.+?)\s*#*\s*$", line)
            return m.group(1) if m else path.stem
    return path.stem


def plain(line):
    """A line of Markdown as it reads: a link's text, without the marks for bold, code, a list or a quote."""
    line = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", line)
    line = re.sub(r"^(?:[-*+>]\s+(?:\[[ xX]\]\s+)?|\d+[.)]\s+)", "", line)
    return re.sub(r"(\*\*|__|`|~~|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w))", "", line).strip()


def excerpt(text):
    """The first line that isn't a heading, as it reads, as a listing's second line."""
    for line in text.splitlines():
        line = plain(line)
        if line and not line.startswith("#"):
            return line if len(line) <= EXCERPT_MAX else line[:EXCERPT_MAX - 1] + "…"
    return ""


def modified(path):
    return datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")


def as_read(text, how="read_as"):
    """The text as whoever runs this may read it: with its codes hidden for Claude (hidden.py), told by all of it, as the
    line alone doesn't say that 4821 is a PIN"""
    if not os.environ.get("NIGHTDRIVE_MCP"):
        return text
    import hidden       # here: it needs config/mcp's mask, which the window's and a terminal's calls don't
    return getattr(hidden, how)(text)


def brief(path, text=None):
    """A row of a listing: what tells notes apart, and where it is found: its folder ("" at the top) and its tags
    (tags.py)."""
    text = read_text(path) if text is None else text
    nid = note_id(path)
    told = as_read(text)
    # The size of what is read, as the file's own would tell how long the code is; a tag may be a part of a password
    size = path.stat().st_size if told is text else len(told.encode("utf-8", "replace"))
    return {"id": nid, "title": title_of(path, told), "modified": modified(path),
            "excerpt": excerpt(told), "size": size,
            "folder": nid.rpartition("/")[0], "tags": tags_of(told)}


def file_name(title):
    """A title as a file name, without .md: what new_path names a note titled so, before any number.
    NFC whatever the title is (one copied from a Mac may be NFD): the Hub takes no other (#4566)."""
    name = re.sub(r"[/\\\x00-\x1f]", " ", unicodedata.normalize("NFC", title))
    # No leading dot once the spaces are squeezed: "../.bashrc" would be a hidden ".bashrc.md" that Notes doesn't list
    # and its undo can't trash (#1863)
    return re.sub(r"^[\s.]+", "", re.sub(r"\s+", " ", name))[:NAME_MAX].strip() or "Note"


def named_after(path, title):
    """Whether the file has the name new_path gives a note titled so: "Plan.md" or a numbered "Plan 2.md"."""
    return re.fullmatch(re.escape(file_name(title)) + r"( \d+)?", unicodedata.normalize("NFC", path.stem)) is not None


def new_path(title, folder=None, keep=None):
    """Where a note titled so goes, in folder (the notes' own by default): its title as the file name ("Shopping
    list.md"), with a number after it when that is taken ("Shopping list 2.md"). keep is a renamed note's own file,
    which doesn't count as taken: its name is free for it."""
    return free_path(ROOT if folder is None else folder, file_name(title), SUFFIX, keep)


def names_in(folder, keep=None):
    """The names taken in folder, case aside: two files whose names differ only by case are two here but one on the
    phone, whose disk ignores case (the Hub's protocol.md › Path, #3399)."""
    try:
        return {n.casefold() for n in os.listdir(folder) if keep is None or n != keep.name}
    except OSError:
        return set()


def free_path(folder, stem, suffix, keep=None):
    """The first free name in folder: "stem.md", "stem 2.md" … (keep as in new_path)."""
    taken = names_in(folder, keep)
    path, n = folder / f"{stem}{suffix}", 2
    # lexists, not exists: a dangling symlink there is taken too, so writing the new note can't follow it out of the
    # folder (create() opens with "x" as well, which refuses any name that is there by then)
    while (os.path.lexists(path) or path.name.casefold() in taken) and path != keep:
        path, n = folder / f"{stem} {n}{suffix}", n + 1
    return path


def digest(text):
    """The MD5 of a note's text as the window has it (Qt.md5 of the string: its UTF-8), for the checks that a note is
    still what the window or an undo last saw."""
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def home(path):
    return str(path).replace(str(Path.home()), "~", 1)
