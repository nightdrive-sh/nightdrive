#!/usr/bin/env python3
"""Companion's devices on the signal bus (devices.py, #3815): a device's first stream says connected, a second page or
one back within the grace time says nothing, the last one gone past it says disconnected; a restart isn't a drop; a
device never seen is new, but not the very first. Then on a bus of the tests' own (testbus.py): the catalogue's default
notification shows for a new device only, to a stand-in for notify-send.

    python3 config/companion/lib/devices_test.py
"""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "../../signals"))
sys.dont_write_bytecode = True
import devices  # noqa: E402

GRACE = 0.2
SLOW = 2       # a grace no sleep of the test outlasts on a loaded machine, where a 0.1 s one took longer (#5642)
WAIT = 10      # how long a timer that should fire may take under CI's load
NODES = {"100.0.0.1": {"device": "ipad", "name": "ipad", "kind": "ipad"},
         "100.0.0.2": {"device": "iphone", "name": "iphone", "kind": "iphone"}}


def headers(addr):
    return {"X-Forwarded-For": addr} if addr else {}


class Unit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.sent = []
        self.make()

    def make(self, grace=GRACE):
        self.d = devices.Devices(send=lambda t, k, data, key: self.sent.append((t, key, data)),
                                 whois=NODES.get, active_file=os.path.join(self.dir, "active.json"),
                                 known_file=os.path.join(self.dir, "known.json"), grace=grace)

    def topics(self):
        return [(t, key) for t, key, _ in self.sent]

    def until(self, test):
        """Waits for the grace timer's sends: under load it fires late, and its two sends come one after the other,
        so a fixed sleep saw none of them (#5642)."""
        end = time.monotonic() + WAIT
        while not test() and time.monotonic() < end:
            time.sleep(0.02)

    def test_node_names(self):
        whois = {"Node": {"Name": "ipad.tail.ts.net.", "Hostinfo": {"OS": "iOS", "Hostname": "localhost"}}}
        self.assertEqual(devices.node_of(whois), {"device": "ipad", "name": "ipad", "kind": "ipad"})
        whois = {"Node": {"Name": "macbook.tail.ts.net.", "Hostinfo": {"OS": "macOS", "Hostname": "Jari's MacBook"}}}
        self.assertEqual(devices.node_of(whois)["kind"], "macos")
        self.assertIsNone(devices.node_of({}))
        self.assertEqual(devices.client_addr({"X-Forwarded-For": "10.0.0.9, 100.0.0.1"}), "100.0.0.1")

    def test_unknown_address_says_nothing(self):
        self.assertIsNone(self.d.opened(headers(None)))
        self.assertIsNone(self.d.opened(headers("100.9.9.9")))
        self.d.closed(None)
        self.assertEqual(self.sent, [])

    def test_connect_and_coalesced_drops(self):
        self.make(grace=SLOW)
        a = self.d.opened(headers("100.0.0.1"))
        self.assertEqual(self.topics(), [("companion.connected", "ipad"), ("companion.active", "ipad")])
        self.assertEqual(self.sent[1][2]["on"], True)
        b = self.d.opened(headers("100.0.0.1"))     # a second page on the same device
        self.d.closed(a)
        self.d.closed(b)                           # a drop: back before the grace time is over
        time.sleep(0.05)
        self.d.closed(self.d.opened(headers("100.0.0.1")))
        time.sleep(0.05)
        self.d.opened(headers("100.0.0.1"))
        time.sleep(SLOW * 1.5)
        self.assertEqual(len(self.sent), 2, self.sent)

    def test_gone_after_grace(self):
        self.d.closed(self.d.opened(headers("100.0.0.2")))
        self.until(lambda: len(self.sent) >= 4)
        self.assertEqual(self.topics()[2:], [("companion.disconnected", "iphone"), ("companion.active", "iphone")])
        self.assertEqual(self.sent[3][2]["on"], False)
        self.d.opened(headers("100.0.0.2"))         # and back: a connection again
        self.assertEqual(self.topics()[4], ("companion.connected", "iphone"))

    def test_restart_is_not_a_drop(self):
        self.d.opened(headers("100.0.0.1"))
        self.d.opened(headers("100.0.0.2"))
        del self.sent[:]
        # the server restarted; the iPad comes back, the iPhone doesn't. SLOW: the iPad's timer from the restart mustn't
        # fire before it is back
        self.make(grace=SLOW)
        self.d.opened(headers("100.0.0.1"))
        self.until(lambda: len(self.sent) >= 2)
        self.assertEqual(self.topics(), [("companion.disconnected", "iphone"), ("companion.active", "iphone")])

    def test_new_device_but_not_the_first(self):
        self.d.opened(headers("100.0.0.1"))
        self.d.opened(headers("100.0.0.2"))
        new = {key: data["new"] for t, key, data in self.sent if t == "companion.connected"}
        self.assertEqual(new, {"ipad": False, "iphone": True})
        with open(os.path.join(self.dir, "known.json")) as f:
            self.assertEqual(set(json.load(f)), {"ipad", "iphone"})


    def test_a_device_that_only_posts(self):
        # curl or a script never opens the stream: still seen, new, and gone after the grace time
        self.d.opened(headers("100.0.0.1"))
        self.d.touched(headers("100.0.0.2"))
        self.d.touched(headers("100.0.0.2"))
        new = [(key, data["new"]) for t, key, data in self.sent if t == "companion.connected"]
        self.assertEqual(new, [("ipad", False), ("iphone", True)])
        self.until(lambda: ("companion.disconnected", "iphone") in self.topics())
        self.assertIn(("companion.disconnected", "iphone"), self.topics())
        self.d.touched(headers(None))                # can't be told: nothing

class OnTheBus(unittest.TestCase):
    """The real catalogue's default rule: a notification for a new device only."""

    def setUp(self):
        from testbus import Bus
        self.bus = Bus()
        self.shown = os.path.join(self.bus.root, "shown")
        stand_in = os.path.join(self.bus.root, "notify")
        with open(stand_in, "w") as f:
            f.write('#!/bin/sh\nprintf "%s|" "$@" >> "$(dirname "$0")/shown"\necho >> "$(dirname "$0")/shown"\n')
        os.chmod(stand_in, 0o755)
        self.bus.env["NIGHTDRIVE_RULES_NOTIFY"] = stand_in
        self.bus.start()
        env = mock.patch.dict(os.environ, XDG_RUNTIME_DIR=self.bus.root)
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.bus.stop()

    def test_notification_for_a_new_device(self):
        d = devices.Devices(whois=NODES.get, active_file=os.path.join(self.bus.root, "active.json"),
                            known_file=os.path.join(self.bus.root, "known.json"), grace=GRACE)
        d.opened(headers("100.0.0.1"))   # the first device: no notification
        d.opened(headers("100.0.0.2"))   # a new one
        end = time.monotonic() + 5
        while time.monotonic() < end and not os.path.exists(self.shown):
            time.sleep(0.02)
        time.sleep(0.3)
        with open(self.shown) as f:
            got = f.read().splitlines()
        self.assertEqual(len(got), 1, got)
        self.assertIn("iphone opened Companion", got[0])
        state = self.bus.ask({"op": "state", "patterns": ["companion.active"]})
        self.assertIn("iphone", json.dumps(state))


if __name__ == "__main__":
    unittest.main()
