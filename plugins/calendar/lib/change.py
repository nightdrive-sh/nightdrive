#!/usr/bin/env python3
"""Changing an event: `calendar edit` (the window's editor and Claude's calendar_update), and `calendar restore`, its undo.

    change.py edit [--json] CALENDAR UID   stdin: a JSON object of what changes, the rest stays as it is:
                                         title, start, end, location, notes ("" clears those two), move_to (a calendar
                                         id or name the event goes to), reminder (minutes before
                                         the start, alarms.py; null: none), repeat, scope and occurrence (below)
    change.py restore [--json] UNDO        puts the event back as it was before the edit that printed UNDO

was (the window's editor) is the event as it was opened: title, start, end, location and notes, of the time occurrence
names for a recurring one. When the file says otherwise now (a sync brought the phone's change while the editor was
open), nothing is written: saving would put the old values back without a word (#4740), as delete's --check.

start and end are write.py's forms (YYYY-MM-DDTHH:MM, or YYYY-MM-DD for all day, whose end is its last day). A start
without an end keeps the event's length, unless it turns a timed event into an all-day one or back (an hour, a day).

The event keeps its UID and everything Calendar doesn't show (invitees, the phone's own fields; its alarms, unless a
reminder is given, which takes their place): only the fields above are written, with SEQUENCE one up, so the server
and the phone take it as a newer version. A move is the event written into the other calendar's folder and removed
from its own, then both synced, the old one first: iCloud refuses a UID that is in two calendars of the account at
once.

A recurring event (#2009) says which of its times change: scope "this" with occurrence, the time's start as calendar
events gives it, for that one time (a changed copy of it: series.py), or scope "all" for every time. For all, start
and end are those of the time occurrence names (the first without one), and every time moves by as much; repeat
(repeat.py's form, null for none) changes the rule, all of them or a single event's, which then repeats. One time
stays in its calendar and keeps the series' rule: move_to and repeat are every time's.

Each edit keeps the files as they were (STATE_DIR/undo, the last KEEP_UNDO), and restore puts them back only while
they are still as the edit left them: an undo an hour later mustn't write over a change made since, here or on the phone.
"""

import base64
import datetime as dt
import json
import re
import sys
import time
from pathlib import Path

import alarms
import calendars
import repeat
import series
import signal_emit
import sources
import write

UNDO_DIR = sources.STATE_DIR / "undo"
KEEP_UNDO = 100
FIELDS = ("title", "start", "end", "location", "notes", "move_to", "reminder", "repeat", "scope", "occurrence")


def new_span(data, old_start, old_end):
    """The start and DTEND the edit gives, checked as add() checks them, from the time's start and DTEND before"""
    start = write.when(data["start"], "start") if "start" in data else old_start
    all_day = not isinstance(start, dt.datetime)
    if data.get("end"):
        end = write.when(data["end"], "end")
        if isinstance(end, dt.datetime) == all_day:
            sys.exit("start and end are both days (all day) or both times.")
        end = end + dt.timedelta(days=1) if all_day else end
    elif isinstance(old_start, dt.datetime) == all_day:   # all day, or not, unlike before
        end = start + (dt.timedelta(days=1) if all_day else dt.timedelta(hours=1))
    else:
        end = start + (old_end - old_start)     # the start moved, or stayed: the length is kept
    if end <= start:
        sys.exit("end is before start.")
    return start, end


def relative(path):
    return str(Path(path).resolve().relative_to(sources.DATA_DIR.resolve()))


def inside(rel):
    """A snapshot's path as the file it names, checked to be an event's file: source/calendar/file.ics under DATA_DIR,
    links resolved. Anything that can write in the state folder could otherwise make an undo write or unlink any
    file the user can (as Tasks' store.inside, #1925)"""
    root = sources.DATA_DIR.resolve()
    parts = Path(rel).parts if isinstance(rel, str) else ()
    if len(parts) != 3 or Path(rel).is_absolute() or any(x in (".", "..") for x in parts) or not rel.endswith(".ics"):
        sys.exit(f"This undo names {rel!r}, not an event's file: nothing was changed.")
    p = (root / rel).resolve()
    if not p.is_relative_to(root) or len(p.relative_to(root).parts) != 3:
        sys.exit(f"This undo names {rel!r}, which leads out of the calendars' folder: nothing was changed.")
    return p


def snapshot(files):
    """files: [{path, before, after}] (bytes, or None for a file not there) to UNDO_DIR; the id restore() takes"""
    UNDO_DIR.mkdir(parents=True, exist_ok=True)
    sid = f"{time.time_ns():x}"
    keep = lambda b: None if b is None else base64.b64encode(b).decode()   # noqa: E731
    data = {"files": [{"path": relative(f["path"]), "before": keep(f["before"]), "after": keep(f["after"])}
                      for f in files]}
    tmp = UNDO_DIR / f"{sid}.tmp"
    tmp.write_text(json.dumps(data))
    tmp.replace(UNDO_DIR / f"{sid}.json")
    for old in sorted(UNDO_DIR.glob("*.json"))[:-KEEP_UNDO]:
        old.unlink(missing_ok=True)
    return sid


def put(path, content):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(content)
    tmp.replace(path)


def calendar_of(path):
    """The calendar a file of DATA_DIR is in, as calendars.calendars() has it"""
    folder = str(Path(path).parent)
    return next((c for c in calendars.calendars() if str(Path(c["path"]).resolve()) == folder), None)


def as_seen(events, main, scope, occurrence):
    """The event, or the time occurrence names, as calendar events shows it: title, start, end (an all-day one's last
    day), location, notes"""
    if scope is None:
        event, (start, end) = main, series.old_span(main)
    else:
        master = main if "recurrence-id" not in main else None
        rid, found = series.locate(master, events, occurrence)
        if found is not None:
            event, (start, end) = found, series.old_span(found)
        else:
            s, e = series.old_span(master)
            event, start, end = master, series.aware(rid), series.aware(rid) + (e - s)
    last = end - dt.timedelta(days=1) if not isinstance(start, dt.datetime) else end
    out = {"title": str(event.get("summary", "")), "start": write.shown(start), "end": write.shown(last),
           "location": str(event.get("location", "")), "notes": str(event.get("description", ""))}
    if end <= start:     # DTEND at its start (the phone writes such): khal shows it an hour long, its own end
        del out["end"]
    return out


def check_seen(was, now):
    """Exits when the event isn't as was says the editor opened it. Text compared by its words alone: khal, which the
    window reads it through, may tidy the spaces and line ends"""
    words = lambda v: " ".join(str(v or "").split())   # noqa: E731
    if any(words(was.get(k)) != words(now[k]) for k in now if k in was):
        sys.exit(f"Nothing changed: the event is {now['title']!r} at {now['start']} now, not as it was opened. Read it "
                 "again with calendar_events.")


def edit(calendar_id, uid, data):
    was = data.get("was")
    data = {k: v for k, v in data.items() if k in FIELDS}
    cal = write.writable(calendar_id)
    path, ics, events, main = write.event_parts(cal, uid)
    scope = series.scope(events, data)
    if isinstance(was, dict):
        try:
            now = as_seen(events, main, scope, data.get("occurrence"))
        except SystemExit:   # the time it was opened at is gone: the phone moved or deleted it
            sys.exit(f"Nothing changed: the event is no longer at {data.get('occurrence')} as it was opened. Read it "
                     "again with calendar_events.")
        check_seen(was, now)
    rule = repeat.spec(data["repeat"]) if "repeat" in data else None
    target = write.writable(data["move_to"].strip()) if (data.get("move_to") or "").strip() else cal
    if scope == "this" and target["id"] != cal["id"]:
        sys.exit("One time of a recurring event stays in its calendar: move every time (scope all).")
    if scope == "this" and "repeat" in data:
        sys.exit("The repeat is every time's: change it with scope all.")
    if scope == "this":
        event = series.override(ics, main, events, data["occurrence"])
        start, end = new_span(data, *series.old_span(event))
    elif scope == "all":
        event = main
        was = series.seen(main, events, data.get("occurrence"))
        start, end = series.move_all(ics, main, events, was, new_span(data, *was))
    else:
        event = main
        start, end = new_span(data, *series.old_span(main))
    title = data["title"].strip() if "title" in data else str(event.get("summary", ""))
    if not title.strip():
        sys.exit("An event needs a title.")
    for key in ("summary", "dtstart", "dtend", "duration"):
        event.pop(key, None)
    event.add("summary", title)
    event.add("dtstart", start)
    event.add("dtend", end)
    for key, field in (("location", "location"), ("notes", "description")):
        if key in data:
            event.pop(field, None)
            if (data[key] or "").strip():
                event.add(field, data[key].strip())
    if "reminder" in data:
        alarms.set_reminder(event, alarms.minutes(data["reminder"]))
    if "repeat" in data:
        series.set_repeat(ics, main, events, rule)
    if scope == "all" or (scope is None and rule is not None):
        series.prune(ics, main, events)
    series.bump(event)
    old = path.read_bytes()
    write.fit_timezones(ics)
    content = ics.to_ical()
    moved = target["id"] != cal["id"]
    dest = Path(target["path"]) / path.name if moved else path
    if moved and dest.exists():
        sys.exit(f"{target['name']} has a file {path.name} already: nothing was changed.")
    sid = snapshot([{"path": path, "before": old, "after": None if moved else content}]
                   + ([{"path": dest, "before": None, "after": content}] if moved else []))
    put(dest, content)
    if moved:
        path.unlink()
    last = end - dt.timedelta(days=1) if not isinstance(start, dt.datetime) else end
    signal_emit.change("calendar.event.changed", title, write.shown(start), write.shown(last), target, uid)
    synced = all([write.sync(cal)] + ([write.sync(target)] if moved else []))
    return {"uid": uid, "calendar": target["id"], "calendar_name": target["name"], "title": title,
            "start": write.shown(start), "end": write.shown(last), "all_day": not isinstance(start, dt.datetime),
            "when": write.span(start, last), "moved": moved, "synced": synced, "undo": sid,
            **({"scope": scope} if scope else {}),
            **({"repeat": repeat.read(main)["text"]} if "recurrence-id" not in main and repeat.read(main) else {}),
            **({} if synced else {"note": "Saved on this computer; the next sync takes it to the server. Changed on "
                                          "another device before that, the other device's version is kept."})}


def restore(sid):
    snap = UNDO_DIR / f"{sid}.json"
    if not re.fullmatch(r"[0-9a-f]+", sid or "") or not snap.is_file():
        sys.exit(f"Nothing to undo with {sid!r}: it is done already, or too old.")
    files = json.loads(snap.read_text())["files"]
    read = lambda b: None if b is None else base64.b64decode(b)   # noqa: E731
    # Every file checked before any is touched: one changed since leaves the whole edit as it is
    checked = [(inside(f["path"]), read(f["before"]), read(f["after"])) for f in files]
    for p, _, after in checked:
        if (p.read_bytes() if p.is_file() else None) != after:
            sys.exit("The event has changed since, so the undo would lose that: nothing was changed. "
                     "Change it back by hand if need be.")
    # Removals first, and their calendars synced first: a move undone must leave the other calendar before the UID
    # comes back to its own (iCloud refuses it in two). The calendars are found before the files change: one the undo
    # empties has no file left to be found by
    checked.sort(key=lambda x: x[1] is not None)
    cals = [c for c in (calendar_of(p) for p, _, _ in checked) if c]
    for p, before, _ in checked:
        if before is None:
            p.unlink(missing_ok=True)
        else:
            put(p, before)
    snap.unlink()
    synced = all([write.sync(c) for c in {c["id"]: c for c in cals}.values()])
    return {"restored": sid, "synced": synced}


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    if args[:1] == ["edit"] and len(args) == 3:
        try:
            data = json.load(sys.stdin)
        except ValueError:
            sys.exit("calendar edit reads what changes as a JSON object on stdin.")
        if not isinstance(data, dict):
            sys.exit("calendar edit reads what changes as a JSON object on stdin.")
        result = edit(args[1], args[2], data)
        text = f"Changed in {result['calendar_name']}: {result['title']} ({result['when']})"
    elif args[:1] == ["restore"] and len(args) == 2:
        result = restore(args[1])
        text = "Put back as it was before the edit."
    else:
        sys.exit(__doc__)
    print(json.dumps(result, ensure_ascii=False) if as_json else text)
    if not result["synced"]:
        print("Not synced yet: the next sync takes it to the server.", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
