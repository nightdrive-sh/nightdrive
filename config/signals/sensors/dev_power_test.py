"""dev_power.py: battery.low, battery.full and power.ac from UPower's values."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dev_power as p  # noqa: E402


class PowerTest(unittest.TestCase):
    def setUp(self):
        self.t = 0.0
        self.sent, self.levels = [], []
        self.p = p.Power(self.record, now=lambda: self.t)

    def record(self, topic, data, kind="event"):
        # battery.level comes with every move of the charge: kept apart, so the other tests see only theirs
        (self.levels if topic == "battery.level" else self.sent).append((topic, data, kind))

    def test_ac_first_at_once_then_settled(self):
        self.p.on_battery(True, first=True)
        self.assertEqual(self.sent, [("power.ac", {"on": False}, "state")])
        self.p.on_battery(False)
        self.p.tick()
        self.assertEqual(len(self.sent), 1)
        self.t += p.SETTLE_S
        self.p.tick()
        self.assertEqual(self.sent[-1], ("power.ac", {"on": True}, "state"))
        self.assertIsNone(self.p.due())

    def test_ac_flap_sends_nothing(self):
        self.p.on_battery(True, first=True)
        self.p.on_battery(False)
        self.t += 0.3
        self.p.on_battery(True)
        self.t += 5
        self.p.tick()
        self.assertEqual(len(self.sent), 1)

    def test_low_once_per_level_and_rearm(self):
        self.p.battery(50, p.DISCHARGING, first=True)
        for pct in (11, 10, 9, 8):
            self.p.battery(pct, p.DISCHARGING)
        self.p.battery(5, p.DISCHARGING)
        self.p.battery(4, p.DISCHARGING)
        self.assertEqual([d for _, d, _ in self.sent], [{"percent": 10, "level": "low"},
                                                         {"percent": 5, "level": "critical"}])
        self.p.battery(6, p.CHARGING)
        self.p.battery(6, p.DISCHARGING)            # the plug going in flaps
        self.assertEqual(len(self.sent), 2)
        self.p.battery(6, p.CHARGING)
        self.t += p.REARM_S
        self.p.battery(9, p.DISCHARGING)
        self.assertEqual(self.sent[-1][1], {"percent": 9, "level": "low"})

    def test_start_low_is_not_news(self):
        self.p.battery(8, p.DISCHARGING, first=True)
        self.p.battery(7, p.DISCHARGING)
        self.assertEqual(self.sent, [])
        self.p.battery(5, p.DISCHARGING)
        self.assertEqual(self.sent[-1][1]["level"], "critical")

    def test_weak_charger_drains_whatever_the_state(self):
        self.p.battery(12, p.CHARGING, first=True)
        self.p.battery(10, p.CHARGING)
        self.assertEqual(self.sent, [])
        self.p.battery(10, p.CHARGING, weak=True)
        self.p.battery(9, p.CHARGING, weak=True)
        self.p.battery(5, p.PENDING_CHARGE, weak=True)
        self.assertEqual([d for _, d, _ in self.sent], [{"percent": 10, "level": "low"},
                                                         {"percent": 5, "level": "critical"}])

    def test_weak_charger_put_in_after_the_warning(self):
        self.p.battery(11, p.DISCHARGING, first=True)
        self.p.battery(10, p.DISCHARGING)
        self.p.battery(9, p.CHARGING)
        self.t += 30
        self.p.battery(9, p.CHARGING, weak=True)
        self.assertEqual(len(self.sent), 1)

    def test_start_low_with_a_weak_charger_is_not_news(self):
        self.p.battery(8, p.CHARGING, first=True)
        self.t += 30
        self.p.battery(8, p.CHARGING, weak=True)
        self.assertEqual(self.sent, [])

    def test_draining_is_not_full(self):
        self.p.battery(99, p.CHARGING, first=True)
        self.p.battery(100, p.FULL, weak=True)
        self.assertEqual(self.sent, [])

    def test_full_and_charge_limit(self):
        self.p.battery(70, p.CHARGING, 80, first=True)
        self.p.battery(79, p.CHARGING, 80)
        self.p.battery(80, p.PENDING_CHARGE, 80)
        self.p.battery(80, p.PENDING_CHARGE, 80)
        self.assertEqual(self.sent, [("battery.full", {"percent": 80}, "event")])
        self.p.battery(79, p.DISCHARGING, 80)
        self.p.battery(100, p.FULL)
        self.assertEqual(len(self.sent), 2)

    def test_pending_below_the_limit_is_not_full(self):
        self.p.battery(60, p.CHARGING, 80, first=True)
        self.p.battery(60, p.PENDING_CHARGE, 80)
        self.p.battery(60, p.PENDING_CHARGE, 0)
        self.assertEqual(self.sent, [])

    def test_level_each_percent_and_charging(self):
        self.p.battery(50.2, p.DISCHARGING, first=True)
        self.p.battery(50.4, p.DISCHARGING)
        self.p.battery(49.6, p.DISCHARGING)
        self.p.battery(50.0, p.CHARGING)
        self.assertEqual([d for _, d, _ in self.levels], [{"percent": 50, "charging": False},
                                                          {"percent": 50, "charging": True}])
        self.assertTrue(all(k == "state" for _, _, k in self.levels))


if __name__ == "__main__":
    unittest.main()
