#!/usr/bin/env python3
"""ICS calendars into the Google account that has them, once its sync works (#4068).

    google_move.py NAME     each [ics …] whose address is one of the account's calendars becomes that calendar

A Google calendar read by its private ICS address (`calendar subscribe`) is read only; the same calendar in a Google
account signed in with OAuth (`calendar google`) can be written. Kept both, every event would show twice, so after
the account's first sync each ICS calendar the account has goes: its name (calendars.conf's `name`) becomes the
account's `name COLLECTION = …`, its colour (picked here, or calendars.conf's) the account calendar's in
colors.json, the reminders already given stay given, and its section, its address in the keyring and its folder of
events go. Only what the account's sync brought is matched: a calendar it doesn't have stays an ICS one.

calendars.conf is the user's own text, so it is edited as lines, not rewritten by configparser (comments would go).
"""

import json
import shutil
import subprocess
import sys
import urllib.parse

import colors
import sources

KEYRING_SERVICE = "nightdrive-calendar"
SEEN = sources.STATE_DIR / "reminded.json"        # remind.py's: {"<calendar id>|<uid>|…": …}
SNOOZED = sources.STATE_DIR / "snoozed.json"
SNAPSHOT = sources.STATE_DIR / "before-sync.json"  # sync_signals.py's: {"events": {"<calendar id>/<file>": …}}


def ics_calendar_id(url):
    """The Google calendar's id in its private address (…/calendar/ical/<id>/private-…/basic.ics), lowercase, or ''"""
    parts = urllib.parse.urlparse(url).path.split("/")
    if "ical" not in parts or parts.index("ical") + 1 >= len(parts):
        return ""
    return urllib.parse.unquote(parts[parts.index("ical") + 1]).lower()


def section_bounds(lines, header):
    """(first, end) line indexes of the section [header]: its header line up to the next section; None if absent"""
    start = next((i for i, line in enumerate(lines) if line.strip() == f"[{header}]"), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    return start, end


def drop_section(text, header):
    lines = text.split("\n")
    found = section_bounds(lines, header)
    if not found:
        return text
    start, end = found
    while start > 0 and not lines[start - 1].strip():   # its blank line before it
        start -= 1
    return "\n".join(lines[:start] + lines[end:])


def add_option(text, header, line):
    """line into the section [header], after its last line that isn't blank"""
    lines = text.split("\n")
    start, end = section_bounds(lines, header)
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return "\n".join(lines[:end] + [line] + lines[end:])


def rename_keys(path, old, new, drop=False):
    """A state file's keys of the calendar old as new's (drop: taken out instead); a missing file is left alone"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    inner = data.get("events") if path == SNAPSHOT else data
    if not isinstance(inner, dict):
        return
    for key in [k for k in inner if k.startswith(old)]:
        value = inner.pop(key)
        if not drop:
            inner[new + key[len(old):]] = value
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def address(values):
    got = subprocess.run(["sh", "-c", values["url-cmd"]], capture_output=True, text=True)
    return got.stdout.strip() if got.returncode == 0 else ""


def forget(ics):
    """The ICS address out of the keyring: the calendar is the account's now"""
    subprocess.run(["secret-tool", "clear", "service", KEYRING_SERVICE, "ics", ics], capture_output=True)


def move(name):
    """[(ICS title, new calendar id)] moved into the Google account NAME"""
    base = sources.DATA_DIR / name
    have = {p.name.lower(): p.name for p in base.glob("*") if p.is_dir() and p.name != sources.FEED} if base.is_dir() else {}
    if not have:
        sys.exit(f"calendar: {name} has no calendars from Google yet: calendar sync {name}")
    moved = []
    for section, values in sources.own().items():
        kind, _, ics = section.partition(" ")
        if kind != "ics" or not values.get("url-cmd"):
            continue
        collection = have.get(ics_calendar_id(address(values)))
        if not collection:
            continue
        old, new = f"{ics}/{sources.FEED}", f"{name}/{collection}"
        text = sources.CALENDARS.read_text()
        title = values.get("name", ics)
        text = add_option(drop_section(text, section), f"google {name}", f"name {collection} = {title}")
        tmp = sources.CALENDARS.with_suffix(".tmp")
        tmp.write_text(text)
        tmp.replace(sources.CALENDARS)
        picked = colors.chosen()
        color = picked.pop(old, None) or values.get("color")
        if color and new not in picked:
            picked[new] = color.lower()
        colors.save(picked)
        rename_keys(SEEN, old + "|", new + "|")
        rename_keys(SNOOZED, old + "|", new + "|")
        # Its events leave the snapshot with their folder: else the next sync would announce each as removed
        rename_keys(SNAPSHOT, old + "/", "", drop=True)
        forget(ics)
        shutil.rmtree(sources.DATA_DIR / old, ignore_errors=True)
        if ics != name:
            try:
                (sources.DATA_DIR / ics).rmdir()
            except OSError:
                pass
        moved.append((title, new))
    return moved


def main(argv):
    if len(argv) != 1:
        sys.exit(__doc__)
    for title, new in move(argv[0]):
        print(f"{title}: now {new}, written to Google (its ICS address is gone from the keyring)")


if __name__ == "__main__":
    main(sys.argv[1:])
