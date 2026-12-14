#!/usr/bin/env python3
"""A counting sensor's last days as bars (#5130), against a made-up Home Assistant (fakehouse.py):
`.github/ci/check.py --test plugins/home/days_test.py`.
- `nighthome days`: seven days as Home Assistant has them, beginning where it is, a day without data null and not 0.
- The watch says which sensors have such days: not a temperature, nor one left out of Home Assistant's recorder.
- days and graph aren't both on a block, and Claude can't give days to what doesn't count.
- What the window works out (app/Blocks.js): today's grows with the sensor, over a meter's new start too."""

import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "lib"))
import fakehouse  # noqa: E402
import ha  # noqa: E402
import blocks  # noqa: E402
import claude  # noqa: E402
import days  # noqa: E402
import edits  # noqa: E402
import layout  # noqa: E402
import layout_change  # noqa: E402
import history  # noqa: E402
import watch  # noqa: E402

POWER, WATER, WARM = "sensor.electricity", "sensor.water", "sensor.outdoor"


class House(unittest.TestCase):
    def setUp(self):
        self.house = fakehouse.House()
        self.house.__enter__()
        self.addCleanup(self.house.__exit__)
        # The connection itself, past the choice of an address (client_test.py has that)
        self.c = ha.client.Client.__new__(ha.client.Client)
        self.c.cfg, self.c.tok, self.c.host = {}, fakehouse.TOKEN, None
        self.c.base = f"http://127.0.0.1:{self.house.port}"
        self.c.pick = lambda: (self.c.base, None)
        there = mock.patch.object(ha, "connect", lambda: self.c)
        there.start()
        self.addCleanup(there.stop)


class Days(House):
    def test_seven_days(self):
        got = days.last_days([POWER, WATER, WARM])
        self.assertEqual(sorted(got["sensors"]), [POWER, WATER])                  # a temperature has none
        self.assertEqual(got["sensors"][POWER], {"days": [14.2, 11.8, None, 22.5, 9.1, 0, 6.3], "last": 48209.0, "reset": None})
        self.assertEqual(len(got["dates"]), days.DAYS)

    def test_begin_where_home_assistant_is(self):
        for zone in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):                  # never the same date
            self.house.zone = zone
            tz = fakehouse.zoneinfo.ZoneInfo(zone)
            got, today = days.last_days([POWER]), datetime.datetime.now(tz).date()
            self.assertEqual(got["dates"][-1], today.isoformat())
            self.assertEqual(got["sensors"][POWER]["days"][-1], 6.3)
            self.assertEqual(datetime.datetime.fromtimestamp(got["until"] / 1000, tz).isoformat()[:19], f"{today + datetime.timedelta(days=1)}T00:00:00")

    def test_a_day_of_another_length(self):
        # The clocks went back on 25.10.2026: that day has 25 hours, and each change still lands on its own day
        tz = days.zone("Europe/Helsinki")
        dates = [datetime.date(2026, 10, 24) + datetime.timedelta(days=n) for n in range(3)]
        rows = [{"start": days.midnight(d, tz).timestamp() * 1000, "change": n, "state": n} for n, d in enumerate(dates)]
        self.assertEqual(rows[2]["start"] - rows[1]["start"], 25 * 3600 * 1000)
        self.assertEqual(days.sensor(rows, dates, tz)["days"], [0, 1, 2])

    def test_refused_or_away(self):
        self.house.refuses.add("recorder/statistics_during_period")
        with self.assertRaises(ha.Unreachable):
            days.last_days([POWER])
        with self.assertRaises(ha.Unreachable):
            days.last_days([POWER], connect=mock.Mock(side_effect=ConnectionRefusedError("no")))
        self.assertEqual(days.last_days([])["sensors"], {})


class Watched(House):
    def told(self, *ids):
        """What the watch prints until it has asked which have sums and pinged after it"""
        out = []

        def say(m):
            out.append(m)
        with mock.patch.object(watch, "out", say), mock.patch.object(watch, "PING", 0.2), mock.patch.object(watch, "WAIT", 0.3):
            done = mock.Mock(side_effect=[False] * 3 + [True])
            real = watch.ws.Conn.send

            def send(conn, m):
                if m["type"] == "ping" and done():
                    raise watch.ws.Closed("enough")
                real(conn, m)
            with mock.patch.object(watch.ws.Conn, "send", send), self.assertRaises(watch.ws.Closed):
                watch.session(list(ids))
        return {m["id"]: m for m in out if m["type"] == "thing"}

    def test_which_have_days(self):
        got = self.told(POWER, WARM, "sensor.unkept")
        self.assertEqual({e: t.get("daily", False) for e, t in got.items()}, {POWER: True, WARM: False, "sensor.unkept": False})
        self.assertEqual((got[POWER]["counts"], "counts" in got[WARM]), ("total_increasing", False))

    def test_refused(self):
        self.house.refuses.add("recorder/list_statistic_ids")
        self.assertNotIn("daily", self.told(POWER)[POWER])


class Blocks(unittest.TestCase):
    def test_one_of_the_two(self):
        day = {"type": "sensor", "entity": POWER, "days": True}
        self.assertIsNone(blocks.problem(day))
        for more in ({"graph": True}, {"entity": "binary_sensor.door"}, {"days": "yes"}):
            self.assertIsInstance(blocks.problem({**day, **more}), str, more)
        for other in ({"type": "lights"}, {"type": "lock", "entity": "lock.a"}):     # a newer Home's, perhaps: no crash
            self.assertIsNone(blocks.problem({**other, "days": True}))
        # An older Home turned the curve on beside it: still a block, not "Needs a newer Home"
        self.assertEqual(blocks.clean({**day, "graph": True}), day)
        self.assertEqual(blocks.clean({**day, "entity": "binary_sensor.x"}), {"type": "sensor", "entity": "binary_sensor.x"})

    def test_by_hand(self):
        layout.save([{"id": "r", "name": "R", "lights": [], "sections": [{"id": "s", "blocks": [{"id": "b", "type": "sensor", "entity": POWER}]}]}])

        def after(*args):
            edits.block(list(args))
            b = layout.stored()[0]["sections"][0]["blocks"][0]
            return [k for k in ("graph", "days") if b.get(k)]
        self.assertEqual([after("graph", "r", "b", "on"), after("days", "r", "b", "on"), after("graph", "r", "b", "on"), after("graph", "r", "b", "off")],
                         [["graph"], ["days"], ["graph"], []])


class Claude(House):
    def change(self, rooms, **block):
        page = {"id": "r", "sections": [{"blocks": [{"type": "sensor", **block}]}]}
        return layout_change.changed(rooms, {"rev": history.rev(rooms), "pages": [page]}, claude.Things(lambda: self.c))[0][0]["sections"][0]["blocks"][0]

    def test_only_what_counts(self):
        rooms = layout.clean([{"id": "r", "name": "R", "lights": []}])
        self.assertTrue(self.change(rooms, entity=POWER, days=True)["days"])
        with self.assertRaisesRegex(layout.Refused, "no days"):
            self.change(rooms, entity=WARM, days=True)
        with self.assertRaisesRegex(layout.Refused, "no days"):
            self.change(rooms, entity="sensor.unkept", days=True)
        found = [d for a in claude.devices(claude.Things(lambda: self.c), "e")["areas"] for d in a["devices"]]
        self.assertEqual({d["id"] for d in found if d.get("days")}, {POWER, WATER})
        self.house.refuses.add("recorder/list_statistic_ids")          # can't be asked: the state_class alone
        self.assertTrue(self.change(rooms, entity="sensor.unkept", days=True)["days"])


STATS_QML = """
import QtQuick
import Quickshell
import "%(app)s"
ShellRoot {
    DayStats { id: s; cmd: "%(cmd)s" }
    property int step: 0
    property var out: ({})
    Timer {
        running: true; repeat: true; interval: 30
        onTriggered: {
            if (s.reader.running) return
            if (step === 0) s.ids = ["sensor.a"]
            else if (step === 1) { out.read = Object.keys(s.sensors); s.ids = ["sensor.b"] }
            else if (step === 2) { out.both = Object.keys(s.sensors); s.ids = ["sensor.away"] }
            else if (step === 3) { out.away = [s.sensors["sensor.away"], s.failed]; s.back(); out.again = s.reader.running }
            else if (step === 4) { s.ids = ["sensor.b"] }
            else if (step === 5) { s.back(); out.calm = !s.reader.running; s.until = 1000; s.ids = ["sensor.a"]; out.old = Object.keys(s.sensors) }
            else { out.next = Object.keys(s.sensors); console.warn("RESULT " + JSON.stringify(out)); Qt.quit() }
            step++
        }
    }
}
"""
# nighthome's place: an answer for what it is asked, none for sensor.away
STATS_CMD = """#!/bin/sh
[ "$2" = sensor.away ] && exit 4
echo '{"until": 99999999999999, "dates": [], "sensors": {"'$2'": {"days": [1], "last": 1, "reset": null}}}'
"""


QML = """
import QtQuick
import Quickshell
import "%s" as Blocks
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const s = (last, reset, days) => ({ days: days || [1, null, 2], last: last, reset: reset || null })
            const t = (value, counts, reset) => ({ value: value, counts: counts || "total_increasing", reset: reset || null })
            const today = (a, b) => { const d = Blocks.days(a, b); return d[2] === null ? null : Math.round(d[2] * 100) / 100 }
            const same = s(10)
            Blocks.days(t(15), same)
            console.warn("RESULT " + JSON.stringify({
                all: Blocks.days(t(10.5), s(10)), kept: same.days,
                began: today(t(0.4), s(10)), dip: today(t(9.9), s(10)),
                back: today(t(8, "total"), s(10)), reset: today(t(0.5, "total", 9000000), s(10, 5000000)), sameReset: today(t(11, "total", 5000000), s(10, 5000000)),
                first: today(t(12), s(10, 0, [1, 2, null])), unknown: today(t(null), s(10, 0, [1, 2, null])), noBase: today(t(12), s(null)),
                day: Blocks.weekday("2026-12-14"), noDay: Blocks.weekday(undefined) }))
            Qt.quit()
        }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Window(unittest.TestCase):
    def test_read_again_and_never_yesterdays(self):
        with tempfile.TemporaryDirectory() as tmp:
            cmd, shell = Path(tmp) / "nighthome", Path(tmp) / "shell.qml"
            cmd.write_text(STATS_CMD)
            cmd.chmod(0o755)
            shell.write_text(STATS_QML % {"app": (HERE / "app").as_uri(), "cmd": cmd})
            run = subprocess.run(["qs", "-p", str(shell)], env=dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1"),
                                 capture_output=True, text=True, timeout=30)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        self.assertEqual(json.loads(found.group(1)), {
            "read": ["sensor.a"], "both": ["sensor.a", "sensor.b"], "away": [None, True], "again": True, "calm": True,
            "old": [], "next": ["sensor.a"]})

    def test_today_grows(self):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(QML % (HERE / "app/Blocks.js").as_uri())
            run = subprocess.run(["qs", "-p", str(shell)], env=dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1"),
                                 capture_output=True, text=True, timeout=30)
        found = re.search(r"RESULT (\{.*\})", run.stdout + run.stderr)
        self.assertTrue(found, run.stdout + run.stderr)
        self.assertEqual(json.loads(found.group(1)), {
            "all": [1, None, 2.5], "kept": [1, None, 2], "began": 2.4, "dip": 1.9, "back": 0, "reset": 2.5, "sameReset": 3,
            "first": 2, "unknown": None, "noBase": 2, "day": "Mon", "noDay": ""})


if __name__ == "__main__":
    unittest.main()
