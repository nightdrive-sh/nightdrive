#!/usr/bin/env python3
"""`status printers` (#3687): when the top bar shows the printer, read from the state file nightdrive-printers.service
writes: `python3 config/topbar/scripts/status_printers_test.py`. Runs in a throwaway cache folder."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

STATUS = str(Path(__file__).resolve().parent / "status")
HP = "HP_LaserJet_M209dw_545CDE"
TONER_LOW = {"reason": "toner-low", "severity": "warning", "text": "Toner low"}


def printer(state="idle", *reasons):
    return {"name": HP, "info": "HP LaserJet M209dw", "state": state, "reasons": list(reasons)}


def job(n, state="pending"):
    return {"id": n, "printer": HP, "title": f"doc{n}.pdf", "state": state, "pages": 0}


def error(reason):
    return {"reason": reason, "severity": "error", "text": reason}


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class StatusPrinters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = dict(os.environ, XDG_CACHE_HOME=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def status(self, printers=None, jobs=None):
        if printers is not None:
            d = Path(self.tmp.name, "nightdrive")
            d.mkdir(exist_ok=True)
            (d / "printers.json").write_text(json.dumps({"printers": printers, "jobs": jobs or []}))
        out = subprocess.run(["bash", STATUS, "printers"], env=self.env, capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_hidden_without_the_service(self):
        self.assertEqual(self.status()["icon"], "")

    def test_hidden_while_nothing_prints(self):
        # Low toner is a warning that lasts for days: not a reason to show the icon
        self.assertEqual(self.status([printer("idle", TONER_LOW)])["icon"], "")

    def test_a_job_that_prints_breathes(self):
        # busy: BarModule's slow fade while it prints (#5385)
        self.assertEqual(self.status([printer("printing", TONER_LOW)], [job(1, "printing")]),
                         {"icon": "printer", "text": "", "class": "busy"})

    def test_a_job_that_only_waits_stays_still(self):
        self.assertEqual(self.status([printer()], [job(1)]), {"icon": "printer", "text": "", "class": ""})

    def test_trouble_wins_over_printing(self):
        got = self.status([printer("stopped", error("media-jam"))], [job(1, "printing")])
        self.assertEqual(got["class"], "critical")

    def test_jobs_are_counted(self):
        self.assertEqual(self.status([printer()], [job(1), job(2), job(3)])["text"], "3")

    def test_red_while_its_printer_is_in_trouble(self):
        got = self.status([printer("stopped", error("media-empty"))], [job(1, "stopped")])
        self.assertEqual((got["icon"], got["class"]), ("printer", "critical"))

    def test_red_while_its_printer_doesnt_answer(self):
        self.assertEqual(self.status([printer("unreachable")], [job(1)])["class"], "critical")

    def test_a_jam_without_a_job(self):
        got = self.status([printer("idle", error("media-jam"))])
        self.assertEqual((got["icon"], got["class"]), ("printer-x", "critical"))

    def test_no_toner_without_a_job_stays_hidden(self):
        self.assertEqual(self.status([printer("idle", error("toner-empty"))])["icon"], "")

    def test_a_broken_file_hides_it(self):
        d = Path(self.tmp.name, "nightdrive")
        d.mkdir()
        (d / "printers.json").write_text("{half")
        self.assertEqual(self.status()["icon"], "")


if __name__ == "__main__":
    unittest.main()
