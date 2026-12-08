"""dev_battery.py: device.battery_low from made-up UPower values, and its notification taken away."""
import json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import dev_battery as b  # noqa: E402

UNKNOWN, CHARGING, DRAINING, FULL = 0, 1, 2, 4
STEP = {"unknown": 0, "low": 3, "critical": 4, "normal": 6, "high": 7, "full": 8}
MAC = "aa:bb:cc:dd:ee:01"


def mouse(step, state=DRAINING, n=3):
    return {"Type": 5, "Model": "MX Vertical", "Serial": MAC, "NativePath": f"hidpp_battery_{n}", "IsPresent": True,
            "PowerSupply": False, "State": state, "BatteryLevel": STEP[step], "Percentage": 10.0}


def bluez(pct, state=UNKNOWN, mac=MAC, kind=5, model="MX Vertical"):
    return {"Type": kind, "Model": model, "Serial": mac.upper(), "IsPresent": True, "PowerSupply": False,
            "NativePath": "/org/bluez/hci0/dev_" + mac.upper().replace(":", "_"), "State": state, "BatteryLevel": 1,
            "Percentage": float(pct)}


def keyboard(pct, state=UNKNOWN):
    return bluez(pct, state, "aa:bb:cc:dd:ee:02", 6, "Keychron K8")


class BatteriesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "state", "device-batteries.json")
        self.sent, self.cleared, self.bus = [], [], True
        self.restart()

    def restart(self):
        self.b = b.Batteries(self.record, self.cleared.append, self.path)

    def record(self, topic, data):
        self.assertEqual(topic, "device.battery_low")
        if self.bus:
            self.sent.append(data)
        return self.bus

    def levels(self, *readings):
        """The levels sent for these readings, each a device or a list of them."""
        del self.sent[:]
        for r in readings:
            self.b.update(r if isinstance(r, list) else [r])
        return [(d["level"], d["percent"]) for d in self.sent]

    def test_percentages_with_an_unknown_state(self):
        self.assertEqual(self.levels(*map(keyboard, (100, 21, 20, 19, 11, 10, 9, 3))), [("low", 20), ("critical", 10)])

    def test_no_flapping(self):
        self.assertEqual(self.levels(*map(keyboard, (20, 21, 25, 20, 10, 11, 15, 10))), [("low", 20), ("critical", 10)])

    def test_charged_warns_again(self):
        self.levels(keyboard(20), keyboard(10))
        self.assertEqual(self.levels(keyboard(18), keyboard(10)), [("critical", 10)])
        self.assertEqual(self.levels(keyboard(80), keyboard(20)), [("low", 20)])

    def test_steps(self):
        self.assertEqual(self.levels(*map(mouse, ("normal", "low", "low", "critical", "critical"))),
                         [("low", None), ("critical", None)])

    def test_words(self):
        self.levels(mouse("low"), mouse("critical"), keyboard(20))
        self.assertEqual([(d["title"], d["text"], d["icon"]) for d in self.sent], [
            ("Mouse battery low", "MX Vertical: battery low", "mouse"),
            ("Mouse battery almost empty", "MX Vertical: battery almost empty", "mouse"),
            ("Keyboard battery low", "Keychron K8: 20 % left", "keyboard")])

    def test_first_seen_critical_warns_once(self):
        self.assertEqual(self.levels(mouse("critical"), mouse("low"), mouse("critical")), [("critical", None)])

    def test_reconnect_and_restart(self):
        self.assertEqual(self.levels(mouse("low")), [("low", None)])
        self.assertEqual(self.levels([], mouse("unknown", UNKNOWN, 4), mouse("low", n=4)), [])
        self.restart()
        self.assertEqual(self.levels(mouse("low", n=5)), [])
        self.assertEqual(self.cleared, [])

    def test_a_step_up_at_rest_is_no_charge(self):
        self.assertEqual(self.levels(*map(mouse, ("low", "normal", "low"))), [("low", None)])
        self.assertEqual(self.levels(*map(mouse, ("full", "normal", "low"))), [("low", None)])     # new batteries

    def test_charging(self):
        self.assertEqual(self.levels(mouse("low", CHARGING), keyboard(5, CHARGING), keyboard(5, FULL)), [])
        self.levels(mouse("low"))
        # It tells no level while it charges, and its card goes once
        self.assertEqual(self.levels(mouse("unknown", CHARGING), mouse("unknown", CHARGING)), [])
        self.assertEqual(self.cleared, ["device-battery-aabbccddee01"])
        self.restart()
        self.assertEqual(self.levels(mouse("normal"), mouse("low")), [("low", None)])

    def test_a_moment_on_the_charger(self):
        self.levels(mouse("low"))
        self.assertEqual(self.levels(mouse("low", CHARGING), mouse("low"), mouse("normal"), mouse("low")), [])

    def test_second_comes_as_new(self):
        self.levels(keyboard(20))
        self.assertEqual(self.cleared, [])
        self.levels(keyboard(10))
        self.assertEqual(self.cleared, ["device-battery-aabbccddee02"])

    def test_seen_twice(self):
        for pair in ([mouse("low"), bluez(100)], [bluez(100), mouse("low")], [bluez(15), mouse("low")]):
            with self.subTest(pair=pair[0]["NativePath"]):
                self.b.given = {}
                self.assertEqual(self.levels(pair, pair), [("low", None)])

    def test_bluez_first_at_a_reconnect(self):
        # BlueZ's 100 % for a mouse whose driver said low: neither charged nor a reason to warn again
        self.levels(mouse("low"))
        self.assertEqual(self.levels(bluez(100), [bluez(100), mouse("low")], bluez(5)), [])
        self.assertEqual(self.cleared, [])

    def test_nothing_to_read(self):
        laptop = {**keyboard(5, DRAINING), "Type": 2, "PowerSupply": True}
        self.assertEqual(self.levels(laptop, keyboard(0), {**keyboard(5), "IsPresent": False}, {"Type": 1}), [])

    def test_the_bus_away(self):
        self.bus = False
        self.assertFalse(self.b.update([mouse("low")]))
        self.bus = True
        self.assertTrue(self.b.update([mouse("low")]))
        self.assertEqual(len(self.sent), 1)

    def test_broken_state_file(self):
        os.makedirs(os.path.dirname(self.path))
        for text in ("", "[]", '{"x": 1}', '{"x": {"level": "?"}}'):
            with open(self.path, "w") as f:
                f.write(text)
            self.restart()
            self.assertEqual(self.b.given, {})

    def test_without_a_serial(self):
        a = {**mouse("low"), "Serial": ""}
        self.assertEqual(b.ident(a), b.ident({**a, "NativePath": "hidpp_battery_9"}))
        self.assertNotEqual(b.ident(a), b.ident({**a, "Model": "Other"}))

    def test_the_notification(self):
        import actions, catalog, rules_defaults
        rule = rules_defaults.rules(catalog.load()[0], set())["device.battery_low"]
        self.levels(mouse("low"))
        argv = actions.notify_of(actions.filled(rule["do"][0], {"t": "device.battery_low", "data": self.sent[0]}))
        self.assertEqual(argv[-2:], ["Mouse battery low", "MX Vertical: battery low"])
        for word in ("lucide:mouse", "normal", b.APP, "string:x-dunst-stack-tag:device-battery-aabbccddee01"):
            self.assertIn(word, argv)
        json.dumps(self.sent[0])


if __name__ == "__main__":
    unittest.main()
