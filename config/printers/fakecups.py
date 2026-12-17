"""Fake CUPS commands for the tests (cups_test.py, send_test.py): CUPS isn't in CI's container nor in the sandbox.

Each fake (lpstat, ipptool, lp, cancel, lpoptions, soffice) is a small script on PATH that logs its arguments and
answers by the first rule whose words are all in its command line. A test sets the rules with answer() and reads the
calls with calls()."""
import json
import os
import shutil
import stat
import sys
import tempfile
from unittest import mock

import urf

COMMANDS = ("lpstat", "ipptool", "lp", "cancel", "lpoptions", "soffice", "magick")

# The fake itself: rules from $FAKECUPS/rules.json, one JSON line per call in $FAKECUPS/calls.jsonl. A rule's
# "touch" makes a file (LibreOffice's PDF: the path after --outdir, named for the last argument; "last": the last
# argument itself, ImageMagick's PNG).
FAKE = r'''#!PYTHON
import json, os, sys
d = os.environ["FAKECUPS"]
name, argv = os.path.basename(sys.argv[0]), sys.argv[1:]
with open(os.path.join(d, "calls.jsonl"), "a") as f:
    f.write(json.dumps([name] + argv) + "\n")
rules = json.load(open(os.path.join(d, "rules.json"))).get(name, [])
line = " ".join(argv)
for r in rules:
    if all(w in line for w in r.get("when", [])):
        if r.get("touch") == "last":
            open(argv[-1], "w").write("PNG")
        elif r.get("touch"):
            out = argv[argv.index("--outdir") + 1]
            open(os.path.join(out, os.path.splitext(os.path.basename(argv[-1]))[0] + ".pdf"), "w").write("%PDF")
        sys.stdout.write(r.get("out", ""))
        sys.stderr.write(r.get("err", ""))
        sys.exit(r.get("rc", 0))
sys.exit(0)
'''

# A driverless HP as `lpstat -l -e` lists it and ipptool -j answers for it (from a LaserJet M209dw, trimmed)
HP = "HP_LaserJet_M209dw_545CDE"
HP_URI = "ipps://HP%20LaserJet%20M209dw%20(545CDE)._ipps._tcp.local/"
HP_UUID = "38ab34da-e4b1-4b3e-a19b-944a0e0e2e5d"
HP_IPP = [
    {"group-tag": "operation-attributes-tag", "attributes-charset": "utf-8"},
    {"group-tag": "printer-attributes-tag", "printer-info": "HP LaserJet M209dw",
     "printer-make-and-model": "HP LaserJet M207-M212", "printer-state": 3,
     "printer-state-reasons": "toner-low-warning", "printer-state-message": "", "printer-is-accepting-jobs": True,
     "color-supported": False, "printer-uuid": "urn:uuid:" + HP_UUID, "marker-names": "Black Cartridge HP W1350A",
     "marker-colors": "#000000", "marker-types": "toner", "marker-low-levels": 10, "marker-levels": 0,
     "sides-supported": ["one-sided", "two-sided-short-edge", "two-sided-long-edge"],
     "printer-dns-sd-name": "HP LaserJet M209dw (545CDE)"},
]
# ipptool -j's Get-Jobs answer for three jobs as CUPS 2.4.19 writes it (a stopped queue: one held, two waiting): no
# separator between the jobs, so not valid JSON (cups.parse_ipptool_json, #3697). Text, as ipptool prints it.
JOBS_IPP_RAW = """[
    {
        "group-tag": "operation-attributes-tag",
        "attributes-charset": "utf-8",
        "attributes-natural-language": "en"
    },
    {
        "group-tag": "job-attributes-tag",
        "job-printer-uri": "ipp://localhost/printers/%(hp)s",
        "job-originating-user-name": "jari",
        "job-name": "a.pdf",
        "time-at-completed": null,
        "time-at-creation": 1795702699,
        "job-id": 1,
        "job-state": 3,
        "job-state-reasons": "none",
        "job-impressions-completed": 0
        "job-printer-uri": "ipp://localhost/printers/%(hp)s",
        "job-originating-user-name": "jari",
        "job-name": "b.pdf",
        "time-at-completed": null,
        "time-at-creation": 1795702699,
        "job-id": 2,
        "job-state": 4,
        "job-state-reasons": "job-hold-until-specified",
        "job-impressions-completed": 0
        "job-printer-uri": "ipp://localhost/printers/%(hp)s",
        "job-originating-user-name": "jari",
        "job-name": "c.pdf",
        "time-at-completed": null,
        "time-at-creation": 1795702737,
        "job-id": 3,
        "job-state": 3,
        "job-state-reasons": "none",
        "job-impressions-completed": 0
    }
]
""" % {"hp": HP}
BROTHER = "Brother_HL_L2350DW"
BROTHER_URI = "ipp://Brother%20HL-L2350DW._ipp._tcp.local/"


class Fake:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="fakecups-")
        self.bin = os.path.join(self.dir, "bin")
        os.mkdir(self.bin)
        for name in COMMANDS:
            path = os.path.join(self.bin, name)
            with open(path, "w") as f:
                f.write(FAKE.replace("PYTHON", sys.executable))
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        self.rules = {}
        self.old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = self.bin + os.pathsep + self.old_path
        os.environ["FAKECUPS"] = self.dir
        self.save()
        # The queues' PPDs come from CUPS over HTTP (urf.py), not a command: none, so this machine's CUPS doesn't
        # decide for the fake's printers, which are asked over IPP as temporary queues
        self.ppd = mock.patch.object(urf, "queue_ppd", return_value=None)
        self.ppd.start()

    def save(self):
        with open(os.path.join(self.dir, "rules.json"), "w") as f:
            json.dump(self.rules, f)

    def answer(self, command, out="", when=(), rc=0, err="", touch=False):
        """command answers out (a str, or JSON for anything else) when all of when are in its arguments. Rules
        added later come first, so a test can override the defaults of setUp."""
        text = out if isinstance(out, str) else json.dumps(out)
        self.rules.setdefault(command, []).insert(0, {"when": list(when), "out": text, "rc": rc, "err": err,
                                                     "touch": touch})
        self.save()

    def calls(self, command=None):
        try:
            with open(os.path.join(self.dir, "calls.jsonl")) as f:
                got = [json.loads(line) for line in f]
        except FileNotFoundError:
            return []
        return [c[1:] for c in got if c[0] == command] if command else got

    def network(self, *printers):
        """lpstat -l -e lists these (name, uri) pairs; the HP answers over IPP, any other doesn't."""
        self.answer("lpstat", "".join(f"{n} network none {u}\n" for n, u in printers), when=["-l", "-e"])
        self.answer("ipptool", "", when=["printer.test"], rc=1)
        self.answer("ipptool", HP_IPP, when=[HP_URI, "printer.test"])  # added last, so it comes first

    def close(self):
        self.ppd.stop()
        os.environ["PATH"] = self.old_path
        shutil.rmtree(self.dir, ignore_errors=True)
