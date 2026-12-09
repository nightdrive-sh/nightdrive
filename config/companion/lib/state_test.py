"""The companion's state (state.py), in its demo: build() gathers every part the page reads, a look that fails keeps
the last state (and the next one tries again), and nobody watching means no looks.

    .github/ci/check.py --test config/companion/lib/state_test.py
"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import state  # noqa: E402

PARTS = {"host", "demo", "theme", "usage", "sessions", "active", "presence", "inbox", "plugins", "region", "mic", "ask",
         "cards", "actions", "web"}


class Stop(Exception):
    """Ends loop() after one round: its wait raises it."""


class StateTest(unittest.TestCase):
    def setUp(self):
        self.s = state.State(demo=True)

    def one_round(self):
        with mock.patch.object(self.s.wake, "wait", side_effect=Stop), self.assertRaises(Stop):
            self.s.loop()

    def test_build_has_every_part(self):
        built = self.s.build()
        self.assertLessEqual(PARTS, set(built))
        self.assertIs(built["demo"], True)
        self.assertEqual(built["plugins"], list(state.TILE_PLUGINS))
        self.assertEqual(built["usage"], state.DEMO_USAGE)
        self.assertEqual(built["mic"], {"wanted": False})
        json.dumps(built)                         # what the page gets is JSON

    def test_a_look_that_fails_keeps_the_last(self):
        self.s.watch(1)
        self.one_round()
        self.assertEqual(self.s.version, 1)
        good = self.s.json
        self.assertIn('"demo": true', good)
        with mock.patch.object(self.s.inbox, "state", side_effect=RuntimeError("inbox broke")), \
                mock.patch("builtins.print"):
            self.one_round()
        self.assertEqual((self.s.json, self.s.version), (good, 1))
        self.assertGreater(self.s.built, 0)        # a stream waiting for a fresh look isn't left waiting
        # the next look tries again (the demo's clock moves on, so its state may be a new version)
        with mock.patch.object(self.s, "build", wraps=self.s.build) as build:
            self.one_round()
        build.assert_called_once()
        self.assertIn('"demo": true', self.s.json)

    def test_nobody_watching_no_looks(self):
        with mock.patch.object(self.s, "build", side_effect=AssertionError("looked")):
            self.one_round()
        self.assertEqual((self.s.json, self.s.version), ("{}", 0))
        self.s.watch(1)
        self.s.watch(-1)
        self.assertEqual(self.s.watchers, 0)
        self.assertTrue(self.s.wake.is_set())      # the loop wakes either way


if __name__ == "__main__":
    unittest.main()
