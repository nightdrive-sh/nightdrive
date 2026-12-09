#!/usr/bin/env python3
"""Alarms (alarms.py, Dashboard #3754): raised and acknowledged, one or all, kept over a restart of the bus, a
notification when no card is up, the oldest dropped past MAX_ALARMS; a rule's alarm raised by the broker itself;
nightdrive alarm over a bus of the tests' own."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import alarms  # noqa: E402
from testbus import Bus  # noqa: E402

ALARM = os.path.realpath(os.path.join(HERE, "../hypr/scripts/alarm"))


class AlarmsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.signals, self.notified, self.card = [], [], True
        self.a = self.make()

    def make(self):
        return alarms.Alarms(self.dir, self.signals.append, lambda: self.card,
                             lambda t, x, cause={}: self.notified.append((t, x)), lambda text: None)

    def test_raise_and_ack(self):
        one = self.a.raise_("Matti", "Matti replied", rule="r1", label="Matti's reply")
        two = self.a.raise_(None, "Washer done", label="Washer")
        self.assertEqual((one["title"], two["title"]), ("Matti", "Washer"))
        self.assertEqual([s["t"] for s in self.signals], ["alarm.raised", "alarm.raised"])
        self.assertEqual(self.signals[0]["data"]["rule"], "r1")
        self.assertEqual(self.a.ack(one["id"], "command"), [one])
        self.assertEqual(self.signals[-1]["data"], {"id": one["id"], "by": "command"})
        self.assertEqual(self.a.ack(one["id"]), [])
        self.assertEqual(self.notified, [])

    def test_ack_all(self):
        for i in range(3):
            self.a.raise_("x", str(i))
        self.assertEqual(len(self.a.ack("all")), 3)
        self.assertEqual(self.a.up, [])

    def test_kept_over_a_restart(self):
        one = self.a.raise_("Matti", "Matti replied")
        self.assertEqual(self.make().up, [one])
        self.assertEqual(os.stat(os.path.join(self.dir, "alarms.json")).st_mode & 0o777, 0o600)

    def test_no_card_notifies_too(self):
        self.card = False
        self.a.raise_("Matti", "Matti replied")
        self.assertEqual(self.notified, [("Matti", "Matti replied")])
        self.assertEqual(len(self.a.up), 1)          # still up for the card that comes

    def test_at_most(self):
        for i in range(alarms.MAX_ALARMS + 2):
            self.a.raise_("x", str(i))
        self.assertEqual((len(self.a.up), self.a.up[0]["text"]), (alarms.MAX_ALARMS, "2"))

    def test_nothing_to_say(self):
        self.assertEqual(self.a.raise_("", "")["title"], "Alarm")   # a rule's alarm without a label still shows


class AlarmsOverTheBusTest(unittest.TestCase):
    def setUp(self):
        self.bus = Bus().start()

    def tearDown(self):
        self.bus.stop()

    def alarm(self, *args):
        return subprocess.run([ALARM, *args], env=self.bus.env, capture_output=True, text=True, timeout=10)

    def test_command(self):
        _, w = self.bus.watcher(["alarm.*"])
        r = self.alarm("Matti replied", "--title", "Matti", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        aid = json.loads(r.stdout)["id"]
        self.assertEqual(json.loads(w.readline())["data"]["text"], "Matti replied")
        listed = json.loads(self.alarm("list", "--json").stdout)["alarms"]
        self.assertEqual([x["id"] for x in listed], [aid])
        self.assertEqual(self.alarm("ack", aid).returncode, 0)
        self.assertEqual(json.loads(w.readline())["data"], {"id": aid, "by": "command"})
        r = self.alarm("ack", aid)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no alarm", r.stderr)

    def test_a_rules_alarm_is_raised_by_the_broker(self):
        self.bus.write_rules([{"id": "r1", "on": "user.washer", "label": "Washer",
                               "do": [{"type": "alarm", "text": "Done after {minutes} min"}]}])
        _, w = self.bus.watcher(["alarm.raised"])
        self.bus.datagram({"t": "user.washer", "data": {"minutes": 52}})
        got = json.loads(w.readline())["data"]
        self.assertEqual((got["title"], got["text"], got["rule"]), ("Washer", "Done after 52 min", "r1"))

    def test_no_bus(self):
        self.bus.stop()
        r = self.alarm("Matti replied")
        self.assertEqual(r.returncode, 1)
        self.assertIn("notification instead", r.stderr)


if __name__ == "__main__":
    unittest.main()
