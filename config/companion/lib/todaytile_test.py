"""The home's Today tile's day (web/todaydata.js, #4286), run in node over the demo's events (calendarview_demo) at a
fixed time: today's events with the all-day ones first, the past and the one on, tomorrow's apart, the chip to the
next, the rows' words, the sheet's time, an answer from before midnight still giving the new day its events, and only
a web address as a Join link.

    .github/ci/check.py --test config/companion/lib/todaytile_test.py
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calendarview_demo  # noqa: E402

NODE = shutil.which("node")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

# argv[2] the page's folder, argv[3] the input: { answer, now: [y, m, d, h, mi] }; prints what the tile would show
PROG = r"""
import { readFileSync } from "node:fs";
const T = await import("file://" + process.argv[2] + "/todaydata.js");
const input = JSON.parse(readFileSync(process.argv[3], "utf8"));
const [y, m, d, h, mi] = input.now, now = new Date(y, m - 1, d, h, mi);
const r = T.day(input.answer, now);
const row = e => ({ title: e.title, time: T.rowTime(e), line: T.rowLine(e), past: e.past, on: e.on, join: T.joinUrl(e),
                    when: T.when(e) });
console.log(JSON.stringify({ day: r.day, today: r.today.map(row), tomorrow: r.tomorrow.map(row),
  chip: r.next ? T.until(r.next.startAt, now) : "", stale: T.stale(input.answer, now) }));
"""


@unittest.skipUnless(NODE, "needs node for the page's JavaScript")
class TodayTile(unittest.TestCase):
    NOW = dt.datetime(2026, 12, 3, 13, 20)

    def run_day(self, events, now, frm=None):
        answer = {"installed": True, "from": frm or now.date().isoformat(), "events": events}
        with tempfile.TemporaryDirectory() as tmp:
            prog, data = os.path.join(tmp, "p.mjs"), os.path.join(tmp, "in.json")
            with open(prog, "w") as f:
                f.write(PROG)
            with open(data, "w") as f:
                json.dump({"answer": answer, "now": [now.year, now.month, now.day, now.hour, now.minute]}, f)
            # TZ fixed and a 24 h locale, so the clock's words are known
            out = subprocess.run([NODE, prog, WEB, data], capture_output=True, text=True, check=True,
                                 env={"PATH": os.environ.get("PATH", ""), "TZ": "Europe/Helsinki", "LANG": "en_GB.UTF-8"})
        return json.loads(out.stdout)

    def demo(self):
        return calendarview_demo.made_up(self.NOW)

    def test_today_all_day_first_past_and_on(self):
        r = self.run_day(self.demo(), self.NOW)
        self.assertEqual([e["title"] for e in r["today"]],
                         ["Ada's birthday", "Stand-up", "Design review: Companion's Today", "Dentist", "Choir practice"])
        birthday, standup, review, dentist = r["today"][:4]
        self.assertEqual(birthday["time"], "All day")
        self.assertFalse(birthday["past"])
        self.assertTrue(standup["past"])
        self.assertTrue(review["on"])
        self.assertFalse(dentist["past"] or dentist["on"])
        self.assertEqual(dentist["line"], ["45 min", "Main Street 12"])
        self.assertEqual(r["chip"], "in 1 h 40 min")     # Dentist at 15:00

    def test_tomorrow_apart(self):
        r = self.run_day(self.demo(), self.NOW)
        self.assertEqual([e["title"] for e in r["tomorrow"]], ["Release day", "1:1 with Sam"])
        self.assertEqual(r["tomorrow"][1]["join"], "https://zoom.example.com/j/123")
        self.assertFalse(r["stale"])

    def test_sheet_time(self):
        r = self.run_day(self.demo(), self.NOW)
        self.assertEqual(r["today"][2]["when"], "Thu 3 · 13:00–14:00 (1 h)")
        self.assertEqual(r["today"][0]["when"], "Thu 3 · All day")

    def test_after_midnight_the_old_answer_gives_the_new_day(self):
        r = self.run_day(self.demo(), dt.datetime(2026, 12, 4, 0, 5), frm="2026-12-03")
        self.assertTrue(r["stale"])
        self.assertEqual(r["day"], "2026-12-04")
        self.assertEqual([e["title"] for e in r["today"]], ["Release day", "1:1 with Sam"])
        self.assertEqual(r["tomorrow"], [])
        self.assertEqual(r["chip"], "in 13 h 55 min")    # 1:1 with Sam at 14:00

    def test_spanning_events(self):
        events = [
            {"title": "Trip", "start": "2026-12-02", "end": "2026-12-04", "all_day": True, "location": "Oulu",
             "calendar_name": "Home", "color": "#ffffff", "meeting": None},
            {"title": "Night shift", "start": "2026-12-02T22:00", "end": "2026-12-03T06:00", "all_day": False,
             "location": "", "calendar_name": "Work", "color": "#000000", "meeting": None},
            {"title": "Yesterday's", "start": "2026-12-02T10:00", "end": "2026-12-02T11:00", "all_day": False,
             "location": "", "calendar_name": "Work", "color": "#000000", "meeting": None},
        ]
        r = self.run_day(events, self.NOW)
        self.assertEqual([e["title"] for e in r["today"]], ["Trip", "Night shift"])
        self.assertEqual(r["today"][0]["line"], ["until Fri 4", "Oulu"])
        self.assertTrue(r["today"][1]["past"])
        self.assertEqual(r["chip"], "")

    def test_only_a_web_address_joins(self):
        events = [{"title": t, "start": "2026-12-03T15:00", "end": "2026-12-03T16:00", "all_day": False, "location": "",
                   "calendar_name": "W", "color": "#000000", "meeting": {"url": u, "service": "X"}}
                  for t, u in [("a", "javascript:alert(1)"), ("b", "https://meet.example.com/x"), ("c", "")]]
        r = self.run_day(events, self.NOW)
        self.assertEqual([e["join"] for e in r["today"]], ["", "https://meet.example.com/x", ""])


if __name__ == "__main__":
    unittest.main()
