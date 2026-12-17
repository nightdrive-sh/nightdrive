#!/usr/bin/env python3
"""Tests for Claude's printing tools (printing.py, tools/printing.json) against fake CUPS commands
(config/printers/fakecups.py) and a fake `nightdrive files check`: the card's rows, the folder rule, a print that
refuses when the printer changed since the card, and cancelling only a job that is there."""
import contextlib
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "printers"))
import fakecups  # noqa: E402
import printing  # noqa: E402
from fakecups import BROTHER, BROTHER_URI, HP, HP_URI  # noqa: E402

LABEL = "HP LaserJet M209dw (545CDE)"

# `nightdrive files check --json -- PATH`: refuses a path with "private" in it as the real one refuses a folder Claude
# may not use, else gives the file as it is
FILES = r'''#!PYTHON
import json, os, sys
path = sys.argv[-1]
if "private" in path:
    sys.exit(path + " is outside the folders Claude may use")
print(json.dumps({"files": [os.path.realpath(path)], "size": os.path.getsize(path)}))
'''


class Base(unittest.TestCase):
    def setUp(self):
        self.fake = fakecups.Fake()
        self.fake.network((HP, HP_URI), (BROTHER, BROTHER_URI))
        self.fake.answer("lpstat", f"system default destination: {HP}\n", when=["-d"])
        self.fake.answer("lp", f"request id is {HP}-42 (1 file(s))\n")
        nd = os.path.join(self.fake.bin, "nightdrive")
        with open(nd, "w") as f:
            f.write(FILES.replace("PYTHON", sys.executable))
        os.chmod(nd, os.stat(nd).st_mode | stat.S_IXUSR)
        self.files = tempfile.mkdtemp(prefix="printing-test-")
        self.addCleanup(shutil.rmtree, self.files, True)
        self.addCleanup(self.fake.close)

    def file(self, name, text="hello\n"):
        path = os.path.join(self.files, name)
        with open(path, "w") as f:
            f.write(text)
        return path

    def run_main(self, *argv, card=None):
        env = {"NIGHTDRIVE_MCP_CARD": json.dumps(card)} if card else {}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = printing.main(list(argv))
        return rc, json.loads(out.getvalue()) if rc == 0 else None, err.getvalue()


class Card(Base):
    def test_default_printer_and_file(self):
        rc, rows, _ = self.run_main("card", "--", self.file("notes.txt"))
        self.assertEqual(rc, 0)
        self.assertEqual(rows["Printer"], f"{LABEL} · Toner low")  # the default by network, with what it says
        self.assertTrue(rows["File"].startswith("notes.txt · Text · "))

    def test_unreachable_printer_says_so(self):
        rc, rows, _ = self.run_main("card", "--printer", BROTHER, "--", self.file("a.txt"))
        self.assertEqual(rc, 0)
        self.assertEqual(rows["Printer"], "Brother HL-L2350DW · unreachable")

    def test_outside_the_folders_stops_before_the_card(self):
        rc, _, err = self.run_main("card", "--", self.file("private.txt"))
        self.assertEqual(rc, 1)
        self.assertIn("outside the folders", err)

    def test_folder_is_refused(self):
        rc, _, err = self.run_main("card", "--", self.files)
        self.assertEqual(rc, 1)
        self.assertIn("one file per call", err)

    def test_not_printable(self):
        path = os.path.join(self.files, "a.zip")
        with open(path, "wb") as f:
            f.write(b"PK\x03\x04" + b"\0" * 30)
        rc, _, err = self.run_main("card", "--", path)
        self.assertEqual(rc, 1)
        self.assertIn("isn't something to print", err)


class Print(Base):
    def test_prints_on_the_card_printer(self):
        path = self.file("a.txt")
        rc, out, _ = self.run_main("print", "--copies", "2", "--duplex", "long", "--", path,
                                   card={"File": "a.txt", "Printer": f"{LABEL} · Toner low"})
        self.assertEqual(rc, 0)
        self.assertEqual((out["job"], out["printer"], out["printer_label"]), (42, HP, LABEL))
        call = self.fake.calls("lp")[-1]
        self.assertEqual(call[:2], ["-d", HP])
        self.assertIn("sides=two-sided-long-edge", call)
        self.assertEqual(call[-1], os.path.realpath(path))

    def test_refuses_when_the_printer_changed(self):
        rc, _, err = self.run_main("print", "--", self.file("a.txt"), card={"Printer": "Brother HL-L2350DW"})
        self.assertEqual(rc, 1)
        self.assertIn("Nothing was printed", err)
        self.assertEqual(self.fake.calls("lp"), [])

    def test_outside_the_folders_prints_nothing(self):
        rc, _, _ = self.run_main("print", "--", self.file("private.txt"), card={"Printer": LABEL})
        self.assertEqual(rc, 1)
        self.assertEqual(self.fake.calls("lp"), [])


class Cancel(Base):
    def setUp(self):
        super().setUp()
        self.fake.answer("ipptool", [
            {"group-tag": "operation-attributes-tag"},
            {"group-tag": "job-attributes-tag", "job-id": 42, "job-name": "a.pdf", "job-state": 3,
             "job-state-reasons": "none", "job-printer-uri": f"ipp://localhost/printers/{HP}"},
        ], when=["jobs.test"])

    def test_card_names_the_job(self):
        rc, rows, _ = self.run_main("cancel-card", "42")
        self.assertEqual(rc, 0)
        self.assertEqual(rows, {"Job": "a.pdf", "Printer": LABEL, "State": "pending"})

    def test_cancels_only_a_job_there(self):
        rc, out, _ = self.run_main("cancel", "42")
        self.assertEqual((rc, out), (0, {"canceled": [42]}))
        self.assertEqual(self.fake.calls("cancel"), [["42"]])
        rc, _, err = self.run_main("cancel", "7")
        self.assertEqual(rc, 1)
        self.assertIn("No job 7", err)


class Listing(Base):
    def test_printers_and_jobs(self):
        self.fake.answer("ipptool", [{"group-tag": "operation-attributes-tag"}], when=["jobs.test"])
        rc, out, _ = self.run_main("list")
        self.assertEqual(rc, 0)
        self.assertEqual([p["label"] for p in out["printers"]], [LABEL, "Brother HL-L2350DW"])
        self.assertTrue(out["printers"][0]["default"])
        self.assertEqual(out["jobs"], [])


class Spec(unittest.TestCase):
    """tools/printing.json as the server reads it: printing always asks, and its path keeps Apps and files' folders."""
    def test_classes(self):
        import registry
        with open(os.path.join(HERE, "tools", "printing.json")) as f:
            tools = {t["name"]: t for t in json.load(f)["tools"]}
        self.assertEqual({n: t["class"] for n, t in tools.items()},
                         {"printers_list": "read", "print_file": "act", "printers_cancel": "act"})
        self.assertIn("apps-files", tools["print_file"]["options_from"])
        for t in tools.values():
            self.assertIsNone(registry.problem(t, None), t["name"])   # the core's: plugin None


if __name__ == "__main__":
    unittest.main()
