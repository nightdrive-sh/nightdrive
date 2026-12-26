"""The calendar's copy on the Hub (#4285, protocol.md › The calendar copy): today's and tomorrow's events as
GET /api/calendar/today gives them (calendarview.py), written to the Hub joined as companion/<host>/calendar.json, so
Nightdrive's iOS app can show the home's Today tile, dimmed, while this computer is off or asleep.

Written as the sessions' snapshot is (snapshot.Writer, its own thread): when the events change (calendarview's bus
count or a sync's end, looked at every CHECK seconds: a counter and a stat, no khal), when the day turns, once a
HEARTBEAT when nothing changes (so `at` stays fresh), and before sleep or shutdown (flush: state.save, server.py).
Nothing is written without a Hub or without the Calendar plugin on. Only calendarview.cut's fields go: no notes, ids
or reminders.
"""
import datetime as dt
import json
import threading
import time

import calendarview
import snapshot

FILE = "calendar.json"
FORMAT = 1
CHECK = 30              # seconds between looks at whether the events can have changed
HEARTBEAT = 3600        # seconds after which the same events are read and written again, for a fresh `at`


def shape(answer):
    """The answer as the copy has it: installed, from, to and the events cut again (whatever the view gave)."""
    return {"installed": True, "from": str(answer.get("from") or ""), "to": str(answer.get("to") or ""),
            "events": [calendarview.cut(e) for e in answer.get("events") or []]}


def document(shaped, name, at):
    """{format, host, at (epoch ms: when the events were read), installed, from, to, events}"""
    return json.dumps({"format": FORMAT, "host": name, "at": int(at * 1000), **shaped},
                      ensure_ascii=False, separators=(",", ":")).encode()


class Copy:
    def __init__(self, view, writer=None, clock=time.time, today=dt.date.today, gone=None):
        self.view = view
        self.writer = writer or snapshot.Writer(file=FILE, shape=shape, make=document, heartbeat=HEARTBEAT, gone=gone)
        self.clock, self.today = clock, today
        self.key = None         # what the last read was of: (day, the bus's count, the sync's time)
        self.read_at = 0.0
        self.lock = threading.Lock()
        self.thread = None

    def wanted(self):
        return self.writer.joined() and self.view.installed()

    def _key(self):
        return (self.today(), self.view.changes, self.view._synced_at())

    def look(self, force=False):
        """Read the events and offer them when they can have changed (or force). True when offered."""
        if not self.wanted():
            return False
        with self.lock:
            key = self._key()
            if not force and key == self.key and self.clock() - self.read_at < HEARTBEAT:
                return False
            try:
                answer = self.view.today()
            except Exception as e:      # khal failing: the copy keeps what it had, the next look tries again
                print("companion: calendar not read for the Hub:", e, flush=True)
                return False
            if not answer.get("installed"):
                return False
            # the key as before the read: a change during it makes the next look read again
            self.key, self.read_at = key, self.clock()
        self.writer.offer(answer)
        return True

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self._loop, daemon=True, name="calendar-copy")
            self.thread.start()

    def _loop(self):
        while True:
            try:
                self.look()
            except Exception as e:
                print("companion: calendar copy:", e, flush=True)
            time.sleep(CHECK)

    def flush(self, fresh=True, timeout=None):
        """Before sleep (fresh: read again, from the view's cache as a rule) or at shutdown: written now."""
        if fresh:
            self.look(force=True)
        return self.writer.flush(timeout)
