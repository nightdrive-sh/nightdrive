#!/usr/bin/env python3
"""Maps' favourites (favourites.py, favstore.py, #5932) through their command, in a throwaway home: saved, changed, removed
and brought back; your Places among them; and two computers' edits of one put together."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
import favstore as store  # noqa: E402

CAFE = {"id": "N1", "name": "Café Å", "kind": "Café", "glyph": "coffee", "lat": 60.17, "lng": 24.94, "address": ["Street 1", "Testby"],
        "full": ["Street 1", "Testby"], "brief": "Street 1, Testby", "cc": "fi", "zoom": 16.5, "box": None}


class Home(unittest.TestCase):
    """A throwaway home and its command (favorder_test.py's too)"""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.folder = self.home / ".local/share/nightdrive/maps"
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name, "NIGHTDRIVE_PLACES_WIFI": ""}

    def run_it(self, *args, given=None):
        return subprocess.run([sys.executable, str(LIB / "favourites.py"), *args], env=self.env, capture_output=True, text=True, timeout=30,
                              input=None if given is None else json.dumps(given))

    def ask(self, *args, given=None):
        p = self.run_it(*args, given=given)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def refused(self, *args, given=None):
        p = self.run_it(*args, given=given)
        self.assertEqual(p.returncode, 1, p.stdout)
        return p.stderr.strip()

    def places(self, *rows):
        f = self.home / ".config/nightdrive/places.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"places": list(rows)}))


class Command(Home):
    def test_saved_changed_removed_and_back(self):
        f = self.ask("save", given={**CAFE, "details": {"phones": ["1"]}})["saved"]
        self.assertNotIn("details", f)
        file = self.folder / (f["key"] + ".json")
        self.assertEqual((file.stat().st_mode & 0o777, self.folder.stat().st_mode & 0o777), (0o600, 0o700))
        changed = self.ask("save", given={"key": f["key"], "name": " Morning \n coffee ", "note": "By the window"})
        self.assertEqual([(p["name"], p["note"], p["lat"], p["saved"]) for p in changed["all"]], [("Morning coffee", "By the window", 60.17, True)])
        gone = self.ask("remove", f["key"])
        self.assertEqual((gone["all"], file.exists()), ([], False))
        self.assertIn("removed", self.refused("save", given={"key": f["key"], "name": "Too late"}))
        self.assertEqual(self.ask("save", given=gone["removed"])["saved"]["created"], f["created"])

    def test_a_place_is_saved_once(self):
        self.ask("save", given=CAFE)
        self.assertEqual(len(self.ask("save", given={**CAFE, "name": "Again"})["all"]), 1)
        self.ask("save", given={"name": "A point", "lat": 60.1, "lng": 24.1})
        self.assertEqual(len(self.ask("save", given={"name": "The same", "lat": 60.1000001, "lng": 24.1})["all"]), 2)

    def test_a_kind_saved_in_older_words_is_told_in_todays(self):
        for n, kind in enumerate(("Place", "Place on the map", "Sight", "Café")):
            self.ask("save", given={"name": f"P{n}", "kind": kind, "lat": 60 + n, "lng": 24.1})
        self.assertEqual([p["kind"] for p in self.ask("list", "--json")], ["", "Dropped pin", "Attraction", "Café"])

    def test_a_change_leaves_what_came_meanwhile(self):
        f = self.ask("save", given=CAFE)["saved"]
        was = {k: f[k] for k in ("name", "note", "glyph")}
        self.ask("save", given={"key": f["key"], "note": "door code 1234"})      # as a sync would, under an open panel
        edit = {"key": f["key"], "was": was, "whole": f, "name": "Café Å", "note": "", "glyph": "star"}
        saved = self.ask("save", given=edit)["saved"]
        self.assertEqual((saved["note"], saved["glyph"]), ("door code 1234", "star"))
        self.assertEqual(self.ask("save", given={**edit, "note": "By the window"})["saved"]["note"], "door code 1234\n\nBy the window")
        self.assertEqual(self.ask("save", given={**CAFE, "name": "Anew", "note": ""})["saved"]["note"], "door code 1234\n\nBy the window")
        self.assertEqual(self.ask("save", given={"key": f["key"], "was": {"note": "door code 1234\n\nBy the window"}, "note": ""})["saved"]["note"], "")
        self.ask("remove", f["key"])
        self.assertEqual(self.ask("save", given=edit)["saved"]["glyph"], "star", "removed elsewhere: saved again as written")

    def test_a_long_note(self):
        self.assertEqual(len(self.ask("save", given={**CAFE, "note": "x" * 6000})["saved"]["note"]), 6000)
        self.assertIn("note is too long", self.refused("save", given={**CAFE, "note": "x" * 100001}))

    def test_what_isnt_a_place_is_refused(self):
        for bad in ([], {}, {"name": "x"}, {**CAFE, "name": " "}, {**CAFE, "lat": 91}, {**CAFE, "lng": "24"}, {**CAFE, "key": "../../x"},
                    {**CAFE, "glyph": "<b>"}, {**CAFE, "address": "Street"}, {**CAFE, "box": [1]}):
            self.refused("save", given=bad)
        self.refused("remove", "../places")
        self.assertEqual(self.ask("list", "--json"), [])

    def test_a_broken_file_hides_only_itself(self):
        self.ask("save", given=CAFE)
        (self.folder / ("0" * 16 + ".json")).write_text('{"name": "cut o')
        (self.folder / ("1" * 16 + ".json")).write_text(json.dumps({**CAFE, "key": "1" * 16, "created": store.now(), "updated": store.now(),
                                                                    "later": float("nan")}))
        self.assertEqual([p["name"] for p in self.ask("--json")], ["Café Å"])

    def test_places_are_among_them(self):
        self.places({"name": "home", "wifi": ["Net"], "centre": {"lat": 60.2, "lon": 24.9, "radius": 150}}, {"name": "library", "wifi": ["Lib"]})
        self.assertEqual([(p["name"], p["glyph"], p["saved"], p["place"]) for p in self.ask("--json")], [("Home", "house", False, "home")])
        self.ask("save", given={**CAFE, "name": "Home", "lat": 60.2005, "lng": 24.9})
        self.assertEqual([(p["name"], p["saved"], p["place"]) for p in self.ask("--json")], [("Home", True, "home")], "one place, not two")
        self.assertIn("Home  (Café, Street 1, Testby)  60.20050,24.90000", self.run_it().stdout)

    def test_one_made_a_place_and_undone(self):
        self.places({"name": "café å", "wifi": ["CafeNet"]}, {"name": "work", "wifi": [], "centre": {"lat": 1, "lon": 1, "radius": 150}})
        before = (self.home / ".config/nightdrive/places.json").read_text()
        f = self.ask("save", given=CAFE)["saved"]
        made = self.ask("place", f["key"])
        place = json.loads((self.home / ".config/nightdrive/places.json").read_text())["places"][0]
        self.assertEqual((place["wifi"], place["centre"]), (["CafeNet"], {"lat": 60.17, "lon": 24.94, "radius": 150}))
        self.assertEqual([p["place"] for p in made["all"] if p["saved"]], ["café å"])
        self.ask("unplace", made["name"], made["previous"])
        self.assertEqual(json.loads((self.home / ".config/nightdrive/places.json").read_text()), json.loads(before))
        self.ask("save", given={"key": f["key"], "name": "Work"})
        self.assertIn("already", self.refused("place", f["key"]), "a Place's own centre isn't moved")

    def test_watch_tells_each_change(self):
        p = subprocess.Popen([sys.executable, str(LIB / "favourites.py"), "watch"], env=self.env, stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)

        def names():        # the saved routes' line is savedroutes_test.py's
            told = json.loads(p.stdout.readline())
            return [f["name"] for f in told] if isinstance(told, list) else names()
        self.assertEqual(names(), [])
        f = self.ask("save", given=CAFE)["saved"]       # its folder is made only now
        self.assertEqual(names(), ["Café Å"])
        self.places({"name": "home", "wifi": [], "centre": {"lat": 60.2, "lon": 24.9, "radius": 150}})
        self.assertEqual(names(), ["Home", "Café Å"], "home comes first")
        self.ask("remove", f["key"])
        self.assertEqual(names(), ["Home"])
        kept = self.home / ".local/state/maps/favourites.json"
        end = time.monotonic() + 10
        while [f["name"] for f in json.loads(kept.read_text())] != ["Home"] and time.monotonic() < end:
            time.sleep(0.02)
        self.assertEqual([f["name"] for f in json.loads(kept.read_text())], ["Home"], "the window's next first frame")
        self.assertEqual(kept.stat().st_mode & 0o777, 0o600)


class Merge(unittest.TestCase):
    BASE = {**CAFE, "key": store.key_of(CAFE), "note": "", "created": "2026-12-25T10:00:00+00:00", "updated": "2026-12-25T10:00:00+00:00"}

    def edit(self, hour, **what):
        return {**self.BASE, "updated": f"2026-12-25T{hour}:00:00+00:00", **what}

    def both(self, a, b, base=BASE):
        out = store.merge(base, a, b)
        self.assertEqual(out, store.merge(base, b, a), "the same on either computer")
        self.assertTrue(store.valid(out))
        return out

    def test_each_sides_change_stays(self):
        m = self.both(self.edit(11, name="Morning coffee"), self.edit(12, glyph="star", note="Closed on Mondays"))
        self.assertEqual((m["name"], m["glyph"], m["note"], m["updated"][11:13]), ("Morning coffee", "star", "Closed on Mondays", "12"))

    def test_the_later_name_and_both_notes(self):
        m = self.both(self.edit(12, name="B", note="from b"), self.edit(11, name="A", note="from a"))
        self.assertEqual((m["name"], m["note"]), ("B", "from a\n\nfrom b"))
        self.assertEqual(self.both(m, self.edit(13, note="from a"))["note"], m["note"], "not once more")

    def test_a_note_emptied_and_a_field_of_a_newer_maps(self):
        base = {**self.BASE, "note": "old"}
        self.assertEqual(self.both(self.edit(11, note=""), self.edit(12, note="old", name="B"), base)["note"], "")
        self.assertEqual(self.both(self.edit(11, colour="#fff"), self.edit(12, name="B"))["colour"], "#fff")

    def test_two_long_notes_are_never_cut(self):
        self.assertEqual(len(self.both(self.edit(11, note="a" * 3000), self.edit(12, note="b" * 3000))["note"]), 6002)
        self.assertIsNone(store.merge(self.BASE, self.edit(11, note="a" * 60000), self.edit(12, note="b" * 60000)))

    def test_never_agreed_on(self):
        m = self.both(self.edit(11, note="mine"), self.edit(12, name="Theirs"), None)
        self.assertEqual((m["name"], m["note"]), ("Theirs", "mine"))


if __name__ == "__main__":
    unittest.main()
