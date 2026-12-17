#!/usr/bin/env python3
"""A note changed from a copy that may be old (#4765): the window writes from what it last read, and a session's
note_append or another window's tick may have come since. So neither change is the whole note written over the file's:

- A box is ticked in the note as the file has it: `tasks box ID --tick K` (`--untick K`), K counted from 1 as the window
  draws them (kit/Markdown.js and ListEdit.boxes: list items, not those in a ``` or ~~~ block). --line gives the box's
  line as it was seen, so a box that has moved is still the one meant, and one that is gone is refused.
- A note written whole comes with the one it was started from (edit --stdin's note_base), and what changed in the file
  meanwhile is merged in by lines. Lines both changed are a clash: nothing is written, and the window gets the note with
  both versions in it to look through and save."""

import difflib
import re

FENCE = re.compile(r"^\s*(```|~~~)")
RULE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
BOX = re.compile(r"^([ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+\[)([ xX])(\][ \t]+.*)$")


def plain(text):
    """Line ends as \\n, as the window draws and its editor gives them: another app's note may have CRLF"""
    return re.sub(r"\r\n?", "\n", text or "")


def boxes(lines):
    """The places in lines of the note's boxes, in order"""
    out, fence = [], False
    for i, line in enumerate(lines):
        if FENCE.match(line):
            fence = not fence
        elif not fence and BOX.match(line) and not RULE.match(line):
            out.append(i)
    return out


def bare(line):
    """A box's line whether ticked or not"""
    return BOX.sub(r"\1 \3", line).strip()


def tick(note, k, on=True, line=None):
    """The note with its box K (from 1) ticked or not; line: how the box's line was seen, when it may have moved"""
    lines = plain(note).split("\n")
    at = boxes(lines)
    if not str(k).isdigit() or int(k) < 1:
        raise ValueError(f"No box {k!r}: its number, from 1.")
    k = int(k) - 1
    if line is None:
        if k >= len(at):
            raise ValueError(f"The note has {len(at)} boxes: no box {k + 1}.")
        i = at[k]
    else:
        same = [i for i in at if bare(lines[i]) == bare(plain(line))]
        if k < len(at) and at[k] in same:
            i = at[k]
        elif len(same) == 1:
            i = same[0]
        else:
            raise ValueError("The note has changed and that box isn't there as it was: nothing was ticked.")
    lines[i] = BOX.sub(lambda m: m[1] + ("x" if on else " ") + m[3], lines[i])
    return "\n".join(lines)


def hunks(base, new, side):
    ops = difflib.SequenceMatcher(None, base, new, autojunk=False).get_opcodes()
    return [(i1, i2, side, new[j1:j2]) for op, i1, i2, j1, j2 in ops if op != "equal"]


def merge(base, mine, theirs, exact=False, prefer_mine=False):
    """(note, clash): mine with what changed from base to theirs. Both adding at the same place (the end) keeps both,
    mine first. clash: lines both changed, each in the note in both versions. exact (the window's editor, #5003): the
    note's start and mine's end stay as they are rather than stripped, so an indented first line or a newline just
    typed isn't changed by a merge. prefer_mine (Keep mine): where lines clash, mine alone, and no clash"""
    if exact:
        base, mine, theirs = (plain(x) for x in (base, mine, theirs))
        if theirs in (base, mine):
            return mine, False
        if mine == base:
            return theirs, False
        # Their end as a note_append leaves it (track.append_note strips it first): compared without the ends
        out, clash = lines(base.rstrip(), mine.rstrip(), theirs.rstrip(), prefer_mine)
        return out.rstrip() + mine[len(mine.rstrip()):], clash
    base, mine, theirs = (plain(x).strip() for x in (base, mine, theirs))
    if theirs in (base, mine):
        return mine, False
    if mine == base:
        return theirs, False
    out, clash = lines(base, mine, theirs, prefer_mine)
    return out.strip(), clash


def lines(base, mine, theirs, prefer_mine):
    """merge's work, by lines, on the texts as they are given"""
    b, m, t = (x.split("\n") if x else [] for x in (base, mine, theirs))
    # theirs with lines only added at its end is told as such: a diff may pair the added lines with equal ones above
    added = [(len(b), len(b), 1, t[len(b):])] if t[:len(b)] == b else hunks(b, t, 1)
    groups = []         # [from, to, hunks]: the places of base changed, those that overlap together
    for h in sorted(hunks(b, m, 0) + added, key=lambda h: h[:3]):
        g = groups[-1] if groups else None
        if g and (h[0] < g[1] or g[0] == g[1] == h[0] == h[1]):
            g[1] = max(g[1], h[1])
            g[2].append(h)
        else:
            groups.append([h[0], h[1], [h]])
    out, pos, clash = [], 0, False
    for lo, hi, hs in groups:
        out += b[pos:lo]
        pos = hi
        if len({h[2] for h in hs}) == 1:
            out += [x for h in hs for x in h[3]]
            continue
        ours, other = (version(b, lo, hi, [h for h in hs if h[2] == side]) for side in (0, 1))
        out += ours
        if ours != other and not (prefer_mine and lo != hi):
            out += other if lo == hi else [x for x in other if x not in ours]
            clash = clash or lo != hi
    return "\n".join(out + b[pos:]), clash


def version(b, lo, hi, hs):
    """One side's lines for base's lo to hi"""
    out = []
    for i1, i2, _, lines in hs:
        out += b[lo:i1] + lines
        lo = i2
    return out + b[lo:hi]


def cmd_box(a):
    import cli          # cli imports this module: its change answer is read when the command runs
    import store
    if (a.tick is None) == (a.untick is None):
        raise ValueError("Give --tick K or --untick K (K: the box's number in the note, from 1).")
    on = a.tick is not None
    with store.locked():
        lst, path, task = store.find(a.id)
        note = tick(task.get("DESCRIPTION"), a.tick if on else a.untick, on, a.line)
        sid = store.snapshot([path])
        task.set("DESCRIPTION", note)
        store.save(path, task)
        store.settle(sid)
    return cli.changed(lst, task, sid, a, "Ticked a box" if on else "Unticked a box")


def add_commands(command):
    c = command("box", cmd_box)
    c.add_argument("--tick", help="a checkbox of the note ticked: its number from 1")
    c.add_argument("--untick", help="a checkbox open again")
    c.add_argument("--line", help="its line as you saw it: the box is found by it if the note has changed since")
    c.add_argument("id")
