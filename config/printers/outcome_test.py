#!/usr/bin/env python3
"""Tests for whether a completed job did print (outcome.py, #5082): a Samsung C43x's and CUPS's records of the jobs of
13.12.2026, a job the printer aborted or canceled, and what notify.py then tells."""
import os
import sys
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alerts  # noqa: E402
import fakecups  # noqa: E402
import outcome  # noqa: E402

try:
    import notify
except (ImportError, ValueError):  # no GObject introspection
    notify = None

Q = "Samsung_C43x_Series_SEC842519277286"
URI = "ipp://SEC842519277286.local:631/ipp/print"


def theirs(job_id, name, kb, begun, state=9, reasons="job-completed-s", now=1185460):
    """One of the printer's jobs, as it lists them (its reasons cut to 15 characters)"""
    return {"group-tag": "job-attributes-tag", "job-id": job_id, "job-name": name, "job-state": state,
            "job-state-reasons": reasons, "job-k-octets": kb, "time-at-creation": begun, "job-printer-up-time": now}


def ours(kb, fmt="image/urf", age=30):
    return {"group-tag": "job-attributes-tag", "job-id": 25, "job-state": 9, "job-k-octets": kb,
            "document-format": fmt, "time-at-creation": 1797196219, "job-printer-up-time": 1797196219 + age}


# The letter it couldn't decode said "completed" as well, after 513 of its 521.2 KiB
JOBS = [theirs(949, "aino.pdf", 513, 1185121), theirs(950, "alina.pdf", 430, 1185132),
        theirs(951, "aino.pdf", 513, 1185430)]


class Judge(unittest.TestCase):
    def test_read_in_part(self):
        self.assertIn("513 of 522 KB", outcome.judge(JOBS[0], ours(522)))

    def test_read_whole(self):
        self.assertIsNone(outcome.judge(JOBS[1], ours(430)))   # 429.98 KiB: CUPS rounds up
        self.assertIsNone(outcome.judge(theirs(1, "a", 693, 1), ours(694)))  # and the printer down

    def test_sizes_that_say_nothing(self):
        self.assertIsNone(outcome.judge(JOBS[0], ours(900, "application/pdf")))  # a filter's output is another size
        self.assertIsNone(outcome.judge(theirs(1, "a", 0, 1), ours(522)))        # a printer that doesn't count
        self.assertIsNone(outcome.judge(theirs(1, "a", None, 1), ours(522)))
        self.assertIsNone(outcome.judge(JOBS[0], {}))                            # CUPS has forgotten the job

    def test_aborted_and_canceled(self):
        def said(state, reasons):
            return outcome.judge(theirs(1, "a", 5, 1, state, reasons), {})
        self.assertEqual(said(8, ["aborted-by-syst", "document-format"]), "It couldn't read the document.")
        self.assertEqual(said(8, "document-unprintable-error"), "It couldn't read the document.")
        self.assertEqual(said(8, "aborted-by-system"), "The printer gave up on it.")
        self.assertEqual(said(7, "job-canceled-at-device"), "Canceled at the printer.")

    def test_the_record_of_this_job(self):
        def found(age, *judged):
            return (outcome.record(JOBS, "aino.pdf", age, set(judged)) or {}).get("job-id")
        self.assertEqual(found(30), 951)        # the one before, of the same name, began long before this job
        self.assertIsNone(found(20))            # only older ones: this job isn't there yet
        self.assertEqual(found(339), 949)       # two sent at once: the first one first
        self.assertEqual(found(339, 949), 951)  # then the next
        self.assertIsNone(outcome.record(None, "aino.pdf", 30, set()))
        self.assertIsNone(outcome.record([{"job-name": "aino.pdf", "job-id": 1}], "aino.pdf", 30, set()))


class Ask(unittest.TestCase):
    def setUp(self):
        self.fake = fakecups.Fake()
        self.addCleanup(self.fake.close)
        self.fake.network((Q, URI))
        self.printer("completed", JOBS)
        self.cups(ours(522))
        # The clock moves only as outcome.py sleeps, and then the printer's does too
        self.now, self.later = 100.0, []
        clock = mock.Mock(sleep=self.sleep, monotonic=lambda: self.now)  # outcome.py's alone, not subprocess's
        p = mock.patch.object(outcome, "time", clock)
        p.start()
        self.addCleanup(p.stop)

    def printer(self, which, jobs):
        self.fake.answer("ipptool", jobs, when=[URI, f"which={which} "])

    def cups(self, job):
        self.fake.answer("ipptool", [job], when=["ipp://localhost/jobs/25", "/job.test"])

    def sleep(self, seconds):
        self.now += seconds
        if self.later:
            self.later.pop(0)()

    def test_asks_the_printer_and_cups(self):
        judged = set()
        self.assertIn("513 of 522 KB", outcome.failure(Q, 25, "aino.pdf", judged))
        self.assertEqual(judged, {951})
        self.assertEqual(self.now, 100)  # finished: no waiting

    def test_a_job_still_waiting_at_the_printer(self):
        # CUPS called the job completed while the printer waited for paper; it failed 230 s later
        self.printer("completed", JOBS[:2])
        self.printer("not-completed", [theirs(951, "aino.pdf", 513, 1185430, state=5)])

        def finished():
            self.printer("not-completed", [])
            self.printer("completed", JOBS)
        self.later = [lambda: None] * 45 + [finished]
        self.assertIn("513 of 522 KB", outcome.failure(Q, 25, "aino.pdf", set()))
        self.assertEqual(self.now, 100 + 46 * outcome.EVERY)

    def test_a_retry_isnt_judged_by_the_failure_before(self):
        self.cups(ours(669, age=5))
        self.assertIsNone(outcome.failure(Q, 25, "aino.pdf", set()))  # only the old record: nothing to say
        self.now, good = 100.0, theirs(956, "aino.pdf", 668, 1185457)
        self.later = [lambda: self.printer("completed", JOBS + [good])]
        judged = set()
        self.assertIsNone(outcome.failure(Q, 25, "aino.pdf", judged))
        self.assertEqual(judged, {956})

    def test_never_finished(self):
        self.printer("completed", [])
        self.printer("not-completed", [theirs(951, "aino.pdf", 513, 1185430, state=5)])
        with mock.patch.object(outcome, "LIMIT", 60):
            self.assertIn("hasn't finished", outcome.failure(Q, 25, "aino.pdf", set()))
        self.assertEqual(self.now, 160)

    def test_a_printer_that_doesnt_tell(self):
        self.assertIsNone(outcome.failure(Q, 25, "unknown.pdf", set()))
        self.fake.answer("ipptool", "", when=[URI], rc=1)
        self.assertIsNone(outcome.failure(Q, 25, "aino.pdf", set()))
        self.assertIsNone(outcome.failure("gone", 25, "aino.pdf", set()))


@unittest.skipUnless(notify, "needs GObject introspection (python3-gobject)")
class Told(unittest.TestCase):
    """What Teller shows for CUPS's JobCompleted."""
    DONE = ("", "", Q, 3, "none", True, 25, alerts.JOB_COMPLETED, "job-completed-successfully", "aino.pdf", 1)

    def shown(self, **failure):
        teller = notify.Teller.__new__(notify.Teller)  # without its notifier's bus
        teller.rules, teller.notifier, teller.timer = alerts.Alerts(), mock.Mock(), 0

        teller.asking, told = {}, threading.Event()
        with mock.patch.object(outcome, "failure", **failure) as asked, \
                mock.patch.object(notify.GLib, "idle_add", lambda f: (self.assertFalse(f()), told.set())):
            teller.event("JobCompleted", self.DONE)
            self.assertTrue(told.wait(10))
        asked.assert_called_once_with(Q, 25, "aino.pdf", set())
        return [(n.title, n.kind) for (n,), _ in teller.notifier.show.call_args_list]

    def test_printed(self):
        self.assertEqual(self.shown(return_value=None), [("Printed aino.pdf", "done")])

    def test_failed_at_the_printer(self):
        self.assertEqual(self.shown(return_value="It stopped."), [("Couldn't print aino.pdf", "problem")])

    def test_printed_when_asking_fails(self):
        self.assertEqual(self.shown(side_effect=OSError("x")), [("Printed aino.pdf", "done")])


if __name__ == "__main__":
    unittest.main()
