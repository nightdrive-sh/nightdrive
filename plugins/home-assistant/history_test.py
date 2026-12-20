#!/usr/bin/env python3
"""Claude's home_assistant_history (#5547) as mcp.json has it, each call expanded as Nightdrive's MCP server does and
run against a stand-in Home Assistant (fake_ha.py's REST history, a stand-in WebSocket for the statistics).
- "When was the front door opened yesterday": its changes in words, the state it had at the start, in HA's time zone.
- "How much electricity went yesterday": the day's statistics asked from the day's midnight to the next.
- Without the presence choice no history of a motion sensor, a person or a phone; with it, there is.
- A sensor without statistics, an entity Home Assistant hasn't, and a long history cut to the latest.
`.github/ci/check.py --test plugins/home-assistant/history_test.py`. Nothing is sent anywhere."""
import datetime
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config_tools_test import Refused, Tools, ha  # noqa: E402

recorded = ha.recorded
NOW = datetime.datetime(2026, 12, 20, 12, 0, tzinfo=datetime.timezone.utc)      # 14:00 in Helsinki
DOOR = {"state": "off", "attributes": {"friendly_name": "Etuovi", "device_class": "door"}}
ENERGY = {"state": "5120.4", "attributes": {"friendly_name": "Sähkö", "unit_of_measurement": "kWh",
                                            "state_class": "total_increasing"}}
MOTION = {"state": "off", "attributes": {"friendly_name": "Eteinen", "device_class": "motion"}}
ALARM = {"state": "disarmed", "attributes": {"friendly_name": "Hälytin"}}
JARI = {"state": "home", "attributes": {"friendly_name": "Jari"}}
# Yesterday in Helsinki (UTC+2): closed all night, opened at 07:42 and 17:05
DOOR_PAST = [("2026-12-18T20:00:00+00:00", "off"), ("2026-12-19T05:42:10+00:00", "on"),
             ("2026-12-19T05:43:00+00:00", "off"), ("2026-12-19T15:05:00+00:00", "on"),
             ("2026-12-19T15:06:30+00:00", "off"), ("2026-12-20T06:00:00+00:00", "on")]


def ms(*utc):
    return int(datetime.datetime(*utc, tzinfo=datetime.timezone.utc).timestamp() * 1000)


class FakeSocket:
    """The WebSocket after its auth: answers recorder/statistics_during_period from stats {id: [rows]}"""
    def __init__(self, stats):
        self.stats, self.sent, self.answers = stats, [], []

    def send(self, msg):
        self.sent.append(msg)
        self.answers.append({"id": msg["id"], "type": "result", "success": True,
                             "result": {i: self.stats[i] for i in msg["statistic_ids"] if i in self.stats}})

    def recv(self):
        return self.answers.pop(0)

    def close(self):
        pass


class History(Tools):
    def setUp(self):
        super().setUp()
        self.ha.devices.update({"binary_sensor.front_door": DOOR, "sensor.energy": ENERGY,
                                "binary_sensor.hall_motion": MOTION, "person.jari": JARI,
                                "alarm_control_panel.home": ALARM})
        self.ha.reload()
        self.ha.history.update({"binary_sensor.front_door": DOOR_PAST, "binary_sensor.hall_motion": DOOR_PAST,
                                "person.jari": [("2026-12-19T08:00:00+00:00", "not_home")]})
        # Yesterday's day starts at 22:00 UTC the day before
        self.socket = FakeSocket({"sensor.energy": [
            {"start": ms(2026, 12, 18, 22), "end": ms(2026, 12, 19, 22), "change": 23.4567}]})
        for p in (mock.patch.object(recorded, "now", return_value=NOW),
                  mock.patch.object(recorded, "connect", side_effect=lambda c: self.socket)):
            p.start()
            self.addCleanup(p.stop)

    def history(self, args, options=None):
        return self.call("home_assistant_history", args, options)[0]

    def test_door_opened_yesterday(self):
        out = self.history({"entity": "binary_sensor.front_door", "from": "yesterday", "to": "yesterday"})
        self.assertEqual((out["from"], out["to"], out["time_zone"]),
                         ("2026-12-19 00:00", "2026-12-20 00:00", "Europe/Helsinki"))
        self.assertEqual(out["was"], "closed")
        self.assertEqual(out["changes"], [{"at": "2026-12-19 07:42:10", "state": "open"},
                                          {"at": "2026-12-19 07:43", "state": "closed"},
                                          {"at": "2026-12-19 17:05", "state": "open"},
                                          {"at": "2026-12-19 17:06:30", "state": "closed"}])
        self.assertNotIn("left_out", out)

    def test_last_day_by_default(self):
        out = self.history({"entity": "binary_sensor.front_door"})
        self.assertEqual(out["from"], "2026-12-19 14:00")
        self.assertEqual(out["was"], "closed")
        self.assertEqual([c["state"] for c in out["changes"]], ["open", "closed", "open"])

    def test_electricity_yesterday(self):
        out = self.history({"entity": "sensor.energy", "from": "yesterday", "to": "yesterday", "period": "day"})
        self.assertEqual(out["rows"], [{"start": "2026-12-19", "change": 23.457}])
        self.assertEqual((out["total"], out["unit"], out["period"]), (23.457, "kWh", "day"))
        asked = self.socket.sent[0]
        self.assertEqual(asked["type"], "recorder/statistics_during_period")
        self.assertEqual((asked["start_time"], asked["end_time"]),
                         ("2026-12-19T00:00:00+02:00", "2026-12-20T00:00:00+02:00"))
        self.assertEqual((asked["statistic_ids"], asked["period"]), (["sensor.energy"], "day"))

    def test_period_starts_whole(self):
        """A week's statistics from a Wednesday's noon start at that week's Monday"""
        self.history({"entity": "sensor.energy", "from": "2026-12-16 12:00", "period": "week"})
        self.assertEqual(self.socket.sent[0]["start_time"], "2026-12-14T00:00:00+02:00")

    def test_presence_needs_its_choice(self):
        for eid in ("binary_sensor.hall_motion", "person.jari", "alarm_control_panel.home"):
            with self.assertRaises(Refused) as no:
                self.history({"entity": eid, "from": "yesterday"})
            self.assertIn("whether anyone is home", str(no.exception))
            self.assertIn("don't try it another way", str(no.exception))
        out = self.history({"entity": "person.jari", "from": "yesterday"}, {"presence": True})
        self.assertEqual(out["changes"], [{"at": "2026-12-19 10:00", "state": "not_home"}])
        out = self.history({"entity": "binary_sensor.hall_motion", "from": "yesterday"}, {"presence": True})
        self.assertEqual(out["changes"][0]["state"], "detected")

    def test_no_statistics(self):
        with self.assertRaises(Refused) as no:
            self.history({"entity": "binary_sensor.front_door", "period": "day"})
        self.assertIn("no statistics", str(no.exception))

    def test_unknown_entity(self):
        with self.assertRaises(Refused) as no:
            self.history({"entity": "sensor.nothing"})
        self.assertIn("has no sensor.nothing", str(no.exception))

    def test_long_history_keeps_the_latest(self):
        start = datetime.datetime(2026, 12, 19, 12, 30, tzinfo=datetime.timezone.utc)
        self.ha.history["binary_sensor.front_door"] = [
            ((start + datetime.timedelta(minutes=n)).isoformat(), "on" if n % 2 else "off") for n in range(250)]
        out = self.history({"entity": "binary_sensor.front_door"})
        self.assertEqual(len(out["changes"]), recorded.MAX)
        self.assertEqual(out["left_out"], 250 - recorded.MAX)
        self.assertEqual(out["changes"][-1]["at"], "2026-12-19 18:39")

    def test_total_of_rows_left_out_too(self):
        """An hour at a time since the 1st is past MAX_ROWS: the rows are the latest, the total the whole span's"""
        hours = [{"start": ms(2026, 11, 30, 22) + n * 3600000, "change": 0.5} for n in range(470)]
        self.socket.stats["sensor.energy"] = hours
        out = self.history({"entity": "sensor.energy", "from": "2026-12-01", "period": "hour"})
        self.assertEqual((len(out["rows"]), out["left_out"]), (recorded.MAX_ROWS, 470 - recorded.MAX_ROWS))
        self.assertEqual(out["total"], 235)

    def test_from_after_to(self):
        with self.assertRaises(Refused) as no:
            self.history({"entity": "sensor.energy", "from": "today", "to": "yesterday"})
        self.assertIn("isn't before", str(no.exception))


if __name__ == "__main__":
    unittest.main()
