"""Every print there has been, the latest first (#5441): the lines of each print's history.jsonl, and of those that went to
the trash, which keep their lines in the library's .history-trashed.jsonl so a deleted model's prints stay in it."""
import contextlib
import fcntl
import json
import os
import time

import library
from tell import material_label
from words import duration

# The library's own file of the trashed ones' prints: hidden, as all_projects() leaves a dotted name out
TRASHED = ".history-trashed.jsonl"
# The camera's picture of each finished print, by its history's `at` (watch.py writes it beside thumb.jpg, the latest)
PHOTOS = "photos"
STATES = {"done": "done", "stopped": "stopped", "failed": "failed"}


def trashed_path():
    return os.path.join(library.root(), TRASHED)


def photo_path(project, at):
    return project.path(PHOTOS, "%d.jpg" % at)


def keep_trashed(project):
    """Before the project goes to the trash: its prints into the library's own file, with what a row needs of it."""
    lines = project.history()
    if not lines:
        return
    keep = {"id": project.id, "name": project.data.get("name", project.id),
            "models": len(project.data.get("parts", [])) or None, "picture": project.data.get("picture")}
    with open(trashed_path(), "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)          # the window trashes several at once (trashAll)
        f.writelines(json.dumps({**e, **keep}, ensure_ascii=False) + "\n" for e in lines)


def read_trashed():
    """{(id, at): line}; a print trashed twice (restored in between) has its latest line."""
    out = {}
    with contextlib.suppress(FileNotFoundError), open(trashed_path(), encoding="utf-8") as f:
        for line in f:
            with contextlib.suppress(ValueError, KeyError, TypeError):
                e = json.loads(line)
                out[(e["id"], int(e["at"]))] = e
    return out


def state(entry, newest, deleted=False):
    """done, stopped or failed as the watch wrote it; one without a result is under way only when it is the latest of
    all, as the watch follows only that one (library.latest): an older one left open never had its end seen."""
    if entry.get("result") in STATES:
        return STATES[entry["result"]]
    return "running" if newest and not deleted else "unknown"     # a trashed one isn't printed (cli.trash asks)


def trashed_picture(src):
    """The model's picture, by its name in the cache: a cache moved (another home) still finds it."""
    name = src.get("picture")
    return os.path.join(library.cache(), os.path.basename(name)) if name else None


def row(entry, project=None, deleted=None):
    """A line of a history as `history --json` gives it."""
    src = deleted or {}
    p = project.data if project else {}
    photo = None
    if project and os.path.exists(photo_path(project, entry["at"])):
        photo = photo_path(project, entry["at"])
    return {"id": project.id if project else src["id"], "name": p.get("name") if project else src.get("name"),
            "deleted": project is None, "at": entry["at"], "seconds": entry.get("seconds"), "estimate": entry.get("estimate"),
            "result": entry.get("result"), "why": entry.get("why"), "rating": entry.get("rating"), "note": entry.get("note"),
            "material": entry.get("material"), "copies": entry.get("copies"), "grams": entry.get("grams"),
            "models": (len(p.get("parts", [])) or None) if project else src.get("models"),
            "photo": photo, "picture": library.cached_picture(project) if project else trashed_picture(src),
            "guard": guard_row(entry.get("guard"))}


def guard_row(g):
    """Claude's watch over it (#4477), None where it didn't watch: its looks, the tokens they took, and what it found."""
    if not g or not (g.get("on") or g.get("looks")):
        return None
    return {"looks": g.get("looks", 0), "tokens": g.get("tokens", 0), "cost": g.get("cost"),
            "found": [{"verdict": f.get("verdict"), "says": f.get("says")} for f in g.get("found", [])]}


def gather(limit=None, only=None):
    """Every print, the latest first; `limit` keeps that many, `only` (a model's id) its own (#5442), a deleted one's
    too. The states are told among all of them first: only the latest of all can be under way."""
    rows, seen = [], set()
    for project in library.all_projects():
        lines = project.history()
        for e in lines:
            with contextlib.suppress(KeyError, TypeError, ValueError):
                e["at"] = int(e["at"])
                seen.add((project.id, e["at"]))
                rows.append(row(e, project))
        # Before #5441 only the latest got a photo: thumb.jpg, which is its latest finished print's
        done = [r for r in rows if r["id"] == project.id and r["result"] == "done"]
        # A fresh picture only: one taken after it began, else an earlier print's still
        thumb = project.path("thumb.jpg")
        if done and not any(r["photo"] for r in done) and os.path.exists(thumb):
            latest = max(done, key=lambda r: r["at"])
            if os.path.getmtime(thumb) >= latest["at"]:
                latest["photo"] = thumb
    for key, e in read_trashed().items():
        if key not in seen:                 # restored meanwhile: its own folder has it
            rows.append(row(e, deleted=e))
    rows.sort(key=lambda r: -r["at"])
    for i, r in enumerate(rows):
        r["state"] = state(r, i == 0, r["deleted"])
        if r["photo"] and not os.path.exists(r["photo"]):
            r["photo"] = None
        r["image"] = r["photo"] or (r["picture"] if r["picture"] and os.path.exists(r["picture"]) else None)
    if only:
        rows = [r for r in rows if r["id"] == only]
    return rows[:limit] if limit else rows


WORDS = {"done": "done", "stopped": "stopped", "failed": "failed", "running": "printing", "unknown": "not known"}


def amount(r):
    if r["models"]:
        return "%d model%s" % (r["models"], "" if r["models"] == 1 else "s")
    n = r["copies"] or 1
    return "1 copy" if n == 1 else "%d copies" % n


def line(r):
    """"2026-12-18 09:12  Pipe hook  PLA, 2 copies, 1 h 4 min  done: came loose"."""
    how = WORDS[r["state"]] + (": " + r["why"] if r["why"] and r["state"] != "done" else "")
    if r["state"] == "done" and (r["note"] or r["rating"] not in (None, "none")):
        how += ": " + (r["note"] or library.RATINGS.get(r["rating"], r["rating"]))
    took = duration(r["seconds"]) if r["seconds"] else None
    what = ", ".join(x for x in (material_label(r["material"]), amount(r), took) if x)
    return "%s  %s%s  %s  %s" % (time.strftime("%Y-%m-%d %H:%M", time.localtime(r["at"])), r["name"],
                                  " (deleted)" if r["deleted"] else "", what, how)
