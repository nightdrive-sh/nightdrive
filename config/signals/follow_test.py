"""A listener that stays on the bus over its restarts (follow.py, #6100), against a bus of the test's own (testbus.py).

    .github/ci/check.py --test config/signals/follow_test.py
"""
import os
import queue
import sys
import threading
import unittest
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import follow  # noqa: E402
from testbus import Bus  # noqa: E402

BACK_S = 10         # a loaded machine's slack: well under the 30 s that Companion once waited


class FollowTest(unittest.TestCase):
    def test_back_and_hearing_after_each_restart(self):
        bus, told = Bus(), queue.Queue()
        self.addCleanup(bus.stop)
        env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": bus.root})
        env.start()
        self.addCleanup(env.stop)
        threading.Thread(target=follow.follow, daemon=True, args=(
            ["user.test"], lambda: told.put("up"), lambda: told.put("heard"), lambda: told.put("down"))).start()
        self.assertEqual(told.get(timeout=BACK_S), "down")          # no bus yet
        for kill in (False, True, False):
            bus.start()
            while (got := told.get(timeout=BACK_S)) == "down":
                pass
            self.assertEqual(got, "up")
            # The bus knows it by its topics and its process (`clients`): the watch is in place once it says so
            self.assertEqual(self.listeners(bus), [{"pid": os.getpid(), "patterns": ["user.test"]}])
            sock, f = bus.stream()
            with sock, f:
                for topic in ("user.other", "user.test"):
                    bus.send(f, {"op": "emit", "msg": {"t": topic}})       # no reply to it
            self.assertEqual(told.get(timeout=BACK_S), "heard")
            bus.down(kill=kill)
            self.assertEqual(told.get(timeout=BACK_S), "down")

    @staticmethod
    def listeners(bus):
        for _ in range(100):
            got = bus.ask({"op": "clients"})["clients"]
            if got and got[0]["patterns"]:
                break
        return got

    def test_soon_at_first_then_more_seldom(self):
        waits = []

        def sleep(s):
            waits.append(s)
            if len(waits) == 6:
                raise SystemExit
        with mock.patch.dict(os.environ), mock.patch.object(follow.time, "sleep", sleep):
            os.environ.pop("XDG_RUNTIME_DIR", None)
            with self.assertRaises(SystemExit):
                follow.follow(["*"], self.fail, self.fail)
        self.assertEqual(waits, [0.5, 1, 2, 4, 5, 5])


if __name__ == "__main__":
    unittest.main()
