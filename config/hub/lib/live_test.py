"""`nightdrive hub live` (live.py): a change on one computer, or straight on the Hub, reaches the other within
seconds, and the sync's own writes don't start syncs without end. Against the Hub in memory here, and the real one in
e2e_test.py.

    .github/ci/check.py --test config/hub/lib/live_test.py
"""
import http.client
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devices  # noqa: E402
import live  # noqa: E402
import settings  # noqa: E402
import testhub  # noqa: E402

SOON = 5        # seconds: #4069's promise, a change on the other computer within this


def until(check, timeout=SOON):
    """The time it took for check() to be true, or None when it wasn't within timeout."""
    start = time.monotonic()
    while time.monotonic() - start < timeout:
        if check():
            return time.monotonic() - start
        time.sleep(0.05)
    return None


class Scenarios:
    """Each test gets a Hub (start_hub() → (url, stop)) and two devices, `home` running `nightdrive hub live`."""

    def start_hub(self):
        raise NotImplementedError

    def setUp(self):
        self.url, self.stop_hub = self.start_hub()
        self.home, self.work = devices.Device("home"), devices.Device("work")
        self.seed = self.home.add("home", "Already here")
        self.home.run("join", self.url)
        self.work.run("join", self.url)
        self.proc = subprocess.Popen([sys.executable, "-I", devices.CLI, "live"], env=self.home.env,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        time.sleep(0.5)     # its first sync and its watch in place

    def tearDown(self):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        finally:
            self.proc.stderr.close()
        self.stop_hub()
        self.home.close()
        self.work.close()

    def last_try(self):
        st = self.home.status()
        return st["last_try"]

    def test_a_task_from_the_other_computer_comes_within_seconds(self):
        t = self.work.add("work", "From work")
        self.work.sync()
        took = until(lambda: self.home.read(t) is not None)
        self.assertIsNotNone(took, "not here within %d s" % SOON)
        self.assertIn("From work", self.home.read(t))

    def test_a_task_done_on_the_other_computer_comes_within_seconds(self):
        self.work.sync()
        self.work.write(self.seed, devices.vtodo("seed", "Already here").replace("NEEDS-ACTION", "COMPLETED"))
        self.work.sync()
        self.assertIsNotNone(until(lambda: "COMPLETED" in (self.home.read(self.seed) or "")))

    def test_a_task_added_here_reaches_the_hub_within_seconds(self):
        t = self.home.add("home", "From home")

        def there():
            self.work.sync()
            return self.work.read(t) is not None
        self.assertIsNotNone(until(there), "not on the Hub within %d s" % SOON)

    def test_a_file_put_straight_on_the_hub_comes_within_seconds(self):
        # As curl (or the phone) does it: one PUT, no client of ours
        u = urlsplit(self.url)
        body = devices.vtodo("curl-1", "From curl").encode()
        conn = http.client.HTTPConnection(u.hostname, u.port, timeout=5)
        conn.request("PUT", "/v1/c/tasks/files/home/curl-1.ics?base=0", body=body)
        self.assertEqual(conn.getresponse().status, 200)
        conn.close()
        self.assertIsNotNone(until(lambda: self.home.read("home/curl-1.ics") is not None))

    def test_its_own_writes_dont_start_more_syncs(self):
        t = self.work.add("work", "From work")
        self.work.sync()
        self.assertIsNotNone(until(lambda: self.home.read(t) is not None))
        self.home.add("home", "From home")
        time.sleep(2)
        first = self.last_try()
        time.sleep(2.5)     # the status's time is in seconds: a sync meanwhile would change it
        self.assertEqual(self.last_try(), first)
        self.assertIsNone(self.proc.poll(), self.proc.stderr.read() if self.proc.poll() is not None else "")

    @unittest.skipIf(os.geteuid() == 0, "root reads every file, whatever its permissions")
    def test_files_it_cant_read_dont_end_it(self):
        # Permission to a task and to a whole list taken away while it runs: each change was a crash (#4676)
        shut = [os.path.join(self.home.tasks, self.seed), os.path.join(self.home.tasks, "closed")]
        self.home.add("closed", "In a list that can't be read")
        for p in shut:
            os.chmod(p, 0)
        try:
            t = self.home.add("other", "Goes all the same")

            def there():
                self.work.sync()
                return self.work.read(t) is not None
            self.assertIsNotNone(until(there), "not on the Hub within %d s" % SOON)
            self.assertIsNotNone(self.work.read(self.seed))     # unread here isn't deleted
            back = self.work.add("work", "And back")
            self.work.sync()
            self.assertIsNotNone(until(lambda: self.home.read(back) is not None))
            self.assertIsNone(self.proc.poll(), "the service ended")
        finally:
            for p in shut:
                os.chmod(p, 0o700)

    def test_the_hub_away_and_back(self):
        # Nothing breaks while the Hub is down, and once it is back what changed meanwhile goes both ways
        if not hasattr(self, "restart_hub"):
            self.skipTest("only the Hub in memory can come back at the same address")
        self.restart_hub(down=True)
        t = self.home.add("home", "While away")
        time.sleep(1)
        self.restart_hub(down=False)

        def there():
            self.work.sync()
            return self.work.read(t) is not None
        self.assertIsNotNone(until(there, 15))
        self.assertIsNone(self.proc.poll())


class MemoryHubTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        self.hub = testhub.TestHub()
        return self.hub.url, lambda: self.hub.stop()

    def restart_hub(self, down):
        """Down: the address refuses; up: the same Hub with its files at the same address."""
        if down:
            self.snap, self.port = self.hub.snapshot(), urlsplit(self.hub.url).port
            self.hub.stop()
        else:
            self.hub = testhub.TestHub(port=self.port)
            self.hub.restore(self.snap, same_id=True)

    def test_a_change_made_in_a_short_cut_goes_once_it_is_over(self):
        # The waiting request lives through the cut, so no answer of it tells that the Hub is back (#6074)
        self.hub.mem.away = True
        t = self.home.add("home", "In the cut")
        self.assertIsNotNone(until(lambda: self.home.status()["state"] == "offline"), "no sync met the cut")
        time.sleep(4)
        self.assertNotIn(t, self.hub.live())
        self.hub.mem.away = False
        self.assertIsNotNone(until(lambda: t in self.hub.live(), 12), "not on the Hub 12 s after the cut")
        self.assertIsNone(self.proc.poll())


class AgainTest(unittest.TestCase):
    """When the Syncer tries again a sync that didn't reach the Hub."""

    def setUp(self):
        self.stop, self.times, self.answers = threading.Event(), [], []
        self.said = []
        for p in (mock.patch.object(live, "AGAIN", (0.1, 0.2, 0.4)), mock.patch.object(live, "BUSY", 0.1),
                  mock.patch.object(live, "log", self.said.append)):
            p.start()
            self.addCleanup(p.stop)
        self.syncer = live.Syncer(self.stop, self.run_sync)

    def tearDown(self):
        self.stop.set()
        self.syncer.join(5)

    def run_sync(self):
        """The next of the answers, the last of them from then on."""
        self.times.append(time.monotonic())
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return {"state": a}

    def gaps(self):
        return [b - a for a, b in zip(self.times, self.times[1:])]

    def start(self, *answers):
        self.answers = list(answers)
        self.syncer.start()
        self.syncer.request()

    def test_the_wait_grows_up_to_a_limit(self):
        self.start("offline")
        self.assertIsNotNone(until(lambda: len(self.times) >= 6))
        for gap, least in zip(self.gaps(), (0.1, 0.2, 0.4, 0.4, 0.4)):
            self.assertGreaterEqual(gap, least)

    def test_none_after_the_hub_answered(self):
        self.start("offline", "offline", "ok")
        self.assertIsNotNone(until(lambda: len(self.times) == 3))
        time.sleep(1.2)     # past every step, and the thread's own look once a second
        self.assertEqual(len(self.times), 3)
        self.assertEqual((self.syncer.fails, self.syncer.again), (0, None))

    def test_changes_meanwhile_dont_use_up_the_short_steps(self):
        with mock.patch.object(live, "AGAIN", (1, 60)):
            self.start("offline")
            for n in range(1, 4):
                self.assertIsNotNone(until(lambda: self.syncer.count == n))
                self.syncer.request()       # goes at once, whatever the wait
            self.assertIsNotNone(until(lambda: self.syncer.count == 4, 0.8))
            self.assertEqual(self.syncer.fails, 1)
            self.assertIsNotNone(until(lambda: self.syncer.count == 5, 2), "the try of its own didn't come")

    def test_an_error_or_a_busy_lock_in_a_try_isnt_a_tight_loop(self):
        self.start("offline", settings.Busy("x"), "offline", ValueError("a bug"))
        self.assertIsNotNone(until(lambda: self.said))
        time.sleep(1.2)
        self.assertEqual(len(self.times), 4)        # the bug's sync waits for the next change, as before


class NotJoinedTest(unittest.TestCase):
    def test_ends_at_once(self):
        d = devices.Device("alone")
        try:
            r = subprocess.run([sys.executable, "-I", devices.CLI, "live"], env=d.env, capture_output=True,
                               text=True, timeout=10)
            self.assertEqual(r.returncode, 0)
            self.assertIn("not joined", r.stderr)
        finally:
            d.close()


class NewsTest(unittest.TestCase):
    def test_own_writes_and_foreign_files_are_not_news(self):
        class Man:
            def get(self, path):
                return {"mine.ics": {"v": 7}}.get(path)

        class Rule:
            def accept(self, path):
                return not path.startswith("stray")
        changes = [{"path": "mine.ics", "version": 7}, {"path": "stray", "version": 8},
                   {"path": "theirs.ics", "version": 9}, {"path": "mine.ics", "version": 10}]
        self.assertEqual([c["version"] for c in live.news(Man(), Rule(), changes)], [9, 10])


if __name__ == "__main__":
    unittest.main()
