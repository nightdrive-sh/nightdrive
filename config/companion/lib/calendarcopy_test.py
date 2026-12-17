#!/usr/bin/env python3
"""The calendar's copy on the Hub (calendarcopy.py, #4285): what is written (the tile's fields, no notes, ids or
reminders) and when (a change heard, a sync, the day turning, the heartbeat, a flush; never without a Hub or the
Calendar plugin), with a fake `calendar` command and the Hub in memory (config/hub/lib/testhub.py).

    .github/ci/check.py --test config/companion/lib/calendarcopy_test.py
"""
import datetime as dt
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="calendarcopy-test-"))
os.environ["XDG_STATE_HOME"] = str(TMP / "state")
os.environ["XDG_CACHE_HOME"] = str(TMP / "cache")
sys.path.insert(0, str(HERE))
import calendarcopy  # noqa: E402
import calendarview  # noqa: E402
import snapshot  # noqa: E402
import testhub  # noqa: E402  (config/hub/lib, on the path through snapshot)

EVENT = {"uid": "a", "calendar": "icloud/x", "title": "Stand-up", "start": "2026-12-03T09:00",
         "end": "2026-12-03T09:15", "all_day": False, "location": "Room 4", "notes": "the door code is 1234",
         "url": "https://meet.google.com/abc", "recurring": True,
         "meeting": {"url": "https://meet.google.com/abc", "service": "Google Meet"},
         "calendar_name": "Work", "color": "#4C8BF5", "reminder": 10, "repeat": {"every": "week"}}
FAKE = """#!/bin/sh
echo "$@" >> "{log}"
cat "{out}"
"""


class Clock:
    def __init__(self):
        self.now = 1796199610.0

    def __call__(self):
        return self.now


class CopyTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=TMP))
        self.log, self.out = self.dir / "log", self.dir / "out.json"
        self.events([EVENT])
        cmd = self.dir / "calendar"
        cmd.write_text(FAKE.format(log=self.log, out=self.out))
        cmd.chmod(0o755)
        self.plugins = self.dir / "plugins"
        self.plugins.write_text("calendar\n")
        self.synced = self.dir / "before-sync.json"
        self.view = calendarview.Computer(self.plugins, cmd, self.synced, listen=False)
        self.hub = testhub.TestHub()
        self.addCleanup(self.hub.stop)
        self.cfg = {"url": self.hub.url}
        self.clock, self.day = Clock(), dt.date(2026, 12, 3)
        # MIN_GAP 0: each offer is written as soon as the writer's thread sees it
        p = mock.patch.object(snapshot, "MIN_GAP", 0)
        p.start()
        self.addCleanup(p.stop)
        self.copy = calendarcopy.Copy(self.view, self.writer(), clock=self.clock, today=lambda: self.day)

    def writer(self, config=None):
        return snapshot.Writer(name="desk", clock=self.clock, config=config or (lambda: self.cfg), file=calendarcopy.FILE,
                               shape=calendarcopy.shape, make=calendarcopy.document, heartbeat=calendarcopy.HEARTBEAT)

    def events(self, events):
        self.out.write_text(json.dumps({"events": events}))

    def on_hub(self):
        body = self.hub.live("companion").get("desk/calendar.json")
        return json.loads(body) if body else None

    def written(self):
        """The copy written now (flush, not the thread: no waiting)"""
        self.assertTrue(self.copy.writer.flush())
        return self.on_hub()

    def test_what_is_written(self):
        self.assertTrue(self.copy.look())
        got = self.written()
        self.assertEqual((got["format"], got["host"], got["at"]), (1, "desk", 1796199610000))
        self.assertTrue(got["installed"])
        self.assertEqual(got["from"], dt.date.today().isoformat())
        e = got["events"][0]
        self.assertEqual(set(e), set(calendarview.KEYS))
        self.assertEqual(e["meeting"], {"url": "https://meet.google.com/abc", "service": "Google Meet"})
        self.assertNotIn("1234", json.dumps(got))          # no notes, nor uid, reminder or repeat
        self.assertEqual(set(got), {"format", "host", "at", "installed", "from", "to", "events"})

    def test_the_shape_cuts_whatever_it_is_given(self):
        shaped = calendarcopy.shape({"installed": True, "from": "a", "to": "b", "events": [EVENT], "extra": 1})
        self.assertNotIn("notes", shaped["events"][0])
        self.assertNotIn("extra", shaped)

    def test_not_read_again_until_something_changed(self):
        self.assertTrue(self.copy.look())
        self.assertFalse(self.copy.look())                 # nothing changed: not even the view's cache is asked
        self.view.changed()                                 # calendar.event.* heard on the bus
        self.assertTrue(self.copy.look())
        self.assertFalse(self.copy.look())
        self.synced.write_text("{}")                        # a sync ended
        self.assertTrue(self.copy.look())
        self.day = dt.date(2026, 12, 4)                     # midnight
        self.assertTrue(self.copy.look())
        self.clock.now += calendarcopy.HEARTBEAT            # an hour with no change: read again, for a fresh `at`
        self.assertTrue(self.copy.look())

    def test_a_change_reaches_the_hub(self):
        self.copy.look()
        self.assertEqual(self.written()["events"][0]["title"], "Stand-up")
        self.events([dict(EVENT, title="Retro")])
        self.view.changed()
        self.copy.look()
        self.assertEqual(self.written()["events"][0]["title"], "Retro")

    def test_the_writers_thread_writes_it(self):
        self.copy.look()
        for _ in range(150):
            if self.on_hub():
                break
            time.sleep(0.02)
        self.assertEqual(self.on_hub()["events"][0]["title"], "Stand-up")

    def test_flush_before_sleep_reads_and_writes(self):
        self.copy.look()
        self.clock.now += 120
        self.assertTrue(self.copy.flush())                  # fresh: read again, `at` now
        self.assertEqual(self.on_hub()["at"], int(self.clock.now * 1000))

    def test_no_hub_no_write(self):
        self.copy = calendarcopy.Copy(self.view, self.writer(lambda: None), clock=self.clock, today=lambda: self.day)
        self.assertFalse(self.copy.look())
        self.assertFalse(self.copy.flush())
        self.assertFalse(self.log.exists())                 # the calendar isn't even read
        self.assertIsNone(self.on_hub())

    def test_no_calendar_plugin_no_write(self):
        self.plugins.write_text("deck\n")
        self.assertFalse(self.copy.look())
        self.assertFalse(self.copy.flush())
        self.assertIsNone(self.on_hub())

    def test_calendar_failing_keeps_the_copy(self):
        self.copy.look()
        self.written()
        self.out.write_text("not json")
        self.view.changed()
        with mock.patch("builtins.print"):
            self.assertFalse(self.copy.look())
        self.assertEqual(self.on_hub()["events"][0]["title"], "Stand-up")


if __name__ == "__main__":
    unittest.main()
