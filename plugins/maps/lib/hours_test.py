#!/usr/bin/env python3
"""hours.py (#5931): OpenStreetMap's opening hours read, whether a place is open at a moment, and what isn't guessed at."""
import sys
import unittest
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hours  # noqa: E402
import zone  # noqa: E402

MON = datetime(2026, 11, 2, 12, 0)      # a Monday


def at(raw, now):
    return hours.read(raw, "fi", 60.2, 24.9, now)["now"]


class Hours(unittest.TestCase):
    def test_open_and_until_when(self):
        shop = "Mo-Fr 08:00-21:00; Sa 08:00-18:00; Su 12:00-18:00"
        s = at(shop, MON)
        self.assertEqual((s["open"], s["time"], s["days"], s["changes"]), (True, "21:00", 0, 9 * 3600))
        s = at(shop, MON.replace(hour=21))
        self.assertEqual((s["open"], s["time"], s["days"]), (False, "08:00", 1), "closed at the very minute")
        s = at("Mo-Fr 08:00-16:00", datetime(2026, 11, 6, 17, 0))
        self.assertEqual((s["open"], s["time"], s["days"]), (False, "08:00", 3), "over the weekend")

    def test_over_midnight(self):
        bar = "Fr,Sa 18:00-02:00"
        s = at(bar, datetime(2026, 11, 7, 1, 30))       # the night of Friday
        self.assertEqual((s["open"], s["time"], s["days"]), (True, "02:00", 0))
        s = at(bar, datetime(2026, 11, 7, 23, 0))
        self.assertEqual((s["open"], s["time"], s["days"]), (True, "02:00", 1))
        self.assertFalse(at(bar, datetime(2026, 11, 8, 2, 0))["open"])
        self.assertTrue(at("Mo-Su 10:00-26:00", MON.replace(hour=1))["open"])

    def test_round_the_clock(self):
        self.assertEqual(at("24/7", MON)["always"], True)
        s = at("Mo-Fr 00:00-24:00", MON)
        self.assertEqual((s["open"], s["always"], s["time"], s["days"]), (True, False, "00:00", 5), "until Friday's end")

    def test_later_rules_replace_and_commas_add(self):
        week = lambda raw: {d["day"][:2]: d["spans"] for d in hours.read(raw, "fi", 0, 0, MON)["week"]}     # noqa: E731
        got = week("Mo-Su 09:00-17:00; We off; Mo-Fr 08:00-11:00, 12:00-16:00")
        self.assertEqual(got["Mo"], [["08:00", "11:00"], ["12:00", "16:00"]])
        self.assertEqual(got["Su"], [["09:00", "17:00"]])
        self.assertEqual(got["We"], [["08:00", "11:00"], ["12:00", "16:00"]])
        got = week("Mo-Fr 08:00-16:00, Sa 10:00-14:00, Mo 18:00-20:00")
        self.assertEqual(got["Mo"], [["08:00", "16:00"], ["18:00", "20:00"]])
        self.assertEqual((got["Sa"], got["Su"]), ([["10:00", "14:00"]], []))
        self.assertEqual(week("Mo-Fr 9:00-17:00; PH off")["Mo"], [["09:00", "17:00"]])

    def test_an_off_after_a_comma_closes(self):
        self.assertFalse(at("Mo-Su 09:00-18:00, Su off", datetime(2026, 11, 8, 13, 0))["open"])
        self.assertFalse(at("Mo-Su 09:00-18:00, Dec 25 off", datetime(2026, 12, 25, 13, 0))["open"])
        self.assertTrue(at("Mo-Su 09:00-18:00, Su off", datetime(2026, 11, 7, 13, 0))["open"])

    def test_a_week_away(self):
        s = at("Fr 10:00-12:00", datetime(2026, 11, 6, 13, 0))
        self.assertEqual((s["open"], s["time"], s["days"]), (False, "10:00", 7))

    def test_seasons(self):
        rules = hours.parse("Mo-Su 10:00-16:00; Jun-Aug Mo-Su 10:00-20:00; Dec 24-26 off; Dec 31-Jan 1 off")
        on = lambda m, d, y=2026: hours.on(rules, date(y, m, d))      # noqa: E731
        self.assertEqual(on(7, 1), [(600, 1200)])
        self.assertEqual(on(9, 1), [(600, 960)])
        self.assertEqual([on(12, 24), on(12, 26), on(12, 27), on(12, 31), on(1, 1), on(1, 2)], [[], [], [(600, 960)], [], [], [(600, 960)]])

    def test_what_is_beyond_us_is_given_as_written(self):
        for raw in ("sunrise-sunset", "Mo[1] 10:00-12:00", '"by appointment"', "Mo-Fr 10:00+", "2026 Mo 10:00-12:00",
                    "Mo-Fr 08:00-16:00 || \"call\"", "Mo-Fr 08:75-16:00", "easter off", "PH-Mo 10:00-12:00"):
            got = hours.read(raw, "fi", 60.2, 24.9, MON)
            self.assertEqual((got["raw"], got["now"], got["week"]), (raw, None, None), raw)
        self.assertIsNone(hours.read("  ", "fi", 60, 24))

    def test_holidays_are_said(self):
        self.assertTrue(all(map(hours.holiday, (date(2026, 12, 25), date(2026, 4, 3), date(2026, 4, 5), date(2027, 3, 29)))))
        self.assertFalse(any(map(hours.holiday, (date(2026, 4, 2), date(2026, 4, 7), date(2026, 11, 2)))))

    def test_the_places_own_time(self):
        if not zone.cities("us"):
            self.skipTest("no zone.tab")
        self.assertEqual(str(zone.of("fi", 65.0, 25.5)), "Europe/Helsinki")
        self.assertEqual(str(zone.of("us", 40.75, -73.99)), "America/New_York")
        self.assertEqual(str(zone.of("us", 41.88, -87.63)), "America/Chicago")
        self.assertIsNone(zone.of("us", 39.0, -101.5), "Kansas' edge, between two times")
        self.assertIsNone(zone.of("au", -28.643, 153.612), "Byron Bay: Brisbane is nearer, Sydney's time is kept")
        self.assertEqual(str(zone.of("es", 41.39, 2.17)), "Europe/Madrid")
        self.assertEqual(str(zone.of("au", -33.87, 151.2)), "Australia/Sydney")
        self.assertIsNone(zone.of("", 0, -30))
        self.assertIsNone(hours.read("Mo-Fr 08:00-16:00", "", 0, -30)["now"], "no time, no word on now")


if __name__ == "__main__":
    unittest.main()
