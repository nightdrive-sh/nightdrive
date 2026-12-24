"""dev_charger.py: battery.charger_weak once per plugging in, and when the charger is read again."""
import os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dev_charger as d  # noqa: E402

OFF = {"online": False, "draining": False, "weak": False, "offered_w": None, "drain_w": None, "text": ""}
FINE = dict(OFF, online=True, offered_w=30.0)
DRAINS = dict(FINE, draining=True, drain_w=16.6)
WEAK = dict(DRAINS, weak=True, text="Charger too weak: 28 W in, 45 W used")


class ChargerTest(unittest.TestCase):
    def setUp(self):
        self.sent, self.timers, self.now = [], [], FINE
        self.c = d.Charger(lambda t, data: self.sent.append((t, data)), lambda s, fn: self.timers.append(fn), lambda: self.now)
        p = mock.patch.object(d.charger, "percent", lambda: 60)
        p.start()
        self.addCleanup(p.stop)

    def see(self, *readings):
        for self.now in readings:
            self.c.changed()
        return len(self.sent)

    def test_once_until_unplugged(self):
        self.assertEqual(self.see(FINE, DRAINS), 0)
        self.assertEqual(self.see(WEAK, WEAK, FINE, WEAK), 1)
        self.assertEqual(self.sent[0], ("battery.charger_weak",
                                        {"percent": 60, "offered_w": 30, "drain_w": 17, "text": WEAK["text"]}))
        self.assertEqual(self.see(OFF, DRAINS, WEAK), 2)

    def test_already_on_at_the_start(self):
        self.now = WEAK
        self.c.turned = self.fail
        self.c.changed(first=True)
        self.assertTrue(self.c.weak)
        self.assertEqual(self.see(WEAK), 0)

    def test_tells_when_it_turns(self):
        seen = []
        self.c.turned = lambda: seen.append(self.c.weak)
        self.see(FINE, DRAINS, WEAK, WEAK, FINE, WEAK, OFF)
        self.assertEqual(seen, [True, False, True, False])

    def test_read_again_only_while_in_doubt(self):
        self.see(FINE, OFF)
        self.assertEqual(self.timers, [])
        self.see(DRAINS, DRAINS)
        self.assertEqual(len(self.timers), 1)
        self.now = WEAK
        self.assertFalse(self.timers.pop()())
        self.assertEqual((len(self.sent), len(self.timers)), (1, 1))
        self.now = FINE
        self.timers.pop()()
        self.assertEqual(self.timers, [])


if __name__ == "__main__":
    unittest.main()
