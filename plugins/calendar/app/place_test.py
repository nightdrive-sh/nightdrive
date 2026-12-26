#!/usr/bin/env python3
"""Calendar's place over a crash, a restart and the user's close (CalendarKeep.qml, #5906; kit/placeapp.py runs it): the
agenda of a calendar scrolled to an event that is open, a week at its hour, and a search's result. The calendar command
is a stand-in with events of its own."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

CALENDAR = """#!%s
import datetime, json, os, sys, time
a = sys.argv[1:]
gone = os.path.exists(os.path.expanduser("~/gone"))
if a[0] == "calendars":
    while os.path.exists(os.path.expanduser("~/hold")):
        time.sleep(0.05)
    if os.path.exists(os.path.expanduser("~/broken")):
        sys.exit(1)
    print(json.dumps({"calendars": [{"id": i, "name": i.title(), "color": "#fff", "read_only": False, "events": 0} for i in ("home", "work")]}))
elif a[0] == "events":
    if os.path.exists(os.path.expanduser("~/slow")):
        time.sleep(6)
    first, last = map(datetime.date.fromisoformat, a[-2:])
    out = []
    if "--search" in a:
        first, last = datetime.date.today(), datetime.date.today() + datetime.timedelta(60)
    for n in range((last - first).days):
        d = first + datetime.timedelta(n)
        for c in ("home", "work"):
            for hour in ("09", "15"):
                uid = f"{c}-{d}-{hour}"
                if not (gone and c == "work" and hour == "15" and d.day == 20):
                    out.append({"uid": uid, "calendar": c, "calendar_name": c.title(), "title": uid, "start": f"{d}T{hour}:00", "end": f"{d}T{hour}:30",
                                "all_day": False, "location": "", "notes": "", "color": "#fff", "recurring": False})
    print(json.dumps({"from": a[-2], "to": a[-1], "events": out}))
else:
    print("{}")
"""


class Data(placeapp.Base):
    name = "calendar"
    go = ""

    @property
    def fields(self):
        return """
            function read(): string {
                const l = keep.list, w = win.view === "week" ? weekHours : win.view === "day" ? dayHours : null
                return JSON.stringify({ ready: win.loaded && win.eventsRange !== "" && win.eventsRange === win.range, view: win.view, day: win.day, today: win.today,
                    source: win.sources[win.source].id, open: eventPanel.shown ? eventPanel.event.uid : "", at: l.currentEvent ? l.currentEvent.uid : "",
                    top: l.count ? l.indexAt(60, l.contentY + 3) : -1, hour: w ? Math.round(w.topHour * 10) / 10 : -1,
                    searching: win.searching, query: searchView.text, found: searchView.shown, inField: searchView.inField, said: toast.text,
                    loaded: win.loaded, writing: editor.shown ? editor.form.texts.slice(0, 2).join("|") : "", wanted: editor.showDay("2027-05-05") }) }
            function go(): void { """ + self.go + """ }
            function next(): void { """ + self.then + """ }
            function shut(): void { win.closed() }"""
    then = ""

    def make(self):
        top = self.plugin("calendar")
        (top / "bin").unlink()
        (top / "bin").mkdir()
        (top / "bin/calendar").write_text(CALENDAR % sys.executable)
        (top / "bin/calendar").chmod(0o755)
        self.probe()

    def rest(self, now):
        return (now["view"], now["day"], now["source"], now["open"], now["searching"]) == ("month", now["today"], "work", "", False)


class Agenda(Data, placeapp.Case):
    """The agenda from a day on, one calendar's, scrolled, its event's panel open"""
    go = 'win.pickSource(2); win.setView("agenda"); win.pickDay("2027-03-10")'
    then = "agenda.move(21); agenda.contentY += 60; win.openEvent(agenda.currentEvent)"

    def there(self, now):
        return now.get("ready") and (now["view"], now["day"], now["source"]) == ("agenda", "2027-03-10", "work")

    def went(self):
        super().went()
        self.ipc("next")
        now = self.still()
        self.assertEqual((now["open"], now["at"]), ("work-2027-03-20-15",) * 2)
        self.assertGreater(now["top"], 5)
        return now

    def test_an_event_gone_leaves_the_agenda(self):
        was = self.went()
        self.restart()
        (self.root / "home/gone").touch()
        self.start()
        now = self.still()
        self.assertEqual((now["view"], now["day"], now["open"], now["top"]), ("agenda", was["day"], "", was["top"]))
        self.assertEqual(now["at"], "work-2027-03-21-09", "the one in its place")

    def test_a_slow_start_keeps_the_calendar(self):
        """A read slower than the wait for it (4 s)"""
        self.went()
        self.restart()
        (self.root / "home/slow").touch()
        self.start()
        self.still(1.5)
        now = self.read()
        self.assertEqual((now["view"], now["source"]), ("agenda", "work"))
        self.assertEqual(self.kept()["rest"], {"source": "work"})

    def asked(self, now):
        """The new event asked for is being written on its day, the last time's event not open over it"""
        self.assertEqual((now["day"], now["source"], now["open"], now["writing"], now["said"]),
                         ("2027-05-05", "work", "", "|" + now["wanted"], ""), self.log())

    def ask_before_the_calendars(self):
        """`calendar new DAY` as a slow machine's start has it: heard before the calendars are read (#6040)"""
        self.went()
        self.restart()
        hold = self.root / "home/hold"
        hold.touch()
        self.launch()
        self.assertTrue(until(self.read), self.log())
        self.ipc("newEvent", "2027-05-05", target="calendar")
        now = self.still()
        self.assertEqual((now["loaded"], now["day"], now["writing"], now["said"]), (False, "2027-05-05", "", ""), self.log())
        return hold

    def test_asked_for_before_the_calendars_are_read(self):
        self.ask_before_the_calendars().unlink()
        self.assertTrue(until(lambda: self.read().get("writing")), self.log())
        self.asked(self.still())

    def test_asked_for_once_the_place_is_back(self):
        was = self.went()
        self.restart()
        self.back(was)
        self.ipc("newEvent", "2027-05-05", target="calendar")
        self.asked(self.still())

    def test_asked_for_something_else_meanwhile(self):
        hold = self.ask_before_the_calendars()
        self.ipc("showDay", "2027-06-01", target="calendar")
        hold.unlink()
        self.assertTrue(until(lambda: self.read().get("ready")), self.log())
        now = self.still()
        self.assertEqual((now["day"], now["writing"]), ("2027-06-01", ""))

    def test_asked_for_and_the_calendars_not_read(self):
        """Said as it is, not that no calendar takes new events"""
        hold = self.ask_before_the_calendars()
        (self.root / "home/broken").touch()
        hold.unlink()
        self.assertTrue(until(lambda: "couldn't be read" in self.read().get("said", "")), self.log())
        self.assertEqual(self.read()["writing"], "")


class Week(Data, placeapp.Round):
    """A week at another hour than the morning, an event of another day than the picked one open"""
    go = 'win.pickSource(2); win.setView("week"); win.pickDay("2027-03-10")'
    then = 'weekHours.resume(3.5); weekHours.resumed(); win.openEvent(win.byDay["2027-03-12"][0])'

    def there(self, now):
        return now.get("ready") and (now["view"], now["day"], now["source"]) == ("week", "2027-03-10", "work")

    def went(self):
        super().went()
        self.ipc("next")
        now = self.still()
        self.assertEqual((now["open"], now["hour"]), ("work-2027-03-12-09", 3.5))
        return now


class Search(Data, placeapp.Round):
    go = 'win.pickSource(2); win.openSearch("work")'
    then = "searchView.focusList(); searchView.list.move(30)"

    def there(self, now):
        return now.get("searching") and now["found"] == 120 and now["source"] == "work"

    def went(self):
        super().went()
        self.ipc("next")
        now = self.still()
        self.assertGreater(now["top"], 10)
        self.assertFalse(now["inField"])
        return now


class Today(Data, placeapp.Base):
    def test_a_day_that_was_today_is_the_new_one(self):
        self.start()
        self.still()
        self.restart()
        text = self.file.read_text()
        self.assertIn('"today":true', text)
        self.file.write_text(text.replace(self.kept()["place"]["day"], "2027-01-01"))
        self.start()
        now = self.still()
        self.assertEqual(now["day"], now["today"])


class TodayEvent(Data, placeapp.Base):
    go = 'win.setView("day"); win.openEvent(win.byDay[win.today][0])'

    def test_yesterdays_event_over_the_new_today(self):
        """It isn't looked for in today's, which would say in red that it is gone"""
        self.start()
        self.still()
        self.ipc("go")
        self.assertTrue(until(lambda: self.read()["open"]), self.log())
        self.restart()
        text = self.file.read_text()
        self.file.write_text(text.replace(self.kept()["place"]["day"], "2027-01-01"))
        self.start()
        now = self.still()
        self.assertEqual((now["day"], now["open"], now["said"]), (now["today"], "", ""))


if __name__ == "__main__":
    unittest.main()
