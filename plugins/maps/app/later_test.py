#!/usr/bin/env python3
"""What Maps leaves for later at its start, so that its window comes sooner (#6049): its panels and the picked place's card are
made when first used, with all they are given, and the sidebar has the favourites of the last time in its first frame, before
lib/favourites.py has answered. Offscreen, without QtWebEngine, off the net."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import appkeys  # noqa: E402

CAFE = {"key": "cafe", "saved": True, "id": "", "name": "Test Café", "kind": "Café", "glyph": "coffee", "lat": 60.1868, "lng": 24.9271,
        "address": ["Testikatu 1", "Testby"], "brief": "Testikatu 1, Testby", "zoom": 16.5}
AT = {"view": {"lat": 60.2, "lng": 24.9, "zoom": 12}, "shade": ""}
# favourites.py that never answers: what shows is what the window had by itself
SLOW = '#!/bin/sh\ncase "$*" in *"favourites.py watch"*) exec sleep 600;; esac\nexec /usr/bin/python3 "$@"\n'


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Later(unittest.TestCase):
    def open(self, slow, seen=None):
        def fill(home, env):
            state = home / ".local/state/maps"
            state.mkdir(parents=True, exist_ok=True)
            (home / ".config/nightdrive/settings").mkdir(parents=True, exist_ok=True)
            (home / ".config/nightdrive/settings/maps.json").write_text(json.dumps({"homeAsked": True}))
            (state / "place.json").write_text(json.dumps({"closed": True, "tries": 0, "rest": AT, "place": AT, "at": 1}))
            if seen is not None:
                (state / "favourites.json").write_text(seen)
        app = appkeys.App("plugins/maps/app", fill, stubs={"python3": SLOW} if slow else None, stays=("sleep 600", "favourites.py watch", "--lang=en-POSIX"),
                          env={"QS_WEBENGINE": "", "MAPS_TRAFFIC": "", "MAPS_TESTS": "1", "MAPS_PHOTON": "http://127.0.0.1:9", "MAPS_NOMINATIM": "http://127.0.0.1:9"})
        self.addCleanup(app.close)
        app.until(lambda s: json.loads(app.call("maps", "where")).get("zoom"))
        return app

    def rows(self, app):
        return [n["label"] for n in app.state()["nav"]]

    def test_the_last_times_favourites_are_there_at_once(self):
        app = self.open(True, json.dumps([CAFE]))
        self.assertEqual(self.rows(app), ["Add home address", "Add work address", "Test Café"])

    def test_a_place_asked_for_isnt_where_it_was_the_last_time(self):
        app = self.open(True, json.dumps([CAFE]))
        app.call("maps", "card", json.dumps({**CAFE, "lat": 61.5, "lng": 23.76}))
        app.until(lambda s: "61.50000, 23.76000" in s["texts"])
        self.assertIn("61.50000, 23.76000", app.state()["texts"])

    def test_a_broken_list_is_no_list(self):
        self.assertEqual(self.rows(self.open(True, '[{"name": 1}]')), [])
        self.assertEqual(self.rows(self.open(True, '{"a"')), [])

    def test_what_is_so_now_takes_its_place(self):
        app = self.open(False, json.dumps([CAFE]))
        app.until(lambda s: len(s["nav"]) == 2)
        self.assertEqual(self.rows(app), ["Add home address", "Add work address"])
        app.until(lambda s: json.loads((app.home / ".local/state/maps/favourites.json").read_text()) == [])

    def test_parts_made_later_have_what_they_show(self):
        app = self.open(True, json.dumps([CAFE]))
        for name in ("Home", "Settings"):
            self.assertNotIn(name, app.state()["texts"], "not made yet")
        app.call("maps", "openSettings")
        app.until(lambda s: "Settings" in s["texts"])
        self.assertTrue({"Home", "Work", "Not set"} <= set(app.state()["texts"]))
        app.press("Escape")
        app.until(lambda s: "Settings" not in s["texts"])
        app.call("maps", "card", json.dumps({**CAFE, "key": ""}))
        app.until(lambda s: "Testikatu 1, Testby" in s["texts"])
        self.assertIn("60.18680, 24.92710", app.state()["texts"])
        app.press("f")
        app.until(lambda s: "Edit favourite" in s["texts"] or "Save to Favourites" in s["texts"])
        app.press("Escape", "Escape")
        app.until(lambda s: "60.18680, 24.92710" not in s["texts"])
        app.press("?")
        app.until(lambda s: "Open the website" in s["texts"])
        self.assertIn("Only services open now", app.state()["texts"])
        self.assertNotRegex(app.output(), r"TypeError|ReferenceError|Binding loop|Unable to assign|is not a function")


if __name__ == "__main__":
    unittest.main()
