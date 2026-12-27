#!/usr/bin/env python3
"""The `notes` command's work on the notes (bin/notes runs it): listing, finding and reading them for the window, a
terminal and Claude's tools (mcp.json), and the three changes Claude can make, each one the user can undo.

    notes.py list [--json] [--limit N] [--folder F] [--tag T] [--bodies]
                                                 newest first (N: 50 by default, 0 for all); only those in folder F
                                                 and under it, those with #T (or a tag nested in it); with --json also
                                                 every folder and tag and their counts (folders.py); --bodies: each
                                                 note's body, the MD5 of its text under the heading (the window's)
    notes.py search [--json] [--limit N] [--folder F] WORDS…
                                                 the notes that have every word, in the title or the text; only those
                                                 in folder F and under it
    notes.py read [--json] NOTE                  one note's whole text: NOTE is an id, or a title; with --json also rev,
                                                 what correct is checked against
    notes.py create [--json] [--folder F] [--md5 MD5] TITLE
                                                 a new note: "# TITLE", then the text on stdin (in folder F, made
                                                 if it isn't there; with --md5 stdin is a whole note, kept only if it is
                                                 that text, all of it, with # TITLE in place of its own heading,
                                                 and made once: asked again, the note that has it is the answer)
    notes.py create [--json] [--folder F] --untitled
                                                 a new note to write its title in: "Untitled.md", its text "# "
    notes.py append [--json] NOTE                the text on stdin added to the end of the note
    notes.py unappend --expect MD5 NOTE BEFORE AFTER
                                                 append's undo: back to BEFORE bytes, if it is still AFTER long and
                                                 the text of that MD5 (append --json gives all three)
    notes.py write [--json] [--expect MD5] [--md5 MD5] NOTE
                                                 the note's whole text replaced by stdin (the window's editor); with
                                                 --expect only while the file is still the text of that MD5, else
                                                 exit status 3: it was saved elsewhere meanwhile; with --md5 only if
                                                 stdin is the text of that MD5, all of it
    notes.py discard [--json] --expect MD5 NOTE  a new note the window's editor left empty, deleted for good: only
                                                 while it is still the text of that MD5, else exit status 3
    notes.py rename [--json] [--] NOTE TITLE     a new title: its heading, and its file named after it (rename.py)
    notes.py unrename --expect MD5 [--] NOTE OLD_ID OLD_HEADING
                                                 rename's undo, while the note is still the text of that MD5
    notes.py refile [--json] [--] NOTE WAS       the file named after the note's title, if it was named after WAS
    notes.py trash [--json] NOTE                 to the desktop's trash (`nightdrive files trash`), where Files puts
                                                 it back, with its own pictures (pictures.py); nothing is deleted for
                                                 good
    notes.py chat … | current | change | unchange   the window's Claude and its tools (note_chat.py, note_edit.py)
    notes.py correct [--json]                    {note, rev, edits} on stdin: places of a note changed (note_edit.py)
    notes.py within -- COMMAND ARG…              whether that stays in the folders Claude uses without asking (reach.py)
    notes.py folders | mkdir | rmdir | move …    the folders and tags, and a note moved between folders (folders.py)

Without --json they print text for a terminal. An error goes to stderr in plain words, with exit status 1.
"""

import hashlib
import json
import os
import tempfile
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

import aliases
import folders
import note_chat
import rename as renaming
import pictures
import reach
import signal_emit
import store
import tags as tagging
from store import NoteError


class Conflict(NoteError):
    """write's --expect didn't hold: exit status 3, so the window can tell it from any other failure."""
    status = 3

LIST_LIMIT = 50       # list's default: the recent ones, which is what Claude and a terminal usually want
SEARCH_LIMIT = 25
UNTITLED = "Untitled"  # a new note's file name until its heading names it (refile)
TEXT_MAX = 1_000_000  # characters a create or append takes on stdin (Claude's are at most 100 000: config/mcp/run.py)
MATCH_LINES = 3       # lines of a found note that show where the words are
NIGHTDRIVE = Path(__file__).resolve().parents[3] / "bin/nightdrive"   # this checkout's, for its files trash


def list_notes(limit, folder="", tag="", bodies=False):
    """Every note's brief is read, for the folders' and tags' counts (the window's sidebar, Claude's overview); the
    list itself is those in folder (and under it) with tag, at most limit of them.
    bodies: the window knows by it an open note renamed or moved elsewhere, as a rename changes only the heading."""
    notes = []
    for p, text, row in store.each_note():
        notes.append(dict(row, **({"body": renaming.body_md5(text)} if bodies else {})))
    result = folders.overview(notes)
    folder = folders.checked(folder) if folder else ""
    picked = [n for n in notes if folders.under(folder, n["folder"]) and (not tag or tagging.has_tag(n["tags"], tag))]
    return dict(result, count=len(picked), total=len(notes), notes=picked if limit == 0 else picked[:limit])


def search(query, limit, folder=""):
    words = query.lower().split()
    folder = folders.checked(folder) if folder else ""
    found = []
    for p, text, row in store.each_note():
        if not folders.under(folder, row["folder"]):
            continue
        if not has_words(row["title"] + "\n" + text, words):
            continue
        # Claude finds nothing by a code it doesn't get: the count would tell a guess right
        if has_words(row["title"] + "\n" + store.as_read(text, "findable"), words):
            text = store.as_read(text)
            lines = [ln.strip() for ln in text.splitlines() if any(w in ln.lower() for w in words) and ln.strip()]
            found.append(dict(row, lines=lines[:MATCH_LINES]))
    return {"query": query, "count": len(found), "notes": found[:limit]}


def has_words(text, words):
    text = text.lower()
    return all(w in text for w in words)


def read(who):
    """rev: names the text as the file has it (its line ends too), read in the same look as the text, for notes correct"""
    from hidden import rev      # here: it needs config/mcp's mask, which the other commands don't
    p = store.find(who)
    whole = p.read_bytes().decode("utf-8", "replace")
    text = whole.replace("\r\n", "\n").replace("\r", "\n")     # as a text file is read
    return dict(store.brief(p, text), path=str(p), text=store.as_read(text), rev=rev(p, whole))


def create(title, text, untitled=False, folder="", once=False):
    """untitled: the window's New, whose title is written in the note itself: "# " and the cursor after it, the file
    named after the heading once the window leaves the note (refile). folder: where it goes (the window's folder
    picked in the sidebar), made if it isn't there. once: a note made so already, with this very text, is the answer,
    not a second one: the window asks again after a reload, which ended the first before its answer (#5084)."""
    title = " ".join(title.split())
    if not title and not untitled:
        raise NoteError("A new note needs a title.")
    where = store.ROOT / folders.checked(folder, must_exist=False)
    where.mkdir(parents=True, exist_ok=True)
    body = text.strip("\n")
    whole = "# \n" if untitled else f"# {title}\n" + (f"\n{body}\n" if body else "")
    if once:
        for p in sorted(where.glob("*" + store.SUFFIX)):
            if store.named_after(p, title) and store.holds(p, whole):
                return dict(store.brief(p), path=str(p), text=whole)
    # "x": never onto a file or link that is already there, one made after new_path looked included (then the next name)
    while True:
        p = store.new_path(UNTITLED if untitled else title, where)
        try:
            with open(p, "x", encoding="utf-8") as f:
                f.write(whole)
            break
        except FileExistsError:
            continue
    aliases.follow(None, store.note_id(p))
    # The text too: the window's editor starts from it, and its first save is checked against it (write --expect)
    return dict(store.brief(p), path=str(p), text=p.read_text(encoding="utf-8"))


def append(who, text):
    """The text at the end, on a line of its own; the sizes before and after are what undoing it checks."""
    if not text.strip():
        raise NoteError("There's nothing to add: the text is empty.")
    p = store.find(who)
    # One fd for the size before, the write and the read back: a save elsewhere (os.replace) or another append between
    # separate looks at the path would give sizes and an MD5 of a file the text never went into, and the undo would
    # then cut the user's text (#4784)
    with open(p, "a+b") as f:
        before = os.fstat(f.fileno()).st_size
        f.seek(max(0, before - 1))
        ends_in_newline = before == 0 or f.read(1) == b"\n"
        added = (("" if ends_in_newline else "\n") + text.rstrip("\n") + "\n").encode("utf-8")
        f.write(added)
        f.flush()
        f.seek(0)
        after = f.read()
    # Another append landed with ours: its text is after "before" too, so no undo may truncate there ("none" never
    # matches an MD5). md5: the whole file as append left it, as the size alone doesn't tell an edit of the same
    # length ("- milk" made "- eggs") from the text added
    md5 = file_digest(after) if after[before:] == added else "none"
    return dict(store.brief(p), size_before=before, size_after=len(after), md5=md5)


def file_digest(data):
    """Of the bytes, not their text: invalid UTF-8 decoded with "replace" would make two different files alike."""
    return hashlib.md5(data).hexdigest()


digest = store.digest


def write(nid, text, expect=None, md5=None):
    """The note's whole text replaced, from the window's editor. Only by id: a title could name another note by the
    time it saves. With expect, only while the file still holds the text the editor started from: a save in Apostrophe
    or Claude's append meanwhile is not written over without the user saying so (Conflict); or this text itself, a save
    asked again after a reload of the window, which the first had written before its answer was heard (#5083). The new text goes to a
    hidden file beside it, then over it in one step (os.replace), so a crash or a full disk never leaves half a note.
    With md5, only the text the window sent, whole: a window that quit before its text reached stdin leaves an empty or
    cut stdin, which must never become the note (it once emptied one)."""
    if md5 is not None and digest(text) != md5:
        raise NoteError(f"{nid} wasn't saved: the text didn't arrive whole, so the note was left as it was.")
    p = store.path_of(nid)
    target = p.resolve()     # a symlink inside the folder (store.inside) keeps pointing at the note it names
    # As bytes: Python's text mode would turn \r\n into \n, which the window's text still has
    if expect is not None and digest(target.read_bytes().decode("utf-8", "replace")) not in (expect, digest(text)):
        raise Conflict(f"{store.shown_id(store.note_id(p))} was saved elsewhere since you began writing: your text wasn't written over it.")
    fd, tmp = tempfile.mkstemp(prefix=".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(tmp, target.stat().st_mode & 0o7777)
        os.replace(tmp, target)
    except BaseException:
        os.unlink(tmp)
        raise
    return dict(store.brief(p), md5=digest(text))


def unappend(who, before, after, expect):
    """Takes off what append added, only while the note is as append left it, byte for byte (expect: append's md5): an
    edit since then is the user's, even one that kept the size (#4784)."""
    if not 0 <= before <= after:
        raise NoteError(f"{who} is left as it is: {before} to {after} bytes isn't what append adds.")
    p = store.path_of(who)
    with open(p, "r+b") as f:
        data = f.read()
        if len(data) != after or file_digest(data) != expect:
            raise NoteError(f"{store.shown_id(store.note_id(p))} has changed since the text was added, so it's left as it is (Apostrophe can "
                            "take the text out).")
        f.truncate(before)
    return store.brief(p)


def discard(nid, expect):
    """A new note the window made (New) and left empty, deleted rather than trashed: it was never anything, and
    leaving it in the folder or the trash is only clutter. By id and only while the file still holds the text the
    editor last saw, so a save elsewhere meanwhile is kept; never a symlink's target, as create never makes one."""
    p = store.path_of(nid)
    if p.is_symlink():
        raise NoteError(f"{nid} is a link, not a note the window made: it's left as it is.")
    if digest(p.read_bytes().decode("utf-8", "replace")) != expect:
        raise Conflict(f"{nid} was saved elsewhere meanwhile, so it's kept.")
    p.unlink()
    return {"id": nid, "discarded": True}


def trash(who):
    p = store.find(who)
    note = store.brief(p)
    # Its own pictures (in its folder, linked by no other note) go with it, so restore puts them all back (#4162)
    pics = [] if p.is_symlink() else sorted(pictures.own(p, pictures.text_of(p)))
    # Without the MCP server's variables: files would hold a note to the folders Access gives Claude's file tools,
    # which ~/Notes isn't among, and fail every time (#1863). store.find has kept the path to a note in ~/Notes
    env = {k: v for k, v in os.environ.items() if not k.startswith("NIGHTDRIVE_MCP")}
    done = subprocess.run([str(NIGHTDRIVE), "files", "trash", "--json", "--", str(p), *map(str, pics)],
                          capture_output=True, text=True, env=env)
    if done.returncode != 0:
        # What files says names the file, which Claude may not have by its name
        said = done.stderr.strip() if store.shown_id(note["id"]) == note["id"] else ""
        raise NoteError(said or "The note couldn't be moved to the trash.")
    done = json.loads(done.stdout)
    aliases.follow(note["id"], aliases.TRASH + (done.get("names") or [p.name])[0])
    return dict(done, id=note["id"], title=note["title"], pictures=[store.note_id(x) for x in pics])


def restore(names):
    """Back from the trash, as `nightdrive files restore` does it. For Claude, whose undo or trash it takes back, a note whose
    name another has now comes back with a number: a refusal would tell that the name of the new one, a guess of Claude's
    at a code, is right. Nor does it hear what files says, which names the file."""
    hides, back, renamed = store.hiding() is not None, {}, {}
    for name in names:
        try:
            was = reach.trashed_from(name)
            if was.suffix != store.SUFFIX or not was.is_relative_to(store.ROOT):
                continue
            if hides and os.path.lexists(was):
                info = reach.trash_info(name)
                renamed[info] = info.read_text(encoding="utf-8")
                was = store.free_path(was.parent, was.stem, was.suffix)
                info.write_text(sent_to(renamed[info], was.resolve()), encoding="utf-8")
            back[name] = store.note_id(was)
        except (OSError, ValueError, KeyError, reach.configparser.Error):
            pass        # files says what is wrong with it
    done = subprocess.run([str(NIGHTDRIVE), "files", "restore", *names], capture_output=hides, text=True)
    for name, nid in back.items():
        if (store.ROOT / nid).is_file() and not reach.trash_info(name).exists():
            aliases.follow(aliases.TRASH + name, nid)
    if done.returncode != 0:
        for info, text in renamed.items():      # those still there go back to where they were, once that is free
            if info.is_file():
                info.write_text(text, encoding="utf-8")
        if hides:
            print("It couldn't be put back: it may not be in the trash any more, or something else has its place.", file=sys.stderr)
        sys.exit(done.returncode)


def sent_to(info, path):
    """A .trashinfo's text with another place to go back to"""
    return "\n".join(f"Path={quote(str(path), safe='/')}" if ln.startswith("Path=") else ln for ln in info.splitlines()) + "\n"


# --- the terminal's text ----------------------------------------------------------------------------------------------

def when(note):
    return note["modified"][:16].replace("T", " ")


def text_list(result):
    if not result["notes"]:
        return "No notes there." if result["total"] else f"No notes in {result['folder']} yet."
    rows = [f"{when(n)}  {n['title']}    ({n['id']})" for n in result["notes"]]
    more = result["count"] - len(result["notes"])
    return "\n".join(rows + ([f"… and {more} more: --limit 0 lists them all"] if more > 0 else []))


def text_search(result):
    if not result["notes"]:
        return f"No note has {result['query']!r}."
    out = []
    for n in result["notes"]:
        out += [f"{n['title']}    ({n['id']})"] + [f"  {ln}" for ln in n["lines"]]
    return "\n".join(out)


def output(result, as_json, text):
    result = store.for_reader(result)
    print(json.dumps(result, ensure_ascii=False) if as_json else text(result))


def valued(rest, flag):
    """A flag's value taken out of rest: --folder F, --tag T ("" without it)."""
    if flag not in rest:
        return ""
    i = rest.index(flag)
    if i + 1 >= len(rest):
        raise NoteError(f"{flag} takes a name.")
    value = rest[i + 1]
    del rest[i:i + 2]
    return value


def options(rest, default_limit):
    as_json = "--json" in rest
    rest = [a for a in rest if a != "--json"]
    limit = default_limit
    if "--limit" in rest:
        i = rest.index("--limit")
        try:
            limit = max(0, int(rest[i + 1]))
        except (IndexError, ValueError):
            raise NoteError("--limit takes a number (0 for all).")
        del rest[i:i + 2]
    return as_json, limit, " ".join(rest).strip()


def stdin_text(exact=False):
    """The text on stdin, at most TEXT_MAX characters: more is refused rather than read whole into memory (#1882).
    exact (write): as it came, \r\n and all, where text mode would make it \n."""
    if sys.stdin.isatty():
        return ""
    if exact:
        text = sys.stdin.buffer.read(4 * TEXT_MAX + 1).decode("utf-8", "replace")
    else:
        text = sys.stdin.read(TEXT_MAX + 1)
    if len(text) > TEXT_MAX:
        raise NoteError(f"The text is longer than {TEXT_MAX} characters: nothing was written.")
    return text


def hashed(rest):
    """write's and discard's NOTE and their --expect and --md5 MD5s."""
    plain = [a for a in rest if a != "--json"]
    hashes = {}
    for flag in ("--expect", "--md5"):
        if flag in plain:
            i = plain.index(flag)
            if i + 1 >= len(plain):
                raise NoteError(f"{flag} takes an MD5 (notes help).")
            hashes[flag[2:]] = plain[i + 1]
            del plain[i:i + 2]
    return " ".join(plain), hashes


def renamed(command, rest, as_json, output=output):
    """rename's, unrename's and refile's words: whole arguments, not joined as the others' are, since a note and its title both
    may have spaces. A -- before them lets either begin with a dash."""
    words = [a for a in rest if a != "--json"]
    expect = None
    if command == "unrename" and "--expect" in words[:words.index("--") if "--" in words else len(words)]:
        i = words.index("--expect")
        expect = words[i + 1] if i + 1 < len(words) else None
        del words[i:i + 2]
    if words[:1] == ["--"]:
        words = words[1:]
    if command == "refile":
        if len(words) != 2:
            raise NoteError("Usage: notes refile NOTE WAS (WAS: the title the note had, quoted)")
        output(renaming.refile(*words), as_json,
               lambda n: f"Renamed {n['old_id']} to {n['id']}" if n["renamed"] else f"{n['id']} keeps its name")
    elif command == "rename":
        if len(words) != 2:
            raise NoteError("Usage: notes rename NOTE TITLE (quote each one that has spaces)")
        if os.environ.get("NIGHTDRIVE_MCP"):
            import note_edit    # here: it needs config/mcp's mask, which the other commands don't
            note_edit.title_kept(*words)
        output(renaming.rename(*words), as_json,
               lambda n: f"Renamed {n['old_id']} to {n['id']}" if n["renamed"] else f"{n['id']} has that title already")
    else:
        if len(words) != 3 or not expect:
            raise NoteError("Usage: notes unrename --expect MD5 NOTE OLD_ID OLD_HEADING (as rename --json gives them)")
        output(renaming.unrename(*words, expect), as_json, lambda n: f"Renamed it back to {n['id']}")


def signalled(command):
    """output, then the change's signal (signal_emit.py): only once the change is made and told"""
    def out(result, as_json, text):
        # Claude's conversation beside the note goes on with it under its new name (note_chat.follow)
        if result.get("old_id") and result["old_id"] != result.get("id"):
            note_chat.follow(result["old_id"], result["id"])
            aliases.follow(result["old_id"], result["id"])
        output(result, as_json, text)
        try:
            signal_emit.after(command, result)
        except Exception:   # noqa: BLE001 - the change is made: a signal that can't go never makes it fail
            pass
    return out


def main(argv):
    if not argv:
        sys.exit(__doc__)
    command, rest = argv[0], argv[1:]
    out = signalled(command)
    if command == "chat":
        return note_chat.main(rest)
    if command == "within":
        return reach.main(rest, stdin_text)
    if command == "restore":
        return restore(rest)
    if command == "card":
        return aliases.card(rest)
    if command in ("current", "change", "correct", "unchange"):
        import note_edit    # here: it needs config/mcp's mask, which the other commands don't
        return note_edit.main(command, rest, output if command == "current" else signalled("write"))
    if command in ("folders", "mkdir", "rmdir", "move"):
        return folders.main(command, rest, out)
    # list's, search's and create's folder and list's tag: taken out before the rest is read as the note or its title
    rest = list(rest)
    folder = valued(rest, "--folder") if command in ("list", "search", "create") else ""
    tag = valued(rest, "--tag") if command == "list" else ""
    md5 = valued(rest, "--md5") if command == "create" else ""
    bodies = command == "list" and "--bodies" in rest
    if bodies:
        rest.remove("--bodies")
    as_json, limit, arg = options(rest, SEARCH_LIMIT if command == "search" else LIST_LIMIT)
    if command == "list":
        out(list_notes(limit, folder, tag, bodies), as_json, text_list)
    elif command == "search":
        if not arg:
            raise NoteError("Usage: notes search WORDS…")
        out(search(arg, limit or SEARCH_LIMIT, folder), as_json, text_search)
    elif command in ("rename", "unrename", "refile"):
        renamed(command, rest, as_json, out)
    elif command == "create" and arg == "--untitled":
        out(create("", "", untitled=True, folder=folder), as_json, lambda n: f"Created {n['path']}")
    elif not arg:
        raise NoteError(f"Usage: notes {command} {'TITLE' if command == 'create' else 'NOTE'} (see notes help)")
    elif command == "read":
        out(read(arg), as_json, lambda n: n["text"].rstrip("\n"))
    elif command == "create":
        text = stdin_text(exact=bool(md5))
        if md5 and digest(text) != md5:
            raise NoteError(f"{arg} wasn't made: its text didn't arrive whole.")
        if md5:         # the window's note kept aside: create's heading is instead of its own, not above it (#4782)
            text = renaming.split_head(text)[3].lstrip("\r\n")
        made = create(arg, text, folder=folder, once=bool(md5))
        out(made, as_json, lambda n: f"Created {n['path']}")
        if not md5:     # Claude's notes_create in Notes' own conversation: its card there (#5471); the window's has md5
            note_chat.claude_chat.added_here(note_chat.KEY, [(made["id"], made["title"])])
    elif command == "append":
        text = stdin_text()
        if os.environ.get("NIGHTDRIVE_MCP"):
            import note_edit    # here: it needs config/mcp's mask, which the other commands don't
            note_edit.end_kept(arg, text)
        out(append(arg, text), as_json, lambda n: f"Added to {n['id']}")
    elif command == "unappend":
        # Positional, not joined as hashed() does: NOTE may have spaces, and BEFORE and AFTER come after it
        plain = [a for a in rest if a != "--json"]
        try:
            i = plain.index("--expect")
            expect = plain[i + 1]
            del plain[i:i + 2]
            who, before, after = plain[0], int(plain[1]), int(plain[2])
        except (IndexError, ValueError):
            raise NoteError("Usage: notes unappend --expect MD5 NOTE BEFORE AFTER (as append --json gives them; an "
                            "undo from before #4784 has no MD5, so it can't be checked and the note is left as it is)")
        out(unappend(who, before, after, expect), as_json, lambda n: f"Took the added text off {n['id']}")
    elif command == "write":
        nid, hashes = hashed(rest)
        out(write(nid, stdin_text(exact=True), **hashes), as_json, lambda n: f"Wrote {n['id']}")
    elif command == "discard":
        nid, hashes = hashed(rest)
        if "expect" not in hashes:
            raise NoteError("Usage: notes discard --expect MD5 NOTE: only a note still as the window left it goes.")
        out(discard(nid, hashes["expect"]), as_json, lambda n: f"Deleted {n['id']}")
    elif command == "trash":
        out(trash(arg), as_json, lambda n: f"Moved {n['id']} to the trash")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except NoteError as e:
        print(e, file=sys.stderr)
        sys.exit(getattr(e, "status", 1))
    except OSError as e:
        if store.hiding() is None:
            raise
        # A traceback would name the file, whose name may be one Claude doesn't get
        print(f"That didn't work: {e.strerror or type(e).__name__}.", file=sys.stderr)
        sys.exit(1)
