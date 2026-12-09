#!/usr/bin/env python3
"""CUPS's subscription in events.py (#4812): its lease kept by the wall clock, which goes on in suspend while GLib's
timers don't, renewed in ensure() once less than half is left, and its id kept across reboots. CUPS, the bus and GLib
are stand-ins: `.github/ci/check.py --test config/printers/events_test.py`."""
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import events  # noqa: E402

HOUR = 3600


class Bus:
    def signal_subscribe(self, *args):
        self.callback = args[-1]


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


class Cups:
    """ipptool's answers: subscribe gives the next id unless CUPS is down; every call is logged."""

    def __init__(self):
        self.calls, self.next, self.down = [], 7, False

    def ipp(self, _uri, test, **variables):
        self.calls.append((test, variables.get("id")))
        if test == "subscribe.test":
            if self.down:
                return None
            self.next += 1
            return [{"group-tag": "subscription-attributes-tag", "notify-subscription-id": self.next - 1}]
        return []

    def run(self, *_args, **_kwargs):
        return "scheduler is not running\n"

    def ended(self):
        return [sid for test, sid in self.calls if test == "unsubscribe.test"]

    def subscribed(self):
        return sum(test == "subscribe.test" for test, _ in self.calls)


class Subscription(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = tmp.name
        self.clock, self.cups, self.timers = Clock(), Cups(), []
        glib = types.SimpleNamespace(timeout_add_seconds=lambda s, f: self.timers.append((s, f)))
        gio = types.SimpleNamespace(DBusSignalFlags=types.SimpleNamespace(NONE=0))
        self.patch(events, "_gio", lambda: (gio, glib))
        self.patch(events.time, "time", self.clock)
        self.patch(events.cups, "ipp", self.cups.ipp)
        self.patch(events.cups, "run", self.cups.run)
        self.run_dir = os.path.join(self.state, "run")
        self.patch(events.os, "environ", dict(os.environ, XDG_STATE_HOME=self.state, XDG_RUNTIME_DIR=self.run_dir))
        self.patch(events, "print", lambda *a, **k: None, create=True)

    def patch(self, target, name, value, **kwargs):
        p = mock.patch.object(target, name, value, **kwargs)
        p.start()
        self.addCleanup(p.stop)

    def start(self):
        return events.CupsEvents(Bus(), lambda *_: None)

    def saved(self):
        with open(os.path.join(self.state, "nightdrive", "printers-subscription")) as f:
            return json.load(f)

    def tick(self):
        """GLib's timer firing once (it stands still while the computer sleeps)."""
        for _seconds, f in self.timers:
            f()

    def test_subscribes_once_and_keeps_its_end(self):
        ev = self.start()
        self.assertTrue(ev.ensure())
        self.assertTrue(ev.ensure())
        self.assertEqual(self.cups.subscribed(), 1)
        self.assertEqual(self.saved(), {"id": 7, "expires": self.clock.now + events.LEASE})

    def test_renews_once_half_the_lease_has_passed(self):
        ev = self.start()
        ev.ensure()
        self.clock.now += 11 * HOUR
        self.tick()
        self.assertEqual(self.cups.subscribed(), 1)  # more than half left: CUPS isn't asked
        self.clock.now += 2 * HOUR
        self.tick()
        self.assertEqual(self.cups.subscribed(), 2)
        self.assertEqual(ev.id, 8)
        self.assertEqual(self.cups.ended(), [7])  # the old one ended once the new one is there

    def test_after_a_long_sleep_the_next_round_subscribes_again(self):
        # The review's case: 8 h awake, 16 h asleep. GLib's timer hasn't fired; the lease has ended in CUPS.
        ev = self.start()
        ev.ensure()
        self.clock.now += 24 * HOUR + 60
        self.assertTrue(ev.ensure())  # the round after waking (the network comes back)
        self.assertEqual(ev.id, 8)
        self.assertEqual(self.cups.ended(), [])  # CUPS forgot 7: its id isn't sent
        self.assertEqual(self.saved()["expires"], self.clock.now + events.LEASE)

    def test_a_failed_renewal_keeps_the_one_still_running(self):
        ev = self.start()
        ev.ensure()
        self.clock.now += 20 * HOUR
        self.cups.down = True
        self.assertTrue(ev.ensure())
        self.assertEqual(ev.id, 7)
        self.clock.now += 5 * HOUR  # ended meanwhile
        self.assertFalse(ev.ensure())
        self.assertIsNone(ev.id)
        self.assertFalse(os.path.exists(os.path.join(self.state, "nightdrive", "printers-subscription")))
        self.cups.down = False
        self.assertTrue(ev.ensure())

    def test_the_next_start_ends_one_left_behind(self):
        # A reboot: the state folder keeps the id, where the runtime folder lost it
        self.start().ensure()
        self.clock.now += HOUR
        self.start()
        self.assertEqual(self.cups.ended(), [7])

    def test_one_left_behind_that_has_ended_is_left_alone(self):
        self.start().ensure()
        self.clock.now += 25 * HOUR
        self.start()
        self.assertEqual(self.cups.ended(), [])

    def test_an_older_services_id_in_the_runtime_folder_is_ended_once(self):
        os.makedirs(os.path.join(self.run_dir, "nightdrive"))
        legacy = os.path.join(self.run_dir, "nightdrive", "printers-subscription")
        with open(legacy, "w") as f:
            f.write("3")
        self.start()
        self.assertEqual(self.cups.ended(), [3])
        self.assertFalse(os.path.exists(legacy))
        self.start()
        self.assertEqual(self.cups.ended(), [3])

    def test_close_ends_it(self):
        ev = self.start()
        ev.ensure()
        ev.close()
        self.assertEqual(self.cups.ended(), [7])
        self.assertIsNone(ev.id)


if __name__ == "__main__":
    unittest.main()
