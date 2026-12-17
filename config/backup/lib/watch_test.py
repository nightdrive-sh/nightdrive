#!/usr/bin/env python3
"""watch.py: the warning of a stale backup that doesn't depend on the timer (#4828)."""
import json
import os
import stat
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testenv  # noqa: E402
# A home of its own before conf.py reads it: no real backup, keyring or bus
TMP = testenv.isolate("backup-watch-test-")
import cli  # noqa: E402
import conf  # noqa: E402
import watch  # noqa: E402

SENT = os.path.join(TMP, "sent.jsonl")
# A `signals` of the test's: each emit's argv a line
RECORDER = """#!/usr/bin/env python3
import json, sys
with open(%r, "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
""" % SENT


def stamp(hours_ago):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - hours_ago * 3600))


def sent():
    try:
        with open(SENT) as f:
            return [json.loads(line) for line in f]
    except FileNotFoundError:
        return []


class Watch(unittest.TestCase):
    def setUp(self):
        tool = os.path.join(TMP, "signals")
        with open(tool, "w") as f:
            f.write(RECORDER)
        os.chmod(tool, stat.S_IRWXU)
        os.environ["NIGHTDRIVE_SIGNALS"] = tool
        for p in (SENT, watch.state_path(), conf.TIMER_OFF, conf.STATE_DIR.parent / "unit-failed.json"):
            if os.path.exists(p):
                os.remove(p)
        conf.save(conf.render("/nonexistent/repo", None))
        conf.write_status({"setup": stamp(24 * 30), "last_ok": stamp(24 * 4), "state": "ok"})
        self.active = False
        watch.timer_active = lambda: self.active

    def test_old_backup_and_stopped_timer_warn_once(self):
        data, _ = watch.run()
        self.assertEqual(data["summary"], "No backup in 4 days")
        self.assertIn("timer isn't running", data["message"])
        self.assertTrue(data["timer_stopped"])
        self.assertEqual(watch.run(), (None, "told already"))
        self.assertEqual(len(sent()), 1)
        argv = sent()[0]
        self.assertEqual(argv[:2], ["emit", "backup.stale"])
        self.assertIn("--or-notify", argv)      # shown even without the bus
        # The next day it tells again, even at an earlier hour than today's (calendar days, not 24 hours)
        today = time.mktime(time.strptime(time.strftime("%Y-%m-%d 18:00"), "%Y-%m-%d %H:%M"))
        os.remove(watch.state_path())
        self.assertIsNotNone(watch.run(today)[0])
        self.assertEqual(watch.run(today + 3 * 3600)[1], "told already")      # 21:00, the same day
        self.assertIsNotNone(watch.run(today + 14 * 3600)[0])                 # 08:00 the next morning

    def test_fresh_backup_or_none_set_up_is_quiet(self):
        conf.write_status({"setup": stamp(24 * 30), "last_ok": stamp(30), "state": "ok"})
        self.assertEqual(watch.run(), (None, "not stale"))
        os.remove(conf.CONF)
        self.assertEqual(watch.run(), (None, "not set up"))
        self.assertEqual(sent(), [])

    def test_the_runs_own_notice_isnt_repeated(self):
        # The timer runs and its stale runs fail: unit-failed tells of them, now or at the next hourly run
        self.active = True
        conf.write_status({"setup": stamp(24 * 30), "last_ok": stamp(24 * 4), "state": "offline",
                           "error": "host down", "last_try": stamp(1)})
        self.assertEqual(watch.run(), (None, "the timer's run tells"))
        # Woken after days asleep: the last try is old, but the streak from before is in unit-failed's state
        conf.write_status(dict(conf.read_status(), last_try=stamp(30)))
        with open(conf.STATE_DIR.parent / "unit-failed.json", "w") as f:
            json.dump({watch.UNIT: {"count": 5, "last": time.time() - 20 * 3600,
                                    "notified": time.time() - 30 * 3600}}, f)
        self.assertEqual(watch.run(), (None, "the timer's run tells"))
        # The timer on but not firing (no try, no failure for days): nothing else tells
        with open(conf.STATE_DIR.parent / "unit-failed.json", "w") as f:
            json.dump({watch.UNIT: {"count": 5, "last": time.time() - 30 * 3600}}, f)
        self.assertIsNotNone(watch.run()[0])
        # With the timer stopped, a streak is old news: it tells
        os.remove(watch.state_path())
        self.active = False
        conf.write_status(dict(conf.read_status(), last_try=stamp(1)))
        self.assertIsNotNone(watch.run()[0])

    def test_not_told_until_sent(self):
        os.environ["NIGHTDRIVE_SIGNALS"] = "/bin/false"
        self.assertEqual(watch.run(), (None, "signals emit failed"))
        self.assertFalse(os.path.exists(watch.state_path()))

    def test_running_timer_says_the_last_error(self):
        # On, but its last try was 5 hours ago: it doesn't fire, and the message says what the try found
        self.active = True
        conf.write_status({"setup": stamp(24 * 30), "last_ok": stamp(24 * 5), "state": "offline",
                           "error": "host down", "last_try": stamp(5)})
        data, _ = watch.run()
        self.assertIn("host down", data["message"])
        self.assertFalse(data["timer_stopped"])

    def test_timer_off_by_the_person_weekly(self):
        cli.timer(False)        # `nightdrive backup timer off` (systemctl left alone in the tests)
        self.assertTrue(conf.timer_off())
        data, _ = watch.run()
        self.assertEqual(data["timer"], "off by you")
        self.assertIn("as you turned it off", data["message"])
        self.assertEqual(watch.run(time.time() + 6 * 24 * 3600), (None, "told already"))
        self.assertIsNotNone(watch.run(time.time() + 7 * 24 * 3600)[0])      # a week later by the calendar
        cli.timer(True)
        self.assertFalse(conf.timer_off())

    def test_never_backed_up(self):
        conf.write_status({"setup": stamp(24 * 4)})
        data, _ = watch.run()
        self.assertEqual(data["summary"], "No backup yet")
        self.assertEqual(data["last_ok"], "")


if __name__ == "__main__":
    unittest.main()
