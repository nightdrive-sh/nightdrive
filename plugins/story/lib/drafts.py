"""Claude's drafts in a story (#4118): text Claude wrote when asked, kept in the story's files between two HTML comments
until the user takes it (or lines of it) as their own, or rejects it:

    <!-- draft d3: Jack and Darlene meet -->
    **Jack:** You're late.
    <!-- /draft d3 -->

Plain Markdown, so the story reads the same outside the app: a Markdown reader shows the text and hides the markers,
an editor shows both. The id (d and a number) is the story's own and never given twice (the last one given is kept in
.story.json, as "drafts"), so "d3" in the conversation always means the one draft. A draft whose middle line was
accepted comes in parts, each between markers with the same id, the accepted line between them.

The window accepts and rejects in its editor (app/Drafts.js, the same format), where ⌘Z undoes it. This is the command's
side: the story's drafts, a new one (its id given here), and a draft's text replaced: Claude's way to change a draft
without touching the text around it."""

import json
import os
import re
from pathlib import Path

from projects import ORDER_FILE, StoryError, locked, write_json

OPEN = re.compile(r"^<!-- draft (d\d+)(?::[ \t]*(.*?))?[ \t]*-->[ \t]*$")
CLOSE = re.compile(r"^<!-- /draft (d\d+) -->[ \t]*$")
TITLE_MAX = 80
SUFFIX = ".md"


def opening(did, title=""):
    return f"<!-- draft {did}: {title} -->" if title else f"<!-- draft {did} -->"


def closing(did):
    return f"<!-- /draft {did} -->"


def clean_title(title):
    """A title on the marker's line: one line, no "--" (it would end the comment), not too long"""
    title = " ".join((title or "").split()).replace("--", "–")
    return title[:TITLE_MAX].rstrip()


def parts(text):
    """The drafts' parts in a text, in order: {id, title, open, close (their line indexes), lines (the non-blank ones
    between, by index)}. An opening marker without its closing one is no draft: its lines stay plain text."""
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        m = OPEN.match(lines[i])
        if m:
            did = m.group(1)
            end = next((j for j in range(i + 1, len(lines)) if CLOSE.match(lines[j]) or OPEN.match(lines[j])), None)
            if end is not None and CLOSE.match(lines[end]) and CLOSE.match(lines[end]).group(1) == did:
                out.append({"id": did, "title": m.group(2) or "", "open": i, "close": end,
                            "lines": [j for j in range(i + 1, end) if lines[j].strip()]})
                i = end + 1
                continue
        i += 1
    return out


def files(root):
    """The story's Markdown files by id, hidden ones (.claude) left out"""
    root = Path(root)
    for dirpath, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for n in sorted(names):
            if n.endswith(SUFFIX) and not n.startswith("."):
                p = Path(dirpath) / n
                yield str(p.relative_to(root)), p


def in_story(root):
    """Every draft in the story: {id, title, file, line (its first part's opening, from 1), lines (its text's
    non-blank lines), parts}, in the order of their ids"""
    found = {}
    for fid, p in files(root):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "<!-- draft " not in text:
            continue
        for part in parts(text):
            d = found.get(part["id"])
            if d is None:
                found[part["id"]] = {"id": part["id"], "title": part["title"], "file": fid, "line": part["open"] + 1,
                                     "lines": len(part["lines"]), "parts": 1}
            else:
                d["lines"] += len(part["lines"])
                d["parts"] += 1
    return sorted(found.values(), key=lambda d: int(d["id"][1:]))


def find(root, did):
    d = next((x for x in in_story(root) if x["id"] == did), None)
    if not d:
        raise StoryError(f"No draft {did} in this story: it was accepted or rejected, or never was.")
    return d


def next_id(root):
    """A new draft's id: past every id in the files and every one given before (kept in .story.json), counted under the
    story's lock, so a tree change at the same moment doesn't write an older count back (tree.py)"""
    root = Path(root)
    order = root / ORDER_FILE
    with locked(root):
        try:
            data = json.loads(order.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        data = data if isinstance(data, dict) else {}
        given = data.get("drafts", 0)
        given = given if isinstance(given, int) else 0
        n = max([given] + [int(d["id"][1:]) for d in in_story(root)]) + 1
        data["drafts"] = n
        write_json(order, data, ensure_ascii=False)
    return f"d{n}"


def body(text):
    """A draft's text as given: its blank lines at either end gone, no markers of its own"""
    lines = (text or "").replace("\r\n", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        raise StoryError("A draft needs its text on stdin.")
    if any(OPEN.match(x) or CLOSE.match(x) for x in lines):
        raise StoryError("A draft's text can't hold draft markers of its own.")
    return lines


def added(text, did, title, given, after_line=None):
    """The text with a new draft in it: at its end, or after its line after_line (from 1; 0: at the top), with a blank
    line between it and the text on either side"""
    lines = text.split("\n")
    if text.endswith("\n"):
        lines.pop()                      # the last newline isn't a line of its own
    block = [opening(did, clean_title(title))] + body(given) + [closing(did)]
    at = len(lines) if after_line is None else max(0, min(after_line, len(lines)))
    if any(p["open"] < at <= p["close"] for p in parts(text)):
        raise StoryError(f"Line {at} is inside a draft: a new one goes before or after it.")
    before, after = lines[:at], lines[at:]
    if before and before[-1].strip():
        block.insert(0, "")
    if after and after[0].strip():
        block.append("")
    return "\n".join(before + block + after) + "\n"


def replaced(text, did, given):
    """The text with draft did's text replaced: its first part gets the new text, any other parts go (an accepted line
    between them stays where it is)"""
    found = [p for p in parts(text) if p["id"] == did]
    if not found:
        raise StoryError(f"No draft {did} in this file.")
    lines = text.split("\n")
    new = body(given)
    for p in reversed(found[1:]):
        start, end = p["open"], p["close"] + 1
        # One blank line of those around it goes with it, so no gap of two is left
        if end < len(lines) and not lines[end].strip() and (start == 0 or not lines[start - 1].strip()):
            end += 1
        del lines[start:end]
    first = found[0]
    lines[first["open"] + 1:first["close"]] = new
    return "\n".join(lines)
