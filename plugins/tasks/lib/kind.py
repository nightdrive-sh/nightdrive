#!/usr/bin/env python3
"""A task's type (#3898): bug, feature or idea, a small fixed set rather than free tags, so the /list skill can put the
bugs first, a release's notes can split New from Fixed, and the project manager can tell ideas from work.

It is kept in the VTODO's CATEGORIES, the standard property every CalDAV client and the Hub's sync carry as it is. A
task may have other categories there, from another app: only the three types are Nightdrive's, the rest stay as they
were. Case doesn't matter in the file ("Bug" from another client is a bug); Nightdrive writes them in lower case.
"""

import ics

KINDS = ("bug", "feature", "idea")
NAME = "CATEGORIES"


def split(value):
    """A CATEGORIES value as its texts: split at the commas that aren't escaped, each still escaped"""
    out, cur, esc = [], "", False
    for ch in value:
        if esc:
            cur += ch
            esc = False
        elif ch == "\\":
            cur += ch
            esc = True
        elif ch == ",":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [v for v in out if v.strip()]


def categories(task):
    """Every category of the task, as written (escaped), across all its CATEGORIES lines (there may be several)"""
    out = []
    for i in task.own():
        line = task.lines[i]
        if line.name == NAME:
            out += split(line.value)
    return out


def of(task):
    """The task's type, or "" when it has none"""
    for v in categories(task):
        if v.strip().lower() in KINDS:
            return v.strip().lower()
    return ""


def check(kind):
    """kind as given (any case; "none" or "" for no type) as Nightdrive keeps it, or a ValueError for a reader"""
    k = (kind or "").strip().lower()
    if k in ("", "none"):
        return ""
    if k not in KINDS:
        raise ValueError(f"No type {kind!r}: bug, feature or idea (or none).")
    return k


def set_kind(task, kind):
    """The task's type becomes kind ("" for none); its other categories are kept, in one CATEGORIES line"""
    kind = check(kind)
    others = [v for v in categories(task) if v.strip().lower() not in KINDS]
    task.remove(NAME)
    values = others + ([kind] if kind else [])
    if values:
        task.put(ics.Line(NAME, {}, ",".join(values)))
