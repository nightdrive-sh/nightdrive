#!/usr/bin/env python3
"""Tests for log.error (alert.py) in a throwaway home: which sources may be picked and how they are kept, the service
started and stopped to match (a stand-in systemctl), one signal a minute per source with the rest counted, the
message masked and cut, and a file followed from now on. Nothing is sent: emit is a stand-in, and no bus is reached."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import alert    # noqa: E402
import sources  # noqa: E402


def row(message="boom", level="error", source="journal:a.service", unit="a.service"):
    return {"time": "2026-12-06T10:00:00.000+02:00", "ts": 1.0, "level": level, "source": source, "unit": unit,
            "topic": None, "message": message, "trace": None, "data": {}}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class PickTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, HOME=self.tmp, XDG_CONFIG_HOME=os.path.join(self.tmp, "config"))
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp)

    def test_pick_and_let_go(self):
        self.assertEqual(alert.add("journal:a.service"), ("journal:a.service", True))
        self.assertEqual(alert.add(f"file:{self.tmp}/x.log"), ("file:~/x.log", True))
        self.assertEqual(alert.add("ssh:web1"), ("ssh:web1:journal:system", True))
        self.assertEqual(alert.add("ssh:web1:journal:system"), ("ssh:web1:journal:system", False))
        sources.save(["~/mine.log"])     # the files' list stays beside it
        self.assertEqual(alert.picked(), ["journal:a.service", "file:~/x.log", "ssh:web1:journal:system"])
        self.assertTrue(alert.remove("file:~/x.log"))
        self.assertFalse(alert.remove("file:~/x.log"))
        self.assertEqual(sources.load(), ["~/mine.log"])
        self.assertEqual(sources.load("alerts"), ["journal:a.service", "ssh:web1:journal:system"])

    def test_signals_and_nonsense_cant(self):
        for bad in ("signals", "signals:mail.*", "nothing", "docker:-x", "ssh:-oX"):
            with self.assertRaises(ValueError, msg=bad):
                alert.add(bad)
        self.assertEqual(alert.picked(), [])

    def test_the_service_follows_the_picks(self):
        calls = []

        def run(argv, **kw):
            calls.append(argv[2:])
            return subprocess.CompletedProcess(argv, 0, "", "")
        alert.add("journal:a.service")
        self.assertTrue(alert.service(run))
        self.assertEqual(calls, [["enable", alert.UNIT_FILE], ["restart", alert.UNIT]])
        self.assertTrue(os.path.isfile(alert.UNIT_FILE))
        alert.remove("journal:a.service")
        calls.clear()
        alert.service(run)
        self.assertEqual(calls, [["disable", "--now", alert.UNIT]])


class LimiterTest(unittest.TestCase):
    def setUp(self):
        self.sent, self.clock = [], Clock()
        self.lim = alert.Limiter(self.sent.append, mask=lambda t: t.replace("hunter2", "•••"), clock=self.clock)

    def test_one_a_minute_the_rest_counted(self):
        self.lim.offer(row("first"))
        self.lim.offer(row("info", level="info"))       # below error: nothing
        self.lim.offer(row("second"))
        self.lim.offer(row("third", level="critical"))
        self.lim.offer(row("other", source="docker:web", unit=None))
        self.assertEqual([(d["source"], d["message"], d["count"]) for d in self.sent],
                         [("journal:a.service", "first", 1), ("docker:web", "other", 1)])
        self.clock.now += 30
        self.lim.tick()
        self.assertEqual(len(self.sent), 2)
        self.clock.now += 31
        self.lim.tick()
        self.assertEqual(self.sent[-1] | {"time": ""}, {"source": "journal:a.service", "title": "a.service",
                                                       "level": "critical", "message": "third", "time": "",
                                                       "count": 2, "unit": "a.service"})
        self.lim.offer(row("fourth"))      # its minute began with the last one sent
        self.assertEqual(len(self.sent), 3)

    def test_masked_and_cut(self):
        self.lim.offer(row("\x1b[31mpassword hunter2 " + "x" * 400))
        msg = self.sent[0]["message"]
        self.assertTrue(msg.startswith("password ••• x"))
        self.assertEqual(len(msg), alert.MESSAGE_MAX + 2)
        self.assertTrue(msg.endswith(" …"))

    def test_the_real_mask(self):
        mask = alert.mask_function()
        self.assertNotIn("ghp_" + "a" * 36, mask("token ghp_" + "a" * 36))

    def test_titles(self):
        self.assertEqual(alert.title_of("journal:system"), "System")
        self.assertEqual(alert.title_of("journal:system:httpd.service"), "httpd.service")
        self.assertEqual(alert.title_of("docker:web"), "web")
        self.assertEqual(alert.title_of("ssh:web1:file:/var/log/app.log"), "web1 · app.log")
        self.assertEqual(alert.title_of("file:/home/x/Projects/shop/storage/logs/laravel.log"), "shop · laravel.log")

    def test_emit(self):
        got = []
        alert.emit({"source": "docker:web", "message": "m"}, run=lambda argv, **kw: got.append(argv))
        argv = got[0]
        self.assertEqual(argv[1:3], ["emit", "log.error"])
        self.assertEqual(json.loads(argv[argv.index("--json") + 1])["source"], "docker:web")
        self.assertEqual(argv[argv.index("--key") + 1], "docker:web")
        self.assertIn("--or-notify", argv)


class WatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "app.log")
        with open(self.log, "w") as f:
            f.write("2026-12-06 10:00:00 ERROR before: not sent\n")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_a_file_from_now_on(self):
        sent, stop = [], threading.Event()
        lim = alert.Limiter(sent.append)
        t = threading.Thread(target=alert.watch, args=("file:" + self.log, lim, stop), daemon=True)
        t.start()
        time.sleep(0.7)
        with open(self.log, "a") as f:
            f.write("2026-12-06 10:00:05 INFO fine\n2026-12-06 10:00:06 ERROR now it broke\n  at x\n")
        for _ in range(50):
            if sent:
                break
            time.sleep(0.1)
        stop.set()
        self.assertEqual([d["message"] for d in sent], ["ERROR now it broke"])
        self.assertEqual(sent[0]["title"], self.log)


if __name__ == "__main__":
    unittest.main()
