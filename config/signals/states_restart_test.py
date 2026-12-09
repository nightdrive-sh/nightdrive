#!/usr/bin/env python3
"""The bus's states across its own restart (#3801): `check.py --test config/signals/states_restart_test.py`.

A broker of the test's own in a throwaway dir (testbus.py), never the user's bus. `signals state` before a restart
(SIGTERM, as systemctl restart) and a crash (SIGKILL, as Restart=on-failure follows) answers the same after it; the
events are gone, and nothing restored passes to a watcher again. A sensor's state that changed while the bus was
down reaches it once it is back (sensors/sender.py), within seconds; an event sent then is lost, as before."""
import json
import os
import stat
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "sensors"))
sys.dont_write_bytecode = True
import sender  # noqa: E402
import states_file  # noqa: E402
from testbus import Bus  # noqa: E402

BACK_S = 5      # the sensors' states back after a restart: "within seconds", with a loaded machine's slack


def until(check, timeout=BACK_S):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        got = check()
        if got:
            return got
        time.sleep(0.05)
    return check()


class StatesRestartTest(unittest.TestCase):
    def setUp(self):
        self.bus = Bus().start()
        self.file = os.path.join(self.bus.dir, states_file.NAME)

    def tearDown(self):
        self.bus.stop()

    def state(self):
        """`signals state`, the command line's own lines, as the user reads them."""
        out = self.bus.cli("state")
        self.assertEqual(out.returncode, 0, out.stderr)
        return out.stdout

    def topics(self):
        return {(m["t"], m.get("key", "")): m["data"] for m in self.bus.ask({"op": "state"})["signals"]}

    def emit_some(self):
        self.bus.datagram({"t": "presence", "kind": "state", "src": "logind", "data": {"state": "idle", "since": 1}})
        self.bus.datagram({"t": "audio.muted", "kind": "state", "src": "devices", "key": "Speakers",
                           "data": {"sink": "Speakers", "muted": True}})
        self.bus.datagram({"t": "power.ac", "kind": "state", "src": "devices", "data": {"on": False}})
        self.bus.datagram({"t": "user.ping", "data": {}})          # an event: not kept
        self.assertTrue(until(lambda: len(self.topics()) == 3))

    def saved(self):
        try:
            with open(self.file) as f:
                return len(json.load(f)["states"]) == 3
        except (OSError, ValueError, KeyError):
            return False

    def test_states_survive_a_restart(self):
        self.emit_some()
        before = self.state()
        self.bus.down()
        self.bus.start()
        after = self.state()
        print(f"\nsignals state before the restart:\n{before}after it:\n{after}", file=sys.stderr)
        self.assertEqual(after, before)
        self.assertEqual(len(after.splitlines()), 3)
        # The ring doesn't outlive it, and the states came back without being delivered again: no rule fires for them
        self.assertEqual(self.bus.ask({"op": "recent", "n": 50})["signals"], [])
        self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)

    def test_states_survive_a_crash(self):
        self.emit_some()
        before = self.state()
        self.assertTrue(until(self.saved, states_file.SAVE_S + BACK_S))   # saved within SAVE_S of the change
        self.bus.down(kill=True)                                          # SIGKILL: no save on the way out
        self.bus.start()
        self.assertEqual(self.state(), before)

    def test_a_sensor_sends_what_changed_while_the_bus_was_down(self):
        send = sender.Sender(self.bus.dir, "logind", retry_s=0.2)
        self.assertTrue(send("presence", {"state": "active", "since": 1}, "state"))
        self.assertTrue(until(lambda: self.topics().get(("presence", "")) == {"state": "active", "since": 1}))
        self.bus.down()
        self.assertFalse(send("presence", {"state": "idle", "since": 2}, "state"))   # no bus: kept for it
        self.assertFalse(send("lock", {}))                                           # an event: lost
        self.bus.start()
        self.assertTrue(until(lambda: self.topics().get(("presence", "")) == {"state": "idle", "since": 2}),
                        "the state that changed while the bus was down didn't come")
        self.assertNotIn("lock", [m["t"] for m in self.bus.ask({"op": "recent", "n": 50})["signals"]])
        self.assertTrue(until(lambda: not send.retrying))
        self.assertTrue(send("presence", {"state": "active", "since": 3}, "state"))  # and on as before

    def test_a_sensor_keeps_the_order(self):
        """A state sent while older ones wait goes after them: the newest is the one the bus keeps."""
        self.bus.down()
        send = sender.Sender(self.bus.dir, "devices", retry_s=60)       # no retry in time: the next send flushes
        for on in (True, False, True):
            send("power.ac", {"on": on}, "state")
        self.bus.start()
        self.assertTrue(send("power.ac", {"on": False}, "state"))
        self.assertTrue(until(lambda: self.topics().get(("power.ac", "")) == {"on": False}))
        ons = [m["data"]["on"] for m in self.bus.ask({"op": "recent", "n": 50, "patterns": ["power.ac"]})["signals"]]
        self.assertEqual(ons, [True, False, True, False])

    def test_a_held_state_is_kept_as_the_bus_stops(self):
        """#4690: battery.level passes once a minute; the one coalesce still holds is the one saved on the way out."""
        for p in (50, 49):
            self.bus.datagram({"t": "battery.level", "kind": "state", "src": "devices",
                               "data": {"percent": p, "charging": False}})
        self.assertTrue(until(lambda: self.topics().get(("battery.level", ""), {}).get("percent") == 50))
        self.bus.down()
        self.bus.start()
        self.assertEqual(self.topics()[("battery.level", "")]["percent"], 49)

    def test_a_sensor_asks_the_bus_its_states(self):
        """#4690: sender.states() for a sensor that starts again; None with no bus."""
        send = sender.Sender(self.bus.dir, "hyprland")
        self.assertEqual(send.states("game.running"), [])
        send("game.running", {"on": True, "game": "Hades", "id": "steam:1"}, "state")
        self.assertTrue(until(lambda: send.states("game.running")))
        self.assertEqual(send.states("game.running")[0]["data"]["game"], "Hades")
        self.bus.down()
        self.assertIsNone(send.states("game.running"))

    def test_a_stuck_bus_doesnt_hold_a_sensor(self):
        """#4690: a broker that doesn't read fills its queue; a send then fails at once instead of waiting, and a
        state waits for the retry."""
        self.bus.proc.send_signal(19)          # SIGSTOP: up but not reading
        try:
            send = sender.Sender(self.bus.dir, "devices", retry_s=60)
            t = time.monotonic()
            results = [send("user.ping", {"i": i}) for i in range(5000)]
            self.assertLess(time.monotonic() - t, BACK_S)
            self.assertIn(False, results)
            self.assertFalse(send("power.ac", {"on": True}, "state"))
            self.assertEqual(len(send.unsent), 1)
        finally:
            self.bus.proc.send_signal(18)      # SIGCONT

    def test_a_broken_file_starts_empty(self):
        self.bus.down()
        with open(self.file, "w") as f:
            f.write("{not json")
        self.bus.start()
        self.assertEqual(self.topics(), {})
        self.bus.datagram({"t": "power.ac", "kind": "state", "data": {"on": True}})
        self.assertTrue(until(lambda: self.topics().get(("power.ac", "")) == {"on": True}))

    def test_load_keeps_old_times_and_only_states(self):
        path = os.path.join(self.bus.root, "s.json")
        with open(path, "w") as f:
            json.dump({"states": [{"t": "presence", "kind": "state", "ts": 1000.5, "data": {"state": "idle"}},
                                  {"t": "user.ping", "kind": "event", "data": {}}, "junk"]}, f)
        got = states_file.load(path, now=1000.5 + 3 * 86400)
        self.assertEqual([(m["t"], m["ts"]) for m in got], [("presence", 1000.5)])


if __name__ == "__main__":
    unittest.main()
