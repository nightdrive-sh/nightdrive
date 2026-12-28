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
LOGS = os.path.join(os.path.dirname(HERE), "bin", "logs")
sys.path.insert(0, HERE)
import alert    # noqa: E402
import filelog  # noqa: E402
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


    def test_install_follows_the_picks_kept_through_an_uninstall(self):
        # logs install with a stand-in systemctl first in PATH: what it was asked goes to a file
        bindir, called = os.path.join(self.tmp, "bin"), os.path.join(self.tmp, "systemctl.calls")
        os.makedirs(bindir)
        with open(os.path.join(bindir, "systemctl"), "w") as f:
            f.write(f'#!/bin/sh\necho "$@" >> {called}\n')
        os.chmod(os.path.join(bindir, "systemctl"), 0o755)
        env = dict(os.environ, PATH=bindir + os.pathsep + os.environ["PATH"],
                   XDG_DATA_HOME=os.path.join(self.tmp, "data"))

        def install():
            return subprocess.run([LOGS, "install"], env=env, capture_output=True, text=True, timeout=30)

        def changes():
            # Without the questions: sync's list of programs asks each plugin's is-enabled when the app's entry is new
            # (kit/app.sh, #6196)
            if not os.path.exists(called):
                return []
            with open(called) as f:
                return [c for c in f.read().splitlines() if "is-enabled" not in c.split()]
        self.assertEqual(install().returncode, 0)
        self.assertEqual(changes(), [])                # nothing picked: no service
        alert.add("journal:a.service")
        r = install()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(changes(), [f"--user enable {alert.UNIT_FILE}", f"--user restart {alert.UNIT}"])
        with open(os.path.join(bindir, "systemctl"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        r = install()                                  # no user manager: said, not silent
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("didn't start", r.stderr)


class RetryTest(unittest.TestCase):
    def test_a_source_that_keeps_ending_says_so_once(self):
        # A stopped container wrote a line every 30 s into the journal (#4805); it is still tried every RETRY, as
        # what it writes before a run starts is never seen
        import contextlib
        import io
        r, err = alert.Retry("docker:web"), io.StringIO()
        now = time.monotonic()
        with contextlib.redirect_stderr(err):
            waits = [r.ended("docker ended (1)", now) for _ in range(4)]
            r.ended("docker ended (125)", now)
            r.ended("docker ended (125)", now - alert.LASTED - 1)     # one that ran for long says it again
        self.assertEqual(waits, [alert.RETRY] * 4)
        self.assertEqual(err.getvalue().splitlines(), ["docker:web: docker ended (1), again in 30 s",
                                                       "docker:web: docker ended (125), again in 30 s",
                                                       "docker:web: docker ended (125), again in 30 s"])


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

    def test_a_daily_log_moves_on_to_its_new_file(self):
        # laravel-*.log: yesterday's is followed, then today's comes, and its error is sent (#4803)
        old, new = os.path.join(self.tmp, "app-2026-12-08.log"), os.path.join(self.tmp, "app-2026-12-09.log")
        os.rename(self.log, old)
        os.utime(old, (time.time() - 3600,) * 2)
        sent, stop = [], threading.Event()
        lim = alert.Limiter(sent.append)
        with mock.patch.object(filelog, "SWITCH_EVERY", 0.3):
            t = threading.Thread(target=alert.watch, args=("file:" + self.tmp + "/app-*.log", lim, stop), daemon=True)
            t.start()
            time.sleep(0.7)
            with open(new, "w") as f:
                f.write("2026-12-09 00:00:01 ERROR a new day, broken\n")
            for _ in range(50):
                if sent:
                    break
                time.sleep(0.1)
            stop.set()
            t.join(5)
        self.assertEqual([d["message"] for d in sent], ["ERROR a new day, broken"])
        self.assertFalse(t.is_alive())      # stop ends tail too

    def test_two_files_both_written_dont_take_turns(self):
        # *.log over two files still written: neither is read again from its start, its old error not sent again
        a, b = os.path.join(self.tmp, "a.log"), os.path.join(self.tmp, "b.log")
        os.rename(self.log, a)
        with open(b, "w") as f:
            f.write("2026-12-06 10:00:00 INFO b\n")
        got, stop = [], threading.Event()
        t = threading.Thread(target=filelog.follow, args=(self.tmp + "/*.log", "file:x", got.append),
                             kwargs={"stop": stop, "every": 0.2}, daemon=True)
        t.start()
        for path in (a, b, a, b):
            time.sleep(0.5)
            with open(path, "a") as f:
                f.write("2026-12-06 10:00:01 INFO more\n")
        time.sleep(0.5)
        stop.set()
        t.join(5)
        self.assertNotIn("ERROR before: not sent", [e["message"] for e in got])

    def test_a_traceback_at_priority_6_is_sent(self):
        # a service's traceback on stderr: every line at info in the journal, an error only once folded (#4803)
        argv, parser, _ = alert.command("journal:a.service")
        self.assertNotIn("-p", argv)
        sent = []
        lim = alert.Limiter(sent.append)
        for i, msg in enumerate(["Traceback (most recent call last):", '  File "/x/a.py", line 1, in <module>',
                                 "KeyError: 'token'", "next run"]):
            for e in parser.push(json.dumps({"__REALTIME_TIMESTAMP": str(1796457600000000 + i), "PRIORITY": "6",
                                             "_SYSTEMD_USER_UNIT": "a.service", "_PID": "7", "MESSAGE": msg})):
                lim.offer(e)
        self.assertEqual([(d["message"], d["level"]) for d in sent], [("KeyError: 'token'", "error")])


if __name__ == "__main__":
    unittest.main()
