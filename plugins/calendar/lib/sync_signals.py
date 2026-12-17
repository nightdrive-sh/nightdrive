#!/usr/bin/env python3
"""What a sync brought from the server, on the signal bus (signal_emit.py, #3770): calendar.event.added, .changed
and .removed with by: sync.

    sync_signals.py before    the events as they are, kept for after (bin/calendar's sync, before vdirsyncer and
                              the ICS feeds)
    sync_signals.py after     what changed since before, sent; the snapshot stays for the next sync's before

Each event file's size and time are compared before and after: the edits made here (write.py, change.py) were written
before the snapshot and sent their own signal, so only the server's come out. A calendar folder seen for the first
time is only the baseline (a new account would announce every event it has), and a sync sends at most EACH_MAX.

There are thousands of event files and icalendar takes seconds to read them all, so an event's title and times are
read from its lines (its first VEVENT's SUMMARY, DTSTART, DTEND and UID), and only for a file that changed since the
last snapshot: the rest are taken from it. A removed event's title is the one the snapshot had.
"""

import datetime as dt
import json
import re
import sys
import zoneinfo

import signal_emit
import sources

SNAPSHOT = sources.STATE_DIR / "before-sync.json"   # {"events": {file id: [size, mtime_ns, title, start, end, uid]}}
STAMP = re.compile(r"(\d{8})(?:T(\d{6})(Z?))?")


def shown(params, value, zone=None):
    """A DTSTART or DTEND line's value as write.py shows one: a day, or the local "YYYY-MM-DDTHH:MM" (zone None: the
    system's, or TZ's)"""
    m = STAMP.fullmatch(value.strip())
    if not m:
        return ""
    day, clock, utc = m.groups()
    if not clock:
        return f"{day[:4]}-{day[4:6]}-{day[6:]}"
    t = dt.datetime.strptime(day + clock, "%Y%m%d%H%M%S")
    tzid = re.search(r"TZID=\"?([^;:\"]+)", params)
    try:
        if utc:
            t = t.replace(tzinfo=dt.timezone.utc).astimezone(zone)
        elif tzid:
            t = t.replace(tzinfo=zoneinfo.ZoneInfo(tzid.group(1))).astimezone(zone)
    except (ValueError, KeyError):
        pass   # a zone of Outlook's own name: its clock as written
    return t.strftime("%Y-%m-%dT%H:%M")


def read_event(path, zone=None):
    """[title, start, end, uid] of the file's first VEVENT, from its lines; all-day ends as write.py's last day"""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    text = re.sub(r"\r?\n[ \t]", "", text)   # unfolded
    i = text.find("BEGIN:VEVENT")
    if i < 0:
        return None
    found = {}
    for line in text[i:].splitlines()[1:]:
        if line.startswith("END:VEVENT") or line.startswith("BEGIN:"):
            break
        head, sep, value = line.partition(":")
        name, _, params = head.partition(";")
        if sep and name.upper() in ("SUMMARY", "DTSTART", "DTEND", "UID") and name.upper() not in found:
            found[name.upper()] = (params, value)
    title = found.get("SUMMARY", ("", ""))[1].replace("\\,", ",").replace("\\;", ";").replace("\\n", " ")
    start = shown(*found["DTSTART"], zone) if "DTSTART" in found else ""
    end = shown(*found["DTEND"], zone) if "DTEND" in found else ""
    if end and "T" not in end:   # iCalendar's all-day DTEND is the day after
        end = (dt.date.fromisoformat(end) - dt.timedelta(days=1)).isoformat()
    return [title.strip()[:signal_emit.FIELD_MAX], start, end, found.get("UID", ("", ""))[1].strip()]


def snapshot(root=None, known=None, zone=None):
    """{file id: [size, mtime_ns, title, start, end, uid]} of every event file; known: the last one, reused for the
    files that haven't changed"""
    root = root or sources.DATA_DIR
    known = known or {}
    out = {}
    for p in root.glob("*/*/*.ics"):
        try:
            st = p.stat()
        except OSError:
            continue
        fid = str(p.relative_to(root))
        was = known.get(fid)
        if was and was[:2] == [st.st_size, st.st_mtime_ns]:
            out[fid] = was
            continue
        ev = read_event(p, zone)
        if ev is not None:
            out[fid] = [st.st_size, st.st_mtime_ns] + ev
    return out


def changes(before, after):
    """[(topic, file id)]; a calendar folder (source/calendar) with no file in before is the baseline"""
    folders = {f.rsplit("/", 1)[0] for f in before}
    out = []
    for fid, now in after.items():
        if fid.rsplit("/", 1)[0] not in folders:
            continue
        if fid not in before:
            out.append(("calendar.event.added", fid))
        elif now[:2] != before[fid][:2]:
            out.append(("calendar.event.changed", fid))
    out += [("calendar.event.removed", fid) for fid in before if fid not in after]
    return out


def load():
    try:
        return json.loads(SNAPSHOT.read_text(encoding="utf-8")).get("events", {})
    except (OSError, ValueError, AttributeError):
        return {}


def save(events):
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    tmp = SNAPSHOT.with_suffix(".tmp")
    tmp.write_text(json.dumps({"events": events}, ensure_ascii=False), encoding="utf-8")
    tmp.replace(SNAPSHOT)


def before(root=None):
    save(snapshot(root, load()))


def after(root=None):
    was = load()
    if not was:
        return 0
    now = snapshot(root, was)
    sent = 0
    for topic, fid in changes(was, now):
        if sent >= signal_emit.EACH_MAX:
            break
        title, start, end, uid = (now if fid in now else was)[fid][2:6]
        source, calendar, _ = fid.split("/", 2)
        cal = {"id": f"{source}/{calendar}", "name": calendar_name(root, source, calendar)}
        sent += signal_emit.change(topic, title, start, "" if topic.endswith("removed") else end, cal,
                                   uid or fid, who="sync")
    save(now)
    return sent


def calendar_name(root, source, calendar):
    """Its shown name, as calendars.py has it (vdirsyncer's displayname, an ICS source's title), without importing it"""
    root = root or sources.DATA_DIR
    try:
        return (root / source / calendar / "displayname").read_text(encoding="utf-8").strip() or calendar
    except OSError:
        s = next((s for s in sources.sources() if s["name"] == source), {})
        return s.get("title") or calendar


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["before"]:
            before()
        elif sys.argv[1:] == ["after"]:
            after()
        else:
            sys.exit(__doc__)
    except Exception as e:   # noqa: BLE001 - a signal that can't go never fails the sync
        print(f"Calendar's signals: {e}", file=sys.stderr)
