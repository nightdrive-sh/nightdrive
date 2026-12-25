#!/usr/bin/env python3
"""nightdrive doctor (#5928): `.github/ci/check.py --test config/doctor/doctor_test.py`. How findings are told, counted
and fixed, with made-up checks: a fix runs only after a yes, each once, and the desktop is looked at again after it."""
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import doctor  # noqa: E402
from found import Finding, Skip  # noqa: E402

doctor.SETTLE = 0


def skips():
    raise Skip("not here")


def breaks():
    raise ValueError("odd")


def said(work, *args, **kw):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = work(*args, **kw)
    return result, out.getvalue()


class Doctor(unittest.TestCase):
    def results(self, *findings):
        return doctor.look_all([("a", "A", lambda: (list(findings), "fine"))])

    def test_a_clean_check_a_skipped_one_and_one_that_breaks(self):
        r = doctor.look_all([("a", "A", lambda: ([], "fine")), ("b", "B", skips), ("c", "C", breaks)])
        self.assertEqual([x["state"] for x in r], ["ok", "skipped", "warning"])
        self.assertEqual([x["detail"] for x in r], ["fine", "not here", ""])
        self.assertIn("ValueError: odd", r[2]["findings"][0].detail)

    def test_notes_alone_are_a_clean_result(self):
        note = self.results(Finding("note", "just so"))
        self.assertTrue(doctor.as_json(note)["ok"])
        self.assertIn("All is well. 1 note above", said(doctor.show, note, False)[1])
        bad = self.results(Finding("note", "just so"), Finding("error", "broken", "why", "do this:", "cmd"))
        self.assertFalse(doctor.as_json(bad)["ok"])
        self.assertEqual(bad[0]["state"], "error")      # the worst first
        text = said(doctor.show, bad, False)[1]
        self.assertIn("1 thing to put right.", text)
        self.assertIn("      do this:\n        cmd\n", text)

    def test_json_has_what_a_caller_needs(self):
        f = doctor.as_json(self.results(Finding("error", "t", "d", "a:", "c", ["true"])))["findings"]
        self.assertEqual(f, [{"check": "a", "level": "error", "title": "t", "detail": "d", "advice": "a:", "command": "c",
                              "fixable": True}])

    def test_a_fix_runs_once_after_a_yes_and_looks_again(self):
        both = self.results(Finding("error", "one", fix=["echo", "first"]), Finding("error", "two", fix=["echo", "first"]),
                            Finding("error", "three", fix=["echo", "second"]))
        looked, asked = [], []

        def look():
            looked.append(1)
            return self.results()       # the first fix put the third right too

        def yes(question, usual):
            asked.append(question)
            return True

        (left, done), text = said(doctor.fix, both, yes, look)
        self.assertEqual((done, len(looked), asked), (1, 1, ["Run echo first?"]))
        self.assertIn("one; two", text)
        self.assertEqual(doctor.wrong(left), [])

    def test_no_means_nothing_runs(self):
        r = self.results(Finding("error", "one", fix=["false"]), Finding("error", "two", fix=["true"]))
        (left, done), text = said(doctor.fix, r, lambda q, usual: False, lambda: self.fail("looked again"))
        self.assertEqual((left, done), (r, 0))
        self.assertNotIn("failed", text)

    def test_a_fix_that_doesnt_help_is_offered_once_and_its_failure_told(self):
        r = self.results(Finding("error", "one", fix=["false"]))
        (left, done), text = said(doctor.fix, r, lambda q, usual: True, lambda: r)
        self.assertEqual((left, done), (r, 1))
        self.assertIn("failed (exit 1)", text)

    def test_enter_alone_isnt_a_yes_where_something_may_be_the_users(self):
        usuals = []
        r = self.results(Finding("warning", "one", fix=["true"], fix_note="kept"), Finding("error", "two", fix=["echo"]))
        said(doctor.fix, r, lambda q, usual: usuals.append(usual) or False, None)
        self.assertEqual(sorted(usuals), [False, True])

    def test_fix_needs_a_terminal_and_no_json(self):
        for args in (["--fix"], ["--fix", "--json"]):
            p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "doctor.py"), *args], stdin=subprocess.DEVNULL,
                               capture_output=True, text=True)
            self.assertEqual((p.returncode, p.stdout), (2, ""), p.stderr)

    def test_the_real_thing_in_an_empty_home(self):
        # No desktop, maybe no systemd: every check still answers, and --json exits with 0 whatever is wrong
        p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "doctor.py"), "--json"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        answer = json.loads(p.stdout)
        self.assertEqual([c["id"] for c in answer["checks"]], [c[0] for c in doctor.CHECKS])
        self.assertEqual([f for f in answer["findings"] if f["title"] == "This check itself failed"], [])
        self.assertIn("links", [f["check"] for f in answer["findings"]])        # nothing is linked there


if __name__ == "__main__":
    unittest.main()
