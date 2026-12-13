#!/usr/bin/env python3
"""Tests for whether a completed job did print (outcome.py, #5082): a Samsung C43x's and CUPS's records of the jobs of
13.12.2026, a job the printer aborted or canceled, and what notify.py then tells."""
import os
import sys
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


def theirs(job_id, name, kb, done, state=9, reasons="job-completed-successfully", now=1185460):
    """One of the printer's jobs, as it lists them"""
    return {"group-tag": "job-attributes-tag", "job-id": job_id, "job-name": name, "job-state": state,
            "job-state-reasons": reasons, "job-k-octets": kb, "time-at-completed": done, "job-printer-up-time": now}


def ours(kb, fmt="image/urf"):
    return {"group-tag": "job-attributes-tag", "job-id": 25, "job-state": 9, "job-k-octets": kb, "document-format": fmt}


# The letter it couldn't decode said "completed" as well, after 513 of its 521.2 KiB
JOBS = [theirs(949, "aino.pdf", 513, 1185361), theirs(950, "alina.pdf", 430, 1185386),
        theirs(951, "aino.pdf", 513, 1185451)]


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
        self.assertEqual(said(8, ["aborted-by-system", "document-format-error"]), "It couldn't read the document.")
        self.assertEqual(said(8, "aborted-by-system"), "The printer gave up on it.")
        self.assertEqual(said(8, ["aborted-by-system", "resources-are-not-supported"]),
                         "The printer gave up on it (resources-are-not-supported).")
        self.assertEqual(said(7, "job-canceled-at-device"), "Canceled at the printer.")

    def test_the_last_job_of_that_name(self):
        self.assertEqual(outcome.latest(JOBS, "aino.pdf")["job-id"], 951)
        self.assertIsNone(outcome.latest(JOBS, "other.pdf"))
        self.assertIsNone(outcome.latest(None, "aino.pdf"))
        self.assertIsNone(outcome.latest([theirs(1, "a", 5, 100, now=100 + outcome.RECENT + 1)], "a"))  # an old one


class Ask(unittest.TestCase):
    def setUp(self):
        self.fake = fakecups.Fake()
        self.addCleanup(self.fake.close)
        self.fake.network((Q, URI))
        self.fake.answer("ipptool", JOBS, when=[URI, "printer-jobs.test"])
        self.fake.answer("ipptool", [ours(522)], when=["ipp://localhost/jobs/25", "/job.test"])

    def test_asks_the_printer_and_cups(self):
        self.assertIn("513 of 522 KB", outcome.failure(Q, 25, "aino.pdf"))
        self.assertIsNone(outcome.failure(Q, 25, "unknown.pdf"))

    def test_a_printer_that_doesnt_answer(self):
        self.fake.answer("ipptool", "", when=[URI, "printer-jobs.test"], rc=1)
        self.assertIsNone(outcome.failure(Q, 25, "aino.pdf"))
        self.assertIsNone(outcome.failure("gone", 25, "aino.pdf"))


@unittest.skipUnless(notify, "needs GObject introspection (python3-gobject)")
class Told(unittest.TestCase):
    """What Teller shows for CUPS's JobCompleted."""
    DONE = ("", "", Q, 3, "none", True, 25, alerts.JOB_COMPLETED, "job-completed-successfully", "aino.pdf", 1)

    def shown(self, **failure):
        teller = notify.Teller.__new__(notify.Teller)  # without its notifier's bus
        teller.rules, teller.notifier, teller.timer = alerts.Alerts(), mock.Mock(), 0

        def thread(target, args, daemon):
            return mock.Mock(start=lambda: target(*args))
        with mock.patch.object(outcome, "failure", **failure) as asked, \
                mock.patch.object(notify.threading, "Thread", thread), \
                mock.patch.object(notify.GLib, "idle_add", lambda f: self.assertFalse(f())):
            teller.event("JobCompleted", self.DONE)
        asked.assert_called_once_with(Q, 25, "aino.pdf")
        return [(n.title, n.kind) for (n,), _ in teller.notifier.show.call_args_list]

    def test_printed(self):
        self.assertEqual(self.shown(return_value=None), [("Printed aino.pdf", "done")])

    def test_failed_at_the_printer(self):
        self.assertEqual(self.shown(return_value="It stopped."), [("Couldn't print aino.pdf", "problem")])

    def test_printed_when_asking_fails(self):
        self.assertEqual(self.shown(side_effect=OSError("x")), [("Printed aino.pdf", "done")])


if __name__ == "__main__":
    unittest.main()
