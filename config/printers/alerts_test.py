#!/usr/bin/env python3
"""Tests for what printing tells (alerts.py), fed CUPS's D-Bus signals as they came from the HP on 26.11.2026: a job
printed or canceled, out of paper and loaded again, a flickering reason, a printer that doesn't answer, and low toner
told once until a new cartridge."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import alerts  # noqa: E402

Q = "HP_LaserJet_M209dw_545CDE"
URI = f"ipp://nightdrive/printers/{Q}"


def job(state, reasons="none", job_reasons="none", job_id=4, pages=0, title="report.pdf"):
    """A job's signal: (text, printer-uri, printer-name, printer-state, reasons, accepting, job-id, job-state,
    job-state-reasons, job-name, impressions)."""
    pstate = 4 if state == alerts.JOB_PRINTING else 3
    return ("", URI, Q, pstate, reasons, True, job_id, state, job_reasons, title, pages)


def printer(reasons="none", state=3):
    return ("", URI, Q, state, reasons, True)


def titles(result):
    show, _gone = result
    return [n.title for n in show]


class Jobs(unittest.TestCase):
    def setUp(self):
        self.a = alerts.Alerts()

    def test_printed_is_a_quiet_card_once(self):
        show, _ = self.a.event("JobCompleted", job(9, pages=3), 10)
        self.assertEqual([(n.title, n.body, n.kind) for n in show],
                         [("Printed report.pdf", "HP LaserJet M209dw 545CDE · 3 pages", "done")])
        self.assertEqual(titles(self.a.event("JobCompleted", job(9, pages=3), 11)), [])

    def test_the_name_print_dialogs_show(self):
        self.a.printers([{"name": Q, "dnssd_name": "HP LaserJet M209dw (545CDE)", "state": "idle"}])
        show, _ = self.a.event("JobCompleted", job(9, pages=1), 10)
        self.assertEqual(show[0].body, "HP LaserJet M209dw (545CDE) · 1 page")

    def test_canceled_here_says_nothing(self):
        # As the real signal said: "Job canceled by "jarilehtinen"", job-canceled-by-user
        self.assertEqual(titles(self.a.event("JobCompleted", job(7, job_reasons="job-canceled-by-user"), 10)), [])

    def test_canceled_at_the_printer_and_aborted(self):
        got = titles(self.a.event("JobCompleted", job(7, job_reasons="job-canceled-at-device"), 10))
        self.assertEqual(got, ["Couldn't print report.pdf"])
        show, _ = self.a.event("JobCompleted", job(8, job_reasons="document-format-error", job_id=5), 11)
        self.assertEqual(show[0].body, "HP LaserJet M209dw 545CDE: It couldn't read the document.")

    def test_held_and_waiting_jobs_say_nothing(self):
        self.assertEqual(titles(self.a.event("JobCreated", job(4, job_reasons="job-hold-until-specified"), 10)), [])
        self.assertEqual(titles(self.a.event("JobState", job(3), 10)), [])


class Problems(unittest.TestCase):
    def setUp(self):
        self.a = alerts.Alerts()

    def test_out_of_paper_then_loaded(self):
        show, gone = self.a.event("PrinterStateChanged", job(5, "media-empty-error"), 10)
        self.assertEqual([(n.key, n.title, n.job, n.actions) for n in show],
                         [(f"{Q}:media-empty", "HP LaserJet M209dw 545CDE: Out of paper", 4,
                           [("cancel", "Cancel job"), ("queue", "Open queue")])])
        # Still out of paper, other reasons coming and going: not again
        self.assertEqual(titles(self.a.event("JobProgress", job(5, "media-empty-error,media-low-warning"), 12)), [])
        # Loaded: the card goes, and the job finishing says it printed
        show, gone = self.a.event("PrinterStateChanged", job(5, "none"), 30)
        self.assertEqual((show, gone), ([], [f"{Q}:media-empty"]))
        self.assertEqual(titles(self.a.event("JobCompleted", job(9, pages=2), 40)), ["Printed report.pdf"])

    def test_a_flickering_reason_is_told_once_per_job(self):
        self.assertEqual(len(titles(self.a.event("x", job(5, "media-jam-error"), 10))), 1)
        self.a.event("x", job(5, "none"), 11)
        self.assertEqual(titles(self.a.event("x", job(5, "media-jam-error"), 12)), [])
        # The next job's jam is news again
        _show, gone = self.a.event("JobCompleted", job(8), 20)
        self.assertEqual(titles(self.a.event("x", job(5, "media-jam-error", job_id=5), 21)),
                         ["HP LaserJet M209dw 545CDE: Paper jam"])

    def test_job_over_takes_its_problems_away(self):
        self.a.event("x", job(5, "cover-open-error"), 10)
        _show, gone = self.a.event("JobCompleted", job(7, job_reasons="job-canceled-by-user"), 11)
        self.assertEqual(gone, [f"{Q}:cover-open"])

    def test_reports_and_warnings_of_no_concern_say_nothing(self):
        self.assertEqual(titles(self.a.event("x", printer("cups-waiting-for-job-completed,other-warning"), 10)), [])


class NotAnswering(unittest.TestCase):
    def setUp(self):
        self.a = alerts.Alerts()

    def test_connecting_for_a_minute(self):
        self.a.event("JobState", job(5, "connecting-to-device"), 100)
        self.assertEqual(self.a.next_check(100), alerts.GRACE)
        self.assertEqual(self.a.check(130), [])
        show = self.a.check(100 + alerts.GRACE)
        self.assertEqual([(n.title, n.job) for n in show], [("HP LaserJet M209dw 545CDE isn't answering", 4)])
        self.assertIsNone(self.a.next_check(200))  # told: no timer left running
        self.assertEqual(self.a.check(300), [])
        # It answers: the card goes
        _show, gone = self.a.event("JobState", job(5, "none"), 310)
        self.assertEqual(gone, [f"{Q}:answering"])

    def test_connecting_briefly_says_nothing(self):
        self.a.event("JobState", job(5, "connecting-to-device"), 100)
        self.a.event("JobCompleted", job(9), 105)
        self.assertIsNone(self.a.next_check(105))

    def test_offline_at_once(self):
        self.assertEqual(titles(self.a.event("x", job(5, "offline-report"), 10)),
                         ["HP LaserJet M209dw 545CDE isn't answering"])


class Low(unittest.TestCase):
    TONER = {"name": "Black Toner", "type": "toner", "level": 8, "low": True}

    def test_low_toner_once_until_a_new_cartridge(self):
        a = alerts.Alerts()
        got = titles(a.event("x", job(5, "toner-low-report"), 10))
        self.assertEqual(got, ["HP LaserJet M209dw 545CDE: Toner low"])
        self.assertTrue(a.changed)
        self.assertEqual(titles(a.event("JobCompleted", job(9, "toner-low-report", job_id=5), 20))[1:], [])
        # A restart with the memory: still not again, from a read of the printer either
        b = alerts.Alerts(a.memory)
        low = {"name": Q, "state": "idle", "reasons": [], "supplies": [self.TONER]}
        self.assertEqual(b.printers([low]), ([], []))
        # A new cartridge: forgotten, and the next one running low is told, with what is left
        b.printers([dict(low, supplies=[dict(self.TONER, level=100, low=False)])])
        self.assertEqual(b.memory, {})
        show, _ = b.printers([low])
        self.assertEqual(show[0].body, "Black Toner: 8% left. It prints on until it runs out: have a new one ready.")

    def test_an_unreachable_printer_forgets_nothing(self):
        a = alerts.Alerts({Q: ["toner-low"]})
        a.printers([{"name": Q, "state": "unreachable", "reasons": [], "supplies": []}])
        self.assertEqual(a.memory, {Q: ["toner-low"]})

    def test_ink(self):
        a = alerts.Alerts()
        show, _ = a.printers([{"name": "Canon", "state": "idle", "reasons": [],
                               "supplies": [{"name": "Cyan", "type": "ink-cartridge", "level": 5, "low": True}]}])
        self.assertEqual((show[0].title, show[0].body),
                         ("Canon: Ink low", "Cyan: 5% left. It prints on until it runs out: have a new one ready."))

    def test_zero_is_almost_empty(self):
        # The HP M209dw on 26.11.2026: marker-levels 0, printer-state-reasons only toner-low-warning, still printing
        a = alerts.Alerts()
        show, _ = a.printers([{"name": Q, "state": "idle", "reasons": [{"reason": "toner-low"}],
                               "supplies": [dict(self.TONER, name="Black Cartridge HP W1350A", level=0)]}])
        self.assertTrue(show[0].body.startswith("Black Cartridge HP W1350A: almost empty."))


if __name__ == "__main__":
    unittest.main()
