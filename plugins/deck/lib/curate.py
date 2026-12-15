#!/usr/bin/env python3
"""A Curated list made in Deck's Claude (#5215), a new one or a themed one ("90s shoegaze"), through Deck's own path:
`deck curate submit [--dry-run]`, which finds each album on Spotify and keeps out what is on the shelf, was suggested
before or has been heard, as the weekly run's lists are checked (Deck's curate/prompt.md). Only the candidates come
from the conversation.

    curate.py check               stdin's JSON {"albums": [{artist, album, reason, genre}…]}: Deck's report of a dry
                                  run (accepted, rejected and why, unused, missing, searches_left); nothing is written
    curate.py write               the same, written as Curated's list: Deck's report
    curate.py snapshot            before a write: copies of curated.json and curated-history.json, {"snapshot": DIR}
    curate.py restore SNAPSHOT    back to those copies: the list before, and its history without the albums written

Errors go to stderr in words for a reader, with exit status 1: Claude reads them.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FILES = ("curated.json", "curated-history.json")
MOST = 30                 # candidates in one call: Deck's list is 20, with a few spares
FIELD_MOST = 400          # characters in a candidate's field: a reason is a sentence or two
SUBMIT_TIMEOUT = 240      # seconds: each new candidate is a Spotify search
SNAPSHOT_AGE = 6 * 3600   # seconds; the undo log offers Undo for an hour


class Failed(Exception):
    pass


def data_dir():
    return Path.home() / ".local/share/deck"


def snapshots():
    return Path.home() / ".local/state/nightdrive/deck-undo"


def candidates(given):
    """The albums as Deck's submit takes them, each field a short string"""
    albums = given.get("albums") if isinstance(given, dict) else None
    if not isinstance(albums, list) or not albums:
        raise Failed('Give the albums as {"albums": [{"artist", "album", "reason", "genre"}…]}.')
    if len(albums) > MOST:
        raise Failed(f"{len(albums)} albums: at most {MOST} at a time (Curated's list is 20, with a few spares).")
    out = []
    for i, a in enumerate(albums, 1):
        if not isinstance(a, dict):
            raise Failed(f"Album {i} isn't an object with artist, album, reason and genre.")
        item = {}
        for key in ("artist", "album", "reason", "genre"):
            value = a.get(key, "")
            if not isinstance(value, str) or len(value) > FIELD_MOST:
                raise Failed(f"Album {i}'s {key} must be text of at most {FIELD_MOST} characters.")
            item[key] = value.strip()
        if not item["artist"] or not item["album"]:
            raise Failed(f"Album {i} needs its artist and album.")
        if not item["reason"]:
            raise Failed(f"Album {i} ({item['artist']} – {item['album']}) needs its reason: Curated shows it.")
        out.append(item)
    return out


def submit(given, dry_run):
    argv = ["deck", "curate", "submit", *(["--dry-run"] if dry_run else [])]
    try:
        res = subprocess.run(argv, input=json.dumps(candidates(given), ensure_ascii=False), capture_output=True,
                             text=True, timeout=SUBMIT_TIMEOUT)
    except FileNotFoundError:
        raise Failed("Deck isn't installed (no deck command).")
    except subprocess.TimeoutExpired:
        raise Failed(f"deck curate submit took over {SUBMIT_TIMEOUT} seconds; Spotify may be slow. Try again later.")
    if res.returncode != 0:
        why = (res.stderr or res.stdout).strip().splitlines()
        why = why[-1].removeprefix("deck: ") if why else f"exit status {res.returncode}"
        raise Failed(f"deck curate submit failed: {why}")
    try:
        return json.loads(res.stdout)
    except ValueError:
        # A Deck whose report isn't JSON: its words as they are
        return {"report": res.stdout.strip()}


def snapshot():
    folder = snapshots()
    folder.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for old in folder.glob("curated-*"):
        if old.is_dir() and now - old.stat().st_mtime > SNAPSHOT_AGE:
            shutil.rmtree(old, ignore_errors=True)
    copy = Path(tempfile.mkdtemp(dir=folder, prefix="curated-"))
    for name in FILES:
        src = data_dir() / name
        if src.exists():
            shutil.copy2(src, copy / name)
    return {"snapshot": str(copy)}


def restore(name):
    copy = Path(name)
    # Only a copy this made: the undo's argument comes from the log
    if copy.parent != snapshots() or not copy.name.startswith("curated-") or not copy.is_dir():
        raise Failed("That isn't a copy of Curated this made, or it is gone (copies are kept for six hours).")
    for name in FILES:
        src, dst = copy / name, data_dir() / name
        if src.exists():
            # Through a file beside it, so Deck and the window never read half of one
            tmp = dst.with_name(f".{name}.restore")
            shutil.copy2(src, tmp)
            tmp.replace(dst)
        else:
            dst.unlink(missing_ok=True)
    return {"restored": True}


def main(argv):
    action = argv[0] if argv else ""
    if action in ("check", "write") and len(argv) == 1:
        try:
            given = json.load(sys.stdin)
        except ValueError:
            raise Failed('Give the albums as JSON: {"albums": […]}.')
        return submit(given, dry_run=action == "check")
    if action == "snapshot" and len(argv) == 1:
        return snapshot()
    if action == "restore" and len(argv) == 2:
        return restore(argv[1])
    raise Failed("usage: curate.py check | write | snapshot | restore SNAPSHOT")


if __name__ == "__main__":
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
    except Failed as e:
        print(e, file=sys.stderr)
        sys.exit(1)
