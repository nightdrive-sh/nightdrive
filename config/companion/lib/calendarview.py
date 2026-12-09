"""Today's events from the computer's Calendar, for the home's Today tile (web/tiletoday.js, #4282, #4286):
GET /api/calendar/today (protocol.md › Calendar).

Everything comes from `calendar events TODAY TODAY+2 --json` (today and tomorrow, so the tile can go on past
midnight), cut to what a tile draws: no notes (they may hold anything, and the page doesn't show them), no uid or
file. khal takes a moment, and the page asks whenever the home is shown, so the answer is kept until something can
have changed it:
- an event added, changed or removed here or by a sync (calendar.event.added|changed|removed on the signal bus,
  heard by a thread of its own; a sync sends them for what the server brought, lib/sync_signals.py);
- a sync that ended (its snapshot file's time: a new calendar's events are only its baseline and send nothing);
- the day turning;
- MAX_AGE, in case the bus missed one (NO_BUS_AGE while there's no bus to hear).
Without the Calendar plugin on (the plugins file `nightdrive plugins installed` writes) the answer is
{installed: false}, and the tile isn't drawn.
"""
import datetime as dt
import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CALENDAR = REPO / "plugins/calendar/bin/calendar"
sys.path.insert(0, str(REPO / "config/signals"))
import wire  # noqa: E402  (the bus's paths, with no /run/user fallback: #3816)

PLUGINS = Path(os.path.expanduser("~/.cache/nightdrive/plugins"))
# Calendar's sync snapshot (plugins/calendar/lib/sync_signals.py SNAPSHOT): written at the end of every sync
SYNCED = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "calendar/before-sync.json"
TOPICS = ["calendar.event.added", "calendar.event.changed", "calendar.event.removed"]
DAYS = 2                # today and tomorrow
MAX_AGE = 15 * 60       # seconds an answer is kept with the bus heard
NO_BUS_AGE = 60         # … and without it
RETRY = 30              # seconds between tries to reach a bus that isn't there
TIMEOUT = 60            # khal's first run indexes every event
KEYS = ("title", "start", "end", "all_day", "location", "calendar_name", "color", "meeting")


def cut(e):
    """An event as the tile reads it: KEYS only, meeting as {url, service} or null"""
    m = e.get("meeting")
    return {"title": str(e.get("title") or ""), "start": str(e.get("start") or ""), "end": str(e.get("end") or ""),
            "all_day": bool(e.get("all_day")), "location": str(e.get("location") or ""),
            "calendar_name": str(e.get("calendar_name") or ""), "color": str(e.get("color") or ""),
            "meeting": {"url": str(m.get("url") or ""), "service": str(m.get("service") or "")}
            if isinstance(m, dict) and m.get("url") else None}


class Computer:
    def __init__(self, plugins=PLUGINS, calendar=CALENDAR, synced=SYNCED, listen=True):
        self.plugins, self.calendar, self.synced = Path(plugins), str(calendar), Path(synced)
        self.lock = threading.Lock()
        self.cached = None      # (key, at, answer)
        self.changes = 0        # bumped by each change heard on the bus
        self.heard = False      # the bus is connected: MAX_AGE, else NO_BUS_AGE
        self.listen = listen
        self.listener = None

    def installed(self):
        try:
            return "calendar" in {line.strip() for line in self.plugins.read_text().splitlines()}
        except OSError:
            return False

    def fetch(self, first, after):
        """`calendar events FIRST AFTER --json`'s events"""
        got = subprocess.run([self.calendar, "events", first.isoformat(), after.isoformat(), "--json"],
                             capture_output=True, text=True, timeout=TIMEOUT)
        if got.returncode != 0:
            raise OSError((got.stderr or got.stdout).strip() or "Calendar didn't answer")
        got = json.loads(got.stdout or "{}")
        events = got.get("events") if isinstance(got, dict) else None
        if not isinstance(events, list):     # a 500 with the reason, not a dropped request (#4781)
            raise ValueError("Calendar's answer has no events")
        return [e for e in events if isinstance(e, dict)]

    def _synced_at(self):
        try:
            return self.synced.stat().st_mtime_ns
        except OSError:
            return 0

    def today(self):
        """{installed, from, to, events}: today's and tomorrow's, as kept until something changed them"""
        if not self.installed():
            return {"installed": False}
        self._listen()
        first = dt.date.today()
        after = first + dt.timedelta(days=DAYS)
        with self.lock:
            key = (first, self.changes, self._synced_at())
            age = MAX_AGE if self.heard else NO_BUS_AGE
            if self.cached and self.cached[0] == key and time.monotonic() - self.cached[1] < age:
                return self.cached[2]
        events = [cut(e) for e in self.fetch(first, after)]
        answer = {"installed": True, "from": first.isoformat(), "to": after.isoformat(), "events": events}
        with self.lock:
            self.cached = (key, time.monotonic(), answer)
        return answer

    def changed(self):
        with self.lock:
            self.changes += 1

    # The bus

    def _listen(self):
        if self.listen and self.listener is None:
            self.listener = threading.Thread(target=self._follow, daemon=True, name="calendar-signals")
            self.listener.start()

    def _follow(self):
        """calendar.event.added|changed|removed from now on; with no bus (or it went away), a try every RETRY"""
        while True:
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                    s.connect(wire.stream_path())
                    with s.makefile("rwb") as f:
                        f.write(json.dumps({"op": "watch", "patterns": TOPICS}).encode() + b"\n")
                        f.flush()
                        self.heard = True
                        self.changed()      # what came while it wasn't heard
                        for line in f:
                            if line.strip():
                                self.changed()
            except (OSError, ValueError):
                pass
            self.heard = False
            time.sleep(RETRY)


# The server's side (server.py): (status, body) for GET /api/calendar/…

def get(view, parts):
    if parts != ["today"]:
        return 404, {"error": "Not found"}
    try:
        return 200, view.today()
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return 500, {"error": f"Calendar didn't answer: {e}"}
