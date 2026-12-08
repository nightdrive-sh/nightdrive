"""Calendar on the signal bus (docs/signals.md, signals.json, Dashboard #3770).

- calendar.event.added, .changed and .removed: from write.py and change.py (the window and Claude's tools both run
  them; by: user or claude), and from a sync (sync_signals.py; by: sync).
- calendar.event.starting, .started and .ended: from the minute timer (remind.py), which plans the reminders already.
  starting comes with each of an event's reminders (its own, or the default), started and ended at its start and end.
- calendar.invitation: Mail sends it for an invitation that arrives (its lib/signal_emit.py), from what `calendar
  invite` reads of it; the catalogue entry is here, with the calendar's other signals.

Sending never waits: one datagram to the bus's emit socket, and with no bus nothing is sent and nothing fails, so a
change never depends on the bus. Kept to the standard library.
"""

import datetime as dt
import json
import os
import socket
import time
import uuid

SRC = "calendar"
FIELD_MAX = 300       # characters of a title in a signal
EACH_MAX = 20         # signals a timer's check or a sync sends at most (the bus passes 20 a second per topic)


def socket_path():
    """The bus's emit socket, or None without XDG_RUNTIME_DIR: the session and its units always have it, a test's bare
    environment doesn't, and must not reach the user's bus through /run/user/UID"""
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive", "emit.sock") if base else None


def by():
    """Who made the change: Claude's tools run the command with NIGHTDRIVE_MCP set (config/mcp), else the user"""
    return "claude" if os.environ.get("NIGHTDRIVE_MCP") else "user"


def send(topic, data, key=None):
    """One event to the bus; False when it isn't running"""
    msg = {"v": 1, "t": topic, "kind": "event", "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC,
           "data": data, **({"key": key} if key else {})}
    path = socket_path()
    if path is None:
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), path)
        return True
    except OSError:
        return False
    finally:
        s.close()


def event(title, start, end, calendar, calendar_id, uid, **extra):
    """An event's signal data: start and end as write.py shows them (local "YYYY-MM-DDTHH:MM", or a day for an
    all-day event, whose end is its last day); calendar is its name, calendar_id what calendar_events takes"""
    return {"title": (title or "")[:FIELD_MAX], "start": start or "", "end": end or "", "calendar": calendar or "",
            "calendar_id": calendar_id or "", "uid": uid or "", **extra}


def change(topic, title, start, end, cal, uid, who=None):
    """An event added, changed or removed here; cal is calendars.py's {id, name}. The key is the uid, so a rule can
    follow one event"""
    data = event(title, start, end, cal.get("name"), cal.get("id"), uid, by=who or by())
    return send(topic, data, key=uid)


def short(iso):
    """remind.py's aware ISO time as write.py shows one: "2026-11-27T10:00", or the day of an all-day event"""
    return iso[:16] if "T" in iso else iso[:10]


def moment(a, now):
    """A planned moment of remind.py's (kind reminder, start or end) as its signal: starting, started or ended, with
    minutes until the start (0 once it has come)"""
    topic = {"reminder": "calendar.event.starting", "start": "calendar.event.started",
             "end": "calendar.event.ended"}.get(a.get("kind"))
    if topic is None:
        return False
    start = dt.datetime.fromisoformat(a["start"])
    end = a["end"]
    if a.get("all_day"):   # the plan's end is the midnight after; write.py's is the last day
        end = (dt.datetime.fromisoformat(end) - dt.timedelta(days=1)).date().isoformat()
    extra = {"minutes": max(0, round((start - now).total_seconds() / 60))} if topic.endswith("starting") else {}
    if a.get("location"):
        extra["location"] = a["location"][:FIELD_MAX]
    data = event(a.get("title"), a["day"] if a.get("all_day") else short(a["start"]), short(end),
                 a.get("calendar_name"), a.get("calendar"), a.get("uid"), all_day=bool(a.get("all_day")), **extra)
    return send(topic, data, key=a.get("uid"))


def reminder(data):
    """A reminder's notification, as calendar.reminder (notice.data): the bus shows it from the catalogue's template"""
    return send("calendar.reminder", data, key=data.get("uid"))


def muted(topic):
    """Whether the user muted TOPIC's default notification (`nightdrive rules mute default:TOPIC`): Nightdrive's
    rules_defaults.muted, read here so Calendar needs nothing of Nightdrive's"""
    try:
        with open(os.path.expanduser("~/.local/state/nightdrive/rules-defaults.json"), encoding="utf-8") as f:
            return "default:" + topic in json.load(f).get("muted", [])
    except (OSError, ValueError, AttributeError, TypeError):
        return False
