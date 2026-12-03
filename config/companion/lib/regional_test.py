"""Settings › Region's clock on the page (#4340): the server's `region` from locale.conf (Finland, the US, none, a
change read again, a broken script), and the page's region.js writing times with it in node under an en_US locale,
the Today tile's rows and sheet among them, so the browser's own way never shows.

    .github/ci/check.py --test config/companion/lib/regional_test.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import regional  # noqa: E402

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")


class Server(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        old = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "LC_TIME", "LANG")}
        self.addCleanup(lambda: [os.environ.__setitem__(k, v) if v is not None else os.environ.pop(k, None)
                                 for k, v in old.items()])
        os.environ["XDG_CONFIG_HOME"] = str(self.dir)
        os.environ.pop("LC_TIME", None)
        os.environ["LANG"] = "en_US.UTF-8"

    def conf(self, locale):
        path = self.dir / "locale.conf"
        path.write_text(f'LANG="en_US.UTF-8"\nLC_TIME="{locale}"\n')
        # a later mtime each write, so a change within the same tick is still seen as one
        self.tick = getattr(self, "tick", time.time_ns()) + 10**9
        os.utime(path, ns=(self.tick, self.tick))

    def test_finland(self):
        self.conf("fi_FI.UTF-8")
        self.assertEqual(regional.Region().state(), {"name": "Finland", "time": "H:mm"})

    def test_us(self):
        self.conf("en_US.UTF-8")
        self.assertEqual(regional.Region().state(), {"name": "United States", "time": "h:mm AP"})

    def test_none_is_iso(self):
        # no locale.conf and en_US in the session: Fedora's default says nothing of where they are (region's rule)
        self.assertEqual(regional.Region().state()["time"], "HH:mm")

    def test_change_read_again(self):
        r = regional.Region()
        self.conf("fi_FI.UTF-8")
        self.assertEqual(r.state()["time"], "H:mm")
        self.conf("en_US.UTF-8")
        self.assertEqual(r.state()["time"], "h:mm AP")

    def test_no_script(self):
        # a copy of Companion without the repo beside it: 24 h, as Regional's fallback
        self.assertEqual(regional.Region(script=self.dir / "nothing").state(), regional.ISO)


# argv[2] the page's folder, argv[3] the region's time pattern ("" for none); prints what the page writes
PROG = r"""
const R = await import("file://" + process.argv[2] + "/region.js");
const T = await import("file://" + process.argv[2] + "/todaydata.js");
R.setRegion(process.argv[3] ? { name: "x", time: process.argv[3] } : null);
const at = (h, m) => new Date(2026, 11, 3, h, m);
const e = { title: "Review", start: "2026-12-03T13:00", end: "2026-12-03T14:30" };
const day = T.day({ events: [e] }, at(12, 0));
console.log(JSON.stringify({ times: [at(0, 5), at(9, 30), at(12, 0), at(13, 0), at(23, 59)].map(R.clock),
  row: T.rowTime(day.today[0]), when: T.when(day.today[0]), hhmm: R.hhmm("07:45"), odd: R.hhmm("soon"),
  twelve: R.twelveHour() }));
"""


@unittest.skipUnless(NODE, "needs node for the page's JavaScript")
class Page(unittest.TestCase):
    def write(self, pattern):
        with tempfile.TemporaryDirectory() as tmp:
            prog = os.path.join(tmp, "p.mjs")
            with open(prog, "w") as f:
                f.write(PROG)
            # an en-US browser: what showed "01:00 PM" before
            out = subprocess.run([NODE, prog, WEB, pattern], capture_output=True, text=True, check=True,
                                 env={"PATH": os.environ.get("PATH", ""), "TZ": "Europe/Helsinki",
                                      "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"})
        return json.loads(out.stdout)

    def test_finland(self):
        r = self.write("H:mm")
        self.assertEqual(r["times"], ["0:05", "9:30", "12:00", "13:00", "23:59"])
        self.assertEqual(r["row"], "13:00")
        self.assertEqual(r["when"], "Thu 3 · 13:00–14:30 (1 h 30 min)")
        self.assertEqual(r["hhmm"], "7:45")
        self.assertFalse(r["twelve"])

    def test_us_no_leading_zero(self):
        r = self.write("h:mm AP")
        self.assertEqual(r["times"], ["12:05 AM", "9:30 AM", "12:00 PM", "1:00 PM", "11:59 PM"])
        self.assertEqual(r["row"], "1:00 PM")
        self.assertEqual(r["when"], "Thu 3 · 1:00 PM–2:30 PM (1 h 30 min)")
        self.assertEqual(r["hhmm"], "7:45 AM")
        self.assertTrue(r["twelve"])

    def test_none_is_iso(self):
        r = self.write("")
        self.assertEqual(r["times"], ["00:05", "09:30", "12:00", "13:00", "23:59"])
        self.assertEqual(r["odd"], "soon")


if __name__ == "__main__":
    unittest.main()
