#!/usr/bin/env python3
"""Home and Work in Maps (homework.py, #5988): given, moved, taken away and undone as the user's Places, in a throwaway home."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import favourites_test  # noqa: E402

STREET = {"lat": 60.2, "lng": 24.9, "address": "Testikatu 1, Testby"}
OTHER = {"lat": 61.5, "lng": 23.7, "address": "Otherstreet 2, Testby"}


class HomeWork(favourites_test.Command):
    # Only what is here: the rest is favourites_test.py's
    for _name in [n for n in dir(favourites_test.Command) if n.startswith("test_")]:
        locals()[_name] = None

    def kept(self):
        f = self.home / ".config/nightdrive/places.json"
        return json.loads(f.read_text())["places"] if f.exists() else []

    def rows(self):
        return [(p["name"], p["which"], p["brief"]) for p in self.ask("--json")]

    def test_new_ones_come_first(self):
        self.ask("save", given={**favourites_test.CAFE, "name": "A café"})
        self.ask("address", "work", given=OTHER)
        d = self.ask("address", "home", given=STREET)
        self.assertEqual(self.rows(), [("Home", "home", STREET["address"]), ("Work", "work", OTHER["address"]), ("A café", "", "Street 1, Testby")])
        self.assertEqual([(p["glyph"], p["key"]) for p in d["all"][:2]], [("house", "place:Home"), ("briefcase", "place:Work")])
        self.assertEqual(self.kept()[1], {"name": "Home", "wifi": [], "centre": {"lat": 60.2, "lon": 24.9, "radius": 150, "address": STREET["address"]}})
        self.ask("back", given=d["undo"])
        self.assertEqual([p["name"] for p in self.kept()], ["Work"], "made by it, so gone with it")

    def test_a_place_there_already_keeps_its_name_and_networks(self):
        self.places({"name": "koti", "wifi": ["Net"], "wired": ["dock"]})
        d = self.ask("address", "home", given=STREET)
        place, = self.kept()
        self.assertEqual((place["name"], place["wifi"], place["wired"], place["centre"]["address"]), ("koti", ["Net"], ["dock"], STREET["address"]))
        self.assertEqual(self.rows()[0][:2], ("Koti", "home"), "shown with a capital")
        self.assertEqual(self.kept()[0]["name"], "koti", "the Place keeps its name")
        self.ask("back", given=d["undo"])
        self.assertEqual(self.kept(), [{"name": "koti", "wifi": ["Net"], "wired": ["dock"]}])

    def test_one_that_is_set_moves_only_when_asked_to(self):
        self.places({"name": "home", "wifi": [], "centre": {"lat": 60.0, "lon": 25.0, "radius": 300}})
        before = self.kept()
        self.assertIn("already", self.refused("address", "home", given=STREET))
        self.assertEqual(self.kept(), before)
        d = self.ask("address", "home", given={**STREET, "move": True})
        self.assertEqual(self.kept()[0]["centre"], {"lat": 60.2, "lon": 24.9, "radius": 300, "address": STREET["address"]})
        self.ask("back", given=d["undo"])
        self.assertEqual(self.kept(), before)

    def test_taken_away_and_back(self):
        self.places({"name": "home", "wifi": ["Net"]})
        self.ask("address", "home", given=STREET)
        self.ask("address", "work", given=OTHER)
        before = self.kept()
        home, work = self.ask("noaddress", "home"), self.ask("noaddress", "work")
        self.assertEqual((self.kept(), work["all"]), ([{"name": "home", "wifi": ["Net"]}], []))
        self.assertIn("no address", self.refused("noaddress", "work"))
        self.ask("back", given=home["undo"])
        self.ask("back", given=work["undo"])
        self.assertEqual(self.kept(), before)

    def test_undo_leaves_a_network_named_since(self):
        d = self.ask("address", "home", given=STREET)
        rows = self.kept()
        rows[0]["wifi"] = ["Net"]
        self.places(*rows)
        self.ask("back", given=d["undo"])
        self.assertEqual(self.kept(), [{"name": "Home", "wifi": ["Net"]}])

    def test_the_one_with_a_centre_is_home(self):
        self.places({"name": "home", "wifi": ["Net"]}, {"name": "Koti", "wifi": [], "centre": {"lat": 60.0, "lon": 25.0, "radius": 150}})
        self.assertEqual(self.rows(), [("Koti", "home", "")])
        self.assertIn("already", self.refused("address", "home", given=STREET))

    def test_a_favourite_at_home_under_its_other_word_is_home(self):
        self.ask("address", "home", given=STREET)
        self.ask("save", given={**favourites_test.CAFE, "name": "Koti", "lat": 60.2001, "lng": 24.9})
        self.assertEqual([(p["name"], p["which"], p["saved"]) for p in self.ask("--json")], [("Koti", "home", True)])

    def test_moved_a_few_houses_on_it_isnt_the_favourite_left_behind(self):
        self.ask("save", given={**favourites_test.CAFE, "name": "Home", "lat": 60.2, "lng": 24.9})
        self.ask("address", "home", given=STREET)
        self.assertEqual(len(self.rows()), 1, "at one point they are one")
        first, old = self.ask("address", "home", given={"lat": 60.201, "lng": 24.9, "address": "Testikatu 9", "move": True})["all"]
        self.assertEqual((first["which"], first["lat"], first["brief"]), ("home", 60.201, "Testikatu 9"))
        self.assertEqual((old["which"], old["lat"]), ("", 60.2))

    def test_what_isnt_an_address(self):
        for bad in ({}, [], {"lat": "x", "lng": 1}, {"lat": 95, "lng": 1}):
            self.refused("address", "home", given=bad)
        self.refused("address", "school", given=STREET)
        self.assertEqual(self.kept(), [])


if __name__ == "__main__":
    unittest.main()
