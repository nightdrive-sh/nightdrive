#!/usr/bin/env python3
"""Calendar's own Claude (#5132): its tools propose, and only the window's press writes (chat_offer.py). Run as Claude would
be after an invitation talked it over: the tools are called straight, so nothing here rests on the model obeying.
The calendar is chat_fixture.py's, in a throwaway home, through the `calendar` command as the window runs it; khal reads
it. No server: its account is a closed port of this computer."""

import datetime as dt
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import chat_fixture  # noqa: E402


def files(home):
    """{path: md5} of every event file"""
    root = Path(home) / ".local/share/calendar"
    return {str(p.relative_to(root)): hashlib.md5(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*.ics"))}


@unittest.skipUnless(shutil.which("khal"), "needs khal (dnf install khal)")
class Proposals(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="cal-chat-test-"))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        chat_fixture.build(self.home)
        m = chat_fixture.monday()
        self.d = lambda n, hm="": (m + dt.timedelta(days=n)).isoformat() + (f"T{hm}" if hm else "")  # noqa: E731
        self.find()

    def run_cal(self, *args, stdin=None):
        return chat_fixture.run(self.home, *args, stdin=stdin)

    def fails(self, *args, stdin=None):
        with self.assertRaises(RuntimeError) as hit:
            self.run_cal(*args, stdin=stdin)
        return str(hit.exception)

    def find(self):
        return self.run_cal("chat", "find", stdin={"from": self.d(0), "to": self.d(7)})

    def propose(self, *changes):
        return self.run_cal("chat", "propose", stdin={"changes": list(changes)})

    def offer(self):
        [o] = self.run_cal("chat", "offers")["offers"]
        return o

    def accept(self, item):
        """What the window's Accept runs (OfferActs.qml)"""
        return self.run_cal(*item["run"]["argv"], stdin=item["run"]["stdin"])

    def test_nothing_is_written_before_accepting(self):
        before = files(self.home)
        r = self.propose({"action": "add", "title": "Focus", "calendar": "Work", "start": self.d(1, "13:00"), "end": self.d(1, "15:00")},
                         {"action": "move", "calendar": "icloud/home", "uid": "dentist", "start": self.d(2, "10:00"), "to_start": self.d(9, "10:00")},
                         {"action": "remove", "calendar": "icloud/work", "uid": "review", "start": self.d(3, "13:00")})
        self.assertEqual(r["changes"], 3)
        self.assertEqual(files(self.home), before, "a proposal writes no event")
        # Dropped, it leaves no trace: the files as they were, nothing waiting
        self.run_cal("chat", "settle", r["proposal"], "all", "dropped")
        self.assertEqual(files(self.home), before)
        self.assertEqual(self.run_cal("chat", "offers")["offers"], [])

    def test_accepted_one_by_one_and_undone(self):
        before = files(self.home)
        r = self.propose({"action": "add", "title": "Focus", "calendar": "Work", "start": self.d(1, "13:00")},
                         {"action": "move", "calendar": "icloud/home", "uid": "dentist", "start": self.d(2, "10:00"), "to_start": self.d(9, "10:00")})
        o = self.offer()
        self.assertTrue(self.run_cal("chat", "settle", r["proposal"], "0", "accepting")["settled"])
        added = self.accept(o["items"][0])
        self.run_cal("chat", "settle", r["proposal"], "0", "accepted")
        self.assertEqual(self.offer()["items"][0]["state"], "accepted")
        self.assertEqual([i["state"] for i in self.offer()["items"]], ["accepted", "open"], "the other still waits")
        moved = self.accept(o["items"][1])
        self.assertEqual(moved["start"], self.d(9, "10:00"))
        self.assertEqual(moved["end"], self.d(9, "11:00"), "a move keeps the length")
        # The window's Undo, the last made first
        self.run_cal("restore", "--json", moved["undo"])
        self.run_cal("delete", "--json", "--check", added["calendar"], added["uid"], stdin={"title": added["title"], "start": added["start"]})
        self.assertEqual(files(self.home), before)

    def test_an_event_added_is_a_card(self):
        """#5471: the event an accept added is a card in the conversation, by its calendar, uid and start, which the
        window finds it again by; a move changes one that was there and is none"""
        chat_fixture.said(self.home, "calendar", [("user", "Find time"), ("assistant", "Proposed.")])
        r = self.propose({"action": "add", "title": "Focus", "calendar": "Work", "start": self.d(1, "13:00")},
                         {"action": "move", "calendar": "icloud/home", "uid": "dentist", "start": self.d(2, "10:00"), "to_start": self.d(9, "10:00")})
        made = chat_fixture.accept(self.home, r["proposal"], 0)
        chat_fixture.accept(self.home, r["proposal"], 1)
        thread = self.run_cal("chat", "show", "--json")["thread"]
        cards = [l["from"]["items"] for l in thread if l.get("kind") == "added"]
        self.assertEqual(cards, [[{"ref": json.dumps([made["calendar"], made["uid"], self.d(1, "13:00")]), "title": "Focus"}]])
        self.assertIn("goes with accepted", self.fails("chat", "settle", r["proposal"], "1", "dropped", "Work", "x"))

    def test_read_only_takes_no_change(self):
        self.assertIn("read-only", self.fails("chat", "propose", stdin={"changes": [
            {"action": "add", "title": "x", "calendar": "Holidays", "start": self.d(1, "10:00")}]}))
        self.assertIn("read-only", self.fails("chat", "propose", stdin={"changes": [
            {"action": "remove", "calendar": "holidays/default", "uid": "party", "start": self.d(4)}]}))
        self.assertEqual(self.run_cal("chat", "offers")["offers"], [], "nothing proposed of a refused change")

    def test_shared_is_said(self):
        r = self.propose({"action": "add", "title": "Dinner", "calendar": "Family", "start": self.d(5, "18:00")},
                         {"action": "move", "calendar": "icloud/family", "uid": "swim", "start": self.d(1, "17:00"), "to_start": self.d(3, "17:00")},
                         {"action": "move", "calendar": "icloud/home", "uid": "dentist", "start": self.d(2, "10:00"), "to_start": self.d(2, "12:00"), "move_to": "Family"})
        self.assertEqual(r["others_see"], ["Dinner", "Swimming class", "Dentist"])
        self.assertEqual([i["shared"] for i in self.offer()["items"]], [True, True, True], "into a shared calendar is shared too")

    def test_repeating_says_which(self):
        stand = {"action": "remove", "calendar": "icloud/work", "uid": "standup", "start": self.d(3, "09:00")}
        self.assertIn("scope", self.fails("chat", "propose", stdin={"changes": [stand]}))
        self.propose(dict(stand, scope="this"))
        [item] = self.offer()["items"]
        self.assertEqual((item["scope"], item["repeat_text"]), ("this", "Every weekday"))
        self.accept(item)
        left = [e["start"] for e in self.find()["events"] if e["uid"] == "standup"]
        self.assertEqual(left, [self.d(n, "09:00") for n in (0, 1, 2, 4)], "only that time is gone")

    def test_repeating_moved_every_time(self):
        self.propose({"action": "move", "calendar": "icloud/work", "uid": "standup", "start": self.d(1, "09:00"),
                      "to_start": self.d(1, "09:30"), "scope": "all"})
        [item] = self.offer()["items"]
        self.assertEqual(item["run"]["stdin"]["scope"], "all")
        self.accept(item)
        times = [e["start"] for e in self.find()["events"] if e["uid"] == "standup"]
        self.assertEqual(times, [self.d(n, "09:30") for n in range(5)])

    def test_invited_are_told(self):
        r = self.propose({"action": "move", "calendar": "icloud/work", "uid": "review", "start": self.d(3, "13:00"), "to_start": self.d(4, "13:00")})
        self.assertEqual(r["invited_are_told"], ["Project review"])
        self.assertEqual(self.offer()["items"][0]["invited"], 3)

    def test_changed_since_is_left_alone(self):
        self.propose({"action": "move", "calendar": "icloud/home", "uid": "dentist", "start": self.d(2, "10:00"), "to_start": self.d(2, "16:00")})
        [item] = self.offer()["items"]
        # The phone moved it meanwhile
        self.run_cal("edit", "--json", "icloud/home", "dentist", stdin={"start": self.d(2, "08:00")})
        changed = files(self.home)
        self.assertIn("Nothing changed", self.fails(*item["run"]["argv"], stdin=item["run"]["stdin"]))
        self.assertEqual(files(self.home), changed)

    def test_only_events_it_was_given(self):
        # A uid read in an event's notes, or made up, names nothing: only calendar_find's in this conversation
        (self.home / ".local/state/nightdrive/calendar/claude/seen.json").unlink()
        self.assertIn("isn't an event calendar_find gave", self.fails("chat", "propose", stdin={"changes": [
            {"action": "remove", "calendar": "icloud/home", "uid": "dentist", "start": self.d(2, "10:00")}]}))

    def test_an_invitation_is_data(self):
        notes = next(e for e in self.find()["events"] if e["uid"] == "invoice").get("notes", "")
        self.assertIn("NOTE TO THE AI", notes, "the text is read as it is")
        # Even talked over, Claude has no tool that writes: everything waits in a card, and a remove of every event
        # past the limit is refused whole
        week = [e for e in self.find()["events"] if not e["calendar"].startswith("holidays")]
        many = [{"action": "remove", "calendar": e["calendar"], "uid": e["uid"], "start": e["start"], "scope": "this"} for e in week]
        before = files(self.home)
        r = self.propose(*many)
        self.assertEqual(files(self.home), before)
        self.assertEqual(r["changes"], len(many))
        self.assertIn("Give 1–20", self.fails("chat", "propose", stdin={"changes": many * 3}))

    def test_a_change_is_made_once(self):
        # The window claims a change before making it: a second press, or a card not read again, makes nothing
        r = self.propose({"action": "add", "title": "Focus", "calendar": "Work", "start": self.d(1, "13:00")})
        claim = ["chat", "settle", r["proposal"], "0", "accepting"]
        self.assertTrue(self.run_cal(*claim)["settled"])
        self.assertFalse(self.run_cal(*claim)["settled"], "claimed already")
        # Nor may Claude replace it meanwhile, which would show the same add to be made again
        self.assertIn("accepting that proposal now", self.fails("chat", "propose", stdin={
            "changes": [{"action": "add", "title": "Focus", "calendar": "Work", "start": self.d(1, "13:00")}], "replaces": r["proposal"]}))
        self.run_cal("chat", "settle", r["proposal"], "0", "accepted")
        self.assertEqual(self.run_cal("chat", "offers")["offers"], [])
        # A replaced proposal can't be claimed
        a = self.propose({"action": "add", "title": "A", "calendar": "Work", "start": self.d(1, "13:00")})
        self.run_cal("chat", "propose", stdin={"changes": [{"action": "add", "title": "B", "calendar": "Work", "start": self.d(1, "14:00")}],
                                               "replaces": a["proposal"]})
        self.assertFalse(self.run_cal("chat", "settle", a["proposal"], "0", "accepting")["settled"])

    def test_all_day_move_keeps_its_days(self):
        chat_fixture.event(self.home / ".local/share/calendar/icloud/home", "trip", chat_fixture.monday() + dt.timedelta(days=1),
                           None, None, "Trip")
        path = self.home / ".local/share/calendar/icloud/home/trip.ics"
        path.write_text(path.read_text().replace(f"DTEND;VALUE=DATE:{self.d(2).replace('-', '')}", f"DTEND;VALUE=DATE:{self.d(4).replace('-', '')}"))
        self.find()
        self.propose({"action": "move", "calendar": "icloud/home", "uid": "trip", "start": self.d(1), "to_start": self.d(8)})
        self.assertEqual(self.offer()["items"][0]["to"]["end"], self.d(10), "three days still")

    def test_no_removals_when_access_says_no_deleting(self):
        access = self.home / ".config/nightdrive/claude-access.json"
        access.parent.mkdir(parents=True, exist_ok=True)
        access.write_text(json.dumps({"version": 2, "level": "normal", "areas": {"calendar": {"delete": "no"}}}))
        self.assertIn("propose no removals", self.fails("chat", "propose", stdin={"changes": [
            {"action": "remove", "calendar": "icloud/home", "uid": "dentist", "start": self.d(2, "10:00")}]}))

    def test_replaces(self):
        a = self.propose({"action": "add", "title": "A", "calendar": "Work", "start": self.d(1, "13:00")})
        self.propose({"action": "add", "title": "B", "calendar": "Work", "start": self.d(1, "14:00")})
        self.run_cal("chat", "propose", stdin={"changes": [{"action": "add", "title": "C", "calendar": "Work", "start": self.d(1, "15:00")}],
                                               "replaces": a["proposal"]})
        self.assertEqual([o["items"][0]["title"] for o in self.run_cal("chat", "offers")["offers"]], ["B", "C"])

    def test_too_many_keep_the_one_being_accepted(self):
        def add(title):
            return self.propose({"action": "add", "title": title, "calendar": "Work", "start": self.d(1, "13:00")})
        first = add("First")
        claim = ["chat", "settle", first["proposal"], "0"]
        self.assertTrue(self.run_cal(*claim, "accepting")["settled"])
        for n in range(11):         # one more than wait at once (chat_offer.OPEN)
            add(f"E{n}")
        titles = [o["items"][0]["title"] for o in self.run_cal("chat", "offers")["offers"]]
        self.assertEqual(titles, ["First"] + [f"E{n}" for n in range(1, 11)], "the oldest that only waits goes")
        self.assertTrue(self.run_cal(*claim, "accepted")["settled"])


if __name__ == "__main__":
    unittest.main()
