"""dev_sun.py: the zone's coordinates, sunrise and sunset within minutes of an almanac, each sent once and never late."""
import datetime, os, sys, tempfile, time, unittest, zoneinfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dev_sun as S  # noqa: E402

TAB = "# comment\nFI\t+6010+02458\tEurope/Helsinki\nUS\t+404251-0740023\tAmerica/New_York\n"
UTC = datetime.timezone.utc


def utc(y, mo, d, h, mi):
    return datetime.datetime(y, mo, d, h, mi, tzinfo=UTC).timestamp()


class SunTest(unittest.TestCase):
    def setUp(self):
        fd, self.tab = tempfile.mkstemp()
        with os.fdopen(fd, "w") as f:
            f.write(TAB)

    def tearDown(self):
        os.remove(self.tab)

    def test_coords(self):
        lat, lon = S.coords("Europe/Helsinki", self.tab)
        self.assertAlmostEqual(lat, 60.1667, 3)
        self.assertAlmostEqual(lon, 24.9667, 3)
        lat, lon = S.coords("America/New_York", self.tab)
        self.assertAlmostEqual(lon, -74.0064, 3)
        self.assertIsNone(S.coords("Etc/UTC", self.tab))

    def test_helsinki_midsummer_and_midwinter(self):
        # Almanac: 21.6. rises 03:54, sets 22:50 local (UTC+3); 21.12. 09:24 and 15:13 (UTC+2)
        rise, set_ = S.sun_times(datetime.date(2026, 6, 21), 60.1667, 24.9667)
        self.assertLess(abs(rise - utc(2026, 6, 21, 0, 54)), 300)
        self.assertLess(abs(set_ - utc(2026, 6, 21, 19, 50)), 300)
        rise, set_ = S.sun_times(datetime.date(2026, 12, 21), 60.1667, 24.9667)
        self.assertLess(abs(rise - utc(2026, 12, 21, 7, 24)), 300)
        self.assertLess(abs(set_ - utc(2026, 12, 21, 13, 13)), 300)

    def test_polar_night(self):
        self.assertEqual(S.sun_times(datetime.date(2026, 12, 21), 78.2, 15.6), (None, None))   # Svalbard

    def test_sent_once_never_late(self):
        sent = []
        sun = S.Sun(lambda t, d, k="event": sent.append((t, d)), lambda: "Europe/Helsinki", self.tab)
        rise, _ = S.sun_times(datetime.date(2026, 12, 21), 60.1667, 24.9667)
        sun.tick(rise - 30)
        sun.tick(rise + 20)
        sun.tick(rise + 80)
        self.assertEqual([t for t, _ in sent], ["sun.rise"])
        self.assertEqual(sent[0][1]["zone"], "Europe/Helsinki")
        sent.clear()
        late = S.Sun(lambda t, d, k="event": sent.append(t), lambda: "Europe/Helsinki", self.tab)
        late.tick(rise + S.LATE_S + 5)          # woke long after: not told
        self.assertEqual(sent, [])

    def test_a_restart_doesnt_send_it_again(self):
        """#4690: a sensor started again within LATE_S of the sunset remembers it sent it (the file in the runtime
        dir); a broken file only forgets."""
        path = os.path.join(tempfile.mkdtemp(), S.SENT_FILE)
        sent = []
        _, set_ = S.sun_times(datetime.date(2026, 12, 21), 60.1667, 24.9667)
        S.Sun(lambda t, d, k="event": sent.append(t), lambda: "Europe/Helsinki", self.tab, path=path).tick(set_ + 30)
        S.Sun(lambda t, d, k="event": sent.append(t), lambda: "Europe/Helsinki", self.tab, path=path).tick(set_ + 90)
        self.assertEqual(sent, ["sun.set"])
        with open(path, "w") as f:
            f.write("{broken")
        S.Sun(lambda t, d, k="event": sent.append(t), lambda: "Europe/Helsinki", self.tab, path=path).tick(set_ + 120)
        self.assertEqual(sent, ["sun.set", "sun.set"])
        os.remove(path)
        os.rmdir(os.path.dirname(path))

    def test_zone_change_takes_the_new_zones_time(self):
        """Helsinki → New York: `at` is New York's time after the zone changes, though the process started in
        Helsinki's (tzset, #4687). TZ stands for /etc/localtime, which a running process reads only once."""
        old = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "Europe/Helsinki"
            time.tzset()
            zone, sent = ["Europe/Helsinki"], []
            sun = S.Sun(lambda t, d, k="event": sent.append(d), lambda: zone[0], self.tab)
            sun.tick(utc(2026, 12, 21, 3, 0))
            zone[0] = os.environ["TZ"] = "America/New_York"
            rise, _ = S.sun_times(datetime.date(2026, 12, 21), 40.7142, -74.0064)
            sun.tick(rise + 20)
            want = datetime.datetime.fromtimestamp(rise, zoneinfo.ZoneInfo("America/New_York")).strftime("%H:%M")
            self.assertEqual(sent, [{"at": want, "zone": "America/New_York"}])
        finally:
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()

    def test_zone_without_place(self):
        sent = []
        S.Sun(sent.append, lambda: "UTC", self.tab).tick(utc(2026, 12, 21, 7, 25))
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
