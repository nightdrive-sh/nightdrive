#!/usr/bin/env python3
"""A Curated list made in Deck's Claude (#5215), a new one or a themed one ("90s shoegaze"), through Deck's own path:
`deck curate submit [--dry-run]`, which finds each album on Spotify and keeps out what is on the shelf, was suggested
before or has been heard, as the weekly run's lists are checked (Deck's curate/prompt.md). Only the candidates come
from the conversation.

    curate.py check               stdin's JSON {"albums": [{artist, album, reason, genre}…]}: Deck's report of a dry
                                  run (accepted, rejected and why, unused, missing, searches_left); nothing is written
    curate.py write               the same, written as Curated's list: Deck's report, with list_created (the new list's)
    curate.py snapshot            before a write: copies of curated.json and curated-history.json, {"snapshot": DIR}
    curate.py restore SNAPSHOT CREATED   the list before, while the one there is still the write's (CREATED), and the
                                  history without the rows the write added; what the user said Not for me to stays,
                                  and so does any other change to the history since (review of #5215)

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


CHAT_KEY = "deck"         # deck_chat.CHAT.key: Deck's one conversation
CARD = "curated:"         # a card's ref: this and the list's created time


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
        report = json.loads(res.stdout)
    except ValueError:
        # A Deck whose report isn't JSON: its words as they are
        report = {"report": res.stdout.strip()}
    if not isinstance(report, dict):
        report = {"report": report}
    if not dry_run:
        # Which list this wrote, for the undo: it takes back only this one, not a newer list made since
        written = load(data_dir() / "curated.json") or {}
        report["list_created"] = written.get("created", "")
        told(written)
    return report


def told(written):
    """The list a card in Deck's own conversation (#5471), by its created time: once another list takes its place the
    card says it is no longer here. Only from that conversation (claude_chat.added_here); only a card, never an error"""
    created = written.get("created", "") if isinstance(written, dict) else ""
    if not created:
        return
    try:
        sys.path.append(str(Path(__file__).resolve().parents[1] / "app" / "kit"))
        import claude_chat
        albums = written.get("albums") or []
        claude_chat.added_here(CHAT_KEY, [(CARD + created, f"Curated list · {len(albums)} albums")])
    except Exception:       # noqa: BLE001  (the list is written, and the report says so)
        pass


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise Failed(f"Can't read {path}.")


def put(path, data):
    """Through a file beside it, so Deck and the window never read half of one"""
    tmp = path.with_name(f".{path.name}.restore")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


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


def restore(name, created):
    copy = Path(name)
    # Only a copy this made: the undo's argument comes from the log
    if copy.parent != snapshots() or not copy.name.startswith("curated-") or not copy.is_dir():
        raise Failed("That isn't a copy of Curated this made, or it is gone (copies are kept for six hours).")
    data = data_dir()
    now = load(data / "curated.json") or {}
    # A newer list (New list, the weekly run, another of Claude's) is the user's now: undoing this one would lose it
    if not created or now.get("created") != created:
        raise Failed("Curated has a newer list since, so this one wasn't undone.")
    before_list = load(copy / "curated.json")
    before_history = load(copy / "curated-history.json") or []
    history = load(data / "curated-history.json") or []
    if not isinstance(history, list) or not isinstance(before_history, list):
        raise Failed("Curated's history isn't a list, so nothing was undone.")
    # The rows the write added go, unless the user has said Not for me to one since: Deck's check keeps that out
    had = {(h.get("uri"), h.get("round")) for h in before_history if isinstance(h, dict)}
    kept = [h for h in history if not isinstance(h, dict) or (h.get("uri"), h.get("round")) in had or h.get("rejected")]
    put(data / "curated-history.json", kept)
    if before_list is None:
        (data / "curated.json").unlink(missing_ok=True)
    else:
        put(data / "curated.json", before_list)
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
    if action == "restore" and len(argv) == 3:
        return restore(argv[1], argv[2])
    raise Failed("usage: curate.py check | write | snapshot | restore SNAPSHOT CREATED")


if __name__ == "__main__":
    try:
        print(json.dumps(main(sys.argv[1:]), ensure_ascii=False))
    except Failed as e:
        print(e, file=sys.stderr)
        sys.exit(1)
