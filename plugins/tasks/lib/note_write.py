#!/usr/bin/env python3
"""A task's note as the window writes in it (#5003): the kit's MarkdownEditor saves by itself a moment after typing
stops, through MarkdownSaver, which runs `tasks note write` (and `tasks note create` for a text it can't save):

- `tasks note write --json --md5 MD5 [--expect MD5] [--with-base] ID`: the note whole on stdin, written as it is (no
  strip: a newline just typed at its end stays, and the window's text and the file's stay the same). --md5 is the
  text's, so a stdin cut short writes nothing. With --with-base stdin is JSON {"text", "base"}: base is the note the
  editor started from, and what changed in the file since (a session's note_append) is merged in by lines
  (note_edit.merge, exact: the note's start and the text's end as they are); the answer's "text" is then the note as
  written. --expect without a base refuses (exit 3) a note changed since; lines both changed refuse the same, and the
  editor holds the conflict (Keep mine, Keep theirs). --keep-mine is Keep mine: the same merge, mine where lines
  clash, so what a session added meanwhile elsewhere in the note stays.
- `tasks note create --json --md5 MD5 --parent ID TITLE`: a conflict left unsettled (the window closing), kept in a task
  of its own inside the one it was written for, the text as its note, so nothing written is lost.
- `tasks note given ID`: stdin {"before", "text"}, the note when the editor took the keys and when it let them go. The
  files named in it that weren't before are the user's given (user_given.note, #4624), as a note saved whole was: once
  the user leaves the note, not at each save while typing, where a path half typed (a key's .pub taken off) would be.

Each answer has the file's md5 and "id", the task's #number, which the editor's messages name."""

import hashlib
import json
import sys

import note_edit

CLASH = 3       # MarkdownSaver's conflict


def md5(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def body(a, raw):
    """(text, base) from stdin; base None without --with-base"""
    text, base = raw, None
    if a.with_base:
        try:
            d = json.loads(raw)
            text, base = d["text"], d.get("base")
        except (ValueError, KeyError, TypeError):
            raise ValueError("The note wasn't readable JSON: nothing was written.") from None
        if not isinstance(text, str) or not (base is None or isinstance(base, str)):
            raise ValueError("The note wasn't readable JSON: nothing was written.")
    if a.md5 and md5(text) != a.md5:
        raise ValueError("The note came cut short: nothing was written.")
    return text, base


def clash(why):
    print(why, file=sys.stderr)
    sys.exit(CLASH)


def merged(text, base, now, expect, keep_mine=False):
    """What to write over now, the note as the file has it; exits CLASH when it can't be written"""
    if base is None:
        if expect and md5(now) != expect:
            clash("The note changed meanwhile: nothing was written.")
        return text
    base = note_edit.plain(base)
    if now in (base, text):
        return text
    out, clashed = note_edit.merge(base, text, now, exact=True, prefer_mine=keep_mine)
    if clashed:
        clash("The note changed meanwhile, in lines changed here too: nothing was written.")
    return out


def write(a, raw):
    import cli          # cli imports this module: its answer is read when the command runs
    import numbering
    import outside
    import store
    import work
    text, base = body(a, raw)
    if len(a.arg) != 1:
        raise ValueError("Give the task: its #number or id.")
    with store.locked():
        lst, path, task = store.find(a.arg[0])
        was = task.get("DESCRIPTION") or ""
        now = note_edit.plain(was)
        text = merged(text, base, now, a.expect, a.keep_mine)
        if text == was:
            return {"id": f"#{numbering.number(task)}", "md5": md5(text), "text": text}
        sid = store.snapshot([path])
        task.set("DESCRIPTION", text)
        outside.note(task, numbering.number(task), own=task.get(work.SESSION))
        store.save(path, task)
        store.settle(sid)
    r = cli.changed(lst, task, sid, a, "Changed")
    return dict(r, id=f"#{numbering.number(task)}", uid=r.get("id"), md5=md5(text), text=text) if a.json else r


def create(a, raw):
    import cli
    text, _ = body(a, raw)
    if not a.parent:
        raise ValueError("Give --parent: the task the note was written for.")
    title = " ".join(a.arg) or "Note (not saved)"
    # --note=: a text that starts with "-" is no option
    add = cli.parser().parse_args(["add", "--json", "--parent", a.parent, "--note=" + text, "--", title])
    r = add.fn(add)
    return dict(r, id=f"#{r.get('number')}" if r.get("number") else r.get("id"), uid=r.get("id"), md5=md5(text))


def given(a, raw):
    import store
    import user_given
    try:
        d = json.loads(raw)
        before, text = str(d.get("before") or ""), str(d.get("text") or "")
    except (ValueError, AttributeError):
        raise ValueError("Not readable JSON: nothing was kept.") from None
    if len(a.arg) != 1:
        raise ValueError("Give the task: its #number or id.")
    _, _, task = store.find(a.arg[0])
    user_given.note(user_given.of_task(task), text, before)
    return {"id": a.arg[0]}


def cmd_note(a):
    raw = sys.stdin.read()
    return {"write": write, "create": create, "given": given}[a.action](a, raw)


def add_commands(command):
    c = command("note", cmd_note)
    c.add_argument("action", choices=("write", "create", "given"))
    c.add_argument("--md5", help="the text's md5: a stdin cut short writes nothing")
    c.add_argument("--expect", help="write: the md5 of the note it was started from; changed since, exit 3")
    c.add_argument("--with-base", action="store_true", help='write: stdin is {"text", "base"}, merged by lines')
    c.add_argument("--keep-mine", action="store_true", help="write: mine where lines clash (Keep mine)")
    c.add_argument("--parent", help="create: the task the new one goes inside")
    c.add_argument("arg", nargs="*", help="write: the task (#N or its id); create: the new task's title")
