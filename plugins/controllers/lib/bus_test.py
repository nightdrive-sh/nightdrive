"""The bus as the service uses it (bus.py), against a broker of the test's own, and the lights' watcher (lights.py) with a
stand-in for `nighthome watch`."""
import json
import os
import select
import socket
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../../../config/signals")]
import bus  # noqa: E402
import lights  # noqa: E402
import testbus  # noqa: E402


class BusTest(unittest.TestCase):
    def test_a_signal_out_and_the_sessions_in(self):
        b = testbus.Bus().start()
        self.addCleanup(b.stop)
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": b.root}):
            state = {"t": bus.STATUS, "kind": "state", "key": "a", "data": {"id": "a", "status": "working"}}
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
                s.sendto(json.dumps(state).encode(), bus.path("emit.sock"))
            time.sleep(0.2)
            s = bus.Sessions()
            self.assertTrue(s.open(10))
            self.addCleanup(s.close)
            self.assertEqual([m["key"] for m in self.come(s)], ["a"], "a state from before it asked")
            self.assertTrue(bus.send("launchkey.pad.1", {"value": 3}))
            b.down()
            self.assertIsNone(self.come(s), "the bus went")
            self.assertFalse(s.open(time.monotonic()), "not asked again at once")
            b.start()
            self.assertTrue(s.open(time.monotonic() + bus.RETRY))

    def come(self, s):
        self.assertTrue(select.select([s.sock], [], [], 10)[0])
        return s.read()

    def test_no_bus(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("XDG_RUNTIME_DIR", None)
            self.assertFalse(bus.send("launchkey.pad.1", {}))
            self.assertFalse(bus.Sessions().open(10))

    def test_a_turn_is_one_signal_at_rest(self):
        sent = []
        t = bus.Turns(lambda *a: sent.append(a))
        for i in range(5):
            t.turned("k", i, i * 0.1)
            t.flush(i * 0.1)
        self.assertEqual(sent, [])
        self.assertAlmostEqual(t.wait(0.4), bus.REST)
        t.flush(0.4 + bus.REST)
        self.assertEqual((sent, t.wait(1)), ([("k", 4)], None))


class LightsTest(unittest.TestCase):
    def test_a_lights_colour_and_level(self):
        with tempfile.TemporaryDirectory() as d:
            cmd = os.path.join(d, "watch")
            with open(cmd, "w") as f:
                f.write("#!/bin/bash\necho '{\"type\": \"light\", \"id\": \"light.a\", \"on\": true, \"bright\": 0.4, \"rgb\": [1, 2, 3]}'\n"
                        "echo '{\"type\": \"light\", \"id\": \"light.member\", \"on\": true}'\n"
                        "echo '{\"type\": \"thing\", \"id\": \"switch.b\", \"state\": \"on\"}'\nexec sleep 60\n")
            os.chmod(cmd, 0o755)
            li = lights.Lights(cmd, cmd)
            self.addCleanup(li.close)
            li.follow(["switch.b", "light.a", "light.a"])
            end = time.monotonic() + 10
            while len(li.states) < 2 and time.monotonic() < end:
                select.select([li.fileno()], [], [], 1)
                li.read()
            self.assertEqual((li.colour("light.a"), li.level("light.a")), ((1, 2, 3), 40))
            self.assertEqual((li.colour("switch.b"), li.level("switch.b")), (lights.WARM, None))
            self.assertEqual(set(li.states), {"light.a", "switch.b"})
            li.follow([])
            self.assertIsNone(li.proc)
            self.assertIsNone(li.colour("light.a"))

    def test_one_that_ends_at_once_is_started_again_later(self):
        li = lights.Lights("/bin/false", "/etc/hostname")
        self.addCleanup(li.close)
        with mock.patch.object(lights.subprocess, "Popen", side_effect=lights.subprocess.Popen) as made:
            li.follow(["light.a"])
            select.select([li.fileno()], [], [], 10)
            self.assertFalse(li.read())
            for _ in range(5):
                li.follow(["light.a"])
            self.assertEqual(made.call_count, 1)
            self.assertGreater(li.wait(time.monotonic()), lights.AGAIN - 5)
            li.follow(["light.b"])
            self.assertEqual(made.call_count, 2, "another light picked isn't kept waiting")

    def test_nothing_runs_without_home_assistant(self):
        li = lights.Lights("/bin/false", "/nonexistent")
        li.follow(["light.a"])
        self.assertIsNone(li.proc)


if __name__ == "__main__":
    unittest.main()
