#!/usr/bin/env python3
"""Curated's taste for Deck's Claude (#5215): the user's own words in ~/.config/deck/taste.md, which `deck taste` and so
Curated read, and the profile Deck builds from them and its own data (the shelf, what was played, earlier lists).

    taste.py read                 {path, exists, text}: taste.md as it is now
    taste.py write                taste.md anew from stdin's JSON {"text": …}: {path, lines, chars}
    taste.py snapshot             before a write: a copy of taste.md as it is, {"snapshot": FILE or "none"}
    taste.py restore SNAPSHOT     back to that copy ("none": there was no taste.md, so it goes)
    taste.py profile              `deck taste`, made small enough for Claude: notes, shelf, played_in_deck, not_on_spotify
                                  and the earlier lists as "Artist – Album" lines

Claude writes the whole file, not an edit of it: taste.md is short, and a whole file is one undo. The text is the
user's, so it is kept as written; only a missing last newline is added.

Errors go to stderr in words for a reader, with exit status 1: Claude reads them.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MOST = 20000              # characters taste.md may have: a few pages of favourites, not a catalogue
SNAPSHOT_AGE = 6 * 3600   # seconds; the undo log offers Undo for an hour, so older copies are only clutter
HISTORY_MOST = 600        # earlier suggestions in the profile, the newest; Deck's own check still sees them all
PROFILE_TIMEOUT = 60      # seconds for `deck taste`, which reads only files


class Failed(Exception):
    pass


def taste_path():
    return Path.home() / ".config/deck/taste.md"


def snapshots():
    return Path.home() / ".local/state/nightdrive/deck-undo"


def read():
    path = taste_path()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"path": str(path), "exists": False, "text": ""}
    except (OSError, UnicodeDecodeError) as e:
        raise Failed(f"Can't read {path}: {e}")
    return {"path": str(path), "exists": True, "text": text}


def put(path, text):
    """taste.md replaced in one step, so Deck or the window never reads half of it"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".taste.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write(given):
    if not isinstance(given, dict) or not isinstance(given.get("text"), str):
        raise Failed('write takes {"text": "…"} on stdin')
    text = given["text"]
    if not text.strip():
        raise Failed("That would leave taste.md empty. Say what to keep, or the user can delete the file themselves.")
    if len(text) > MOST:
        raise Failed(f"taste.md would be {len(text)} characters, over {MOST}: keep it to what matters most.")
    if not text.endswith("\n"):
        text += "\n"
    path = taste_path()
    put(path, text)
    return {"path": str(path), "lines": text.count("\n"), "chars": len(text)}


def snapshot():
    """A copy of taste.md for the undo; old copies of earlier changes go"""
    folder = snapshots()
    folder.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for old in folder.glob("taste-*.md"):
        if now - old.stat().st_mtime > SNAPSHOT_AGE:
            old.unlink(missing_ok=True)
    was = read()
    if not was["exists"]:
        return {"snapshot": "none"}
    fd, name = tempfile.mkstemp(dir=folder, prefix="taste-", suffix=".md")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(was["text"])
    return {"snapshot": name}


def restore(name):
    if name == "none":
        taste_path().unlink(missing_ok=True)
        return {"path": str(taste_path()), "exists": False}
    copy = Path(name)
    # Only a copy this made: the undo's argument comes from the log, and must not point anywhere else
    if copy.parent != snapshots() or not copy.name.startswith("taste-") or copy.suffix != ".md":
        raise Failed("That isn't a copy of taste.md this made.")
    try:
        text = copy.read_text(encoding="utf-8")
    except OSError:
        raise Failed("The copy of taste.md from before is gone (copies are kept for six hours).")
    put(taste_path(), text)
    return {"path": str(taste_path()), "exists": True}


def album_line(item):
    return f"{item.get('artist', '')} – {item.get('album', '')}"


def compact(profile):
    """`deck taste` is ~200 kB with a long history; Claude gets the same in lines, the newest suggestions first"""
    history = profile.get("history") or []
    recent = history[-HISTORY_MOST:][::-1]
    out = {
        "notes": profile.get("notes") or "",
        "shelf": [album_line(a) + (f" ({a['year']})" if a.get("year") else "") for a in profile.get("shelf") or []],
        "played_in_deck": profile.get("played_in_deck") or [],
        "not_on_spotify": profile.get("not_on_spotify") or [],
        "suggested_on_shelf": [album_line(h) for h in recent if h.get("on_shelf")],
        "suggested_rejected": [album_line(h) for h in recent if h.get("rejected") and not h.get("on_shelf")],
        "suggested_before": [album_line(h) for h in recent if not h.get("rejected") and not h.get("on_shelf")],
    }
    if len(history) > HISTORY_MOST:
        out["older_suggestions_left_out"] = len(history) - HISTORY_MOST
    return out


def profile():
    try:
        res = subprocess.run(["deck", "taste"], capture_output=True, text=True, timeout=PROFILE_TIMEOUT)
    except FileNotFoundError:
        raise Failed("Deck isn't installed (no deck command).")
    except subprocess.TimeoutExpired:
        raise Failed(f"deck taste took over {PROFILE_TIMEOUT} seconds.")
    if res.returncode != 0:
        why = (res.stderr or res.stdout).strip().splitlines()
        why = why[-1] if why else f"exit status {res.returncode}"
        if "Last.fm" in why:
            why += " (this Deck still uses Last.fm: update Deck, as a newer one reads only taste.md and its own data)"
        raise Failed(f"deck taste failed: {why.removeprefix('deck: ')}")
    try:
        return compact(json.loads(res.stdout))
    except ValueError:
        raise Failed("deck taste printed something other than JSON.")


def main(argv):
    action = argv[0] if argv else ""
    if action == "read" and len(argv) == 1:
        return read()
    if action == "write" and len(argv) == 1:
        try:
            given = json.load(sys.stdin)
        except ValueError:
            raise Failed('write takes {"text": "…"} on stdin')
        return write(given)
    if action == "snapshot" and len(argv) == 1:
        return snapshot()
    if action == "restore" and len(argv) == 2:
        return restore(argv[1])
    if action == "profile" and len(argv) == 1:
        return profile()
    raise Failed("usage: taste.py read | write | snapshot | restore SNAPSHOT | profile")


if __name__ == "__main__":
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
    except Failed as e:
        print(e, file=sys.stderr)
        sys.exit(1)
