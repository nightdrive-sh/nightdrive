"""The Maps view's server side (#6020): which requests become Maps' commands, what it says when one is refused or fails,
the files of the desktop's map the page gets, and the demo's answers in the command's own shape."""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../plugins/maps/lib")]
import mapsfiles  # noqa: E402
import mapsview  # noqa: E402
import mapsview_demo  # noqa: E402

PLACE = {"id": "N7", "name": "Testikahvila", "kind": "Café", "glyph": "coffee", "lat": 60.17, "lng": 24.94, "address": ["Test Street 4"],
         "full": ["Test Street 4"], "brief": "Test Street 4", "cc": "fi", "zoom": 16.5, "box": None}


class Requests(unittest.TestCase):
    def test_only_these_become_commands(self):
        self.assertEqual((["save"], PLACE), mapsview.asked("save", PLACE))
        self.assertEqual((["remove", "ab12" * 4], None), mapsview.asked("remove", {"key": "ab12" * 4}))
        self.assertEqual((["address", "home"], {"lat": 1}), mapsview.asked("address", {"which": "home", "lat": 1}))
        self.assertEqual((["noaddress", "work"], None), mapsview.asked("noaddress", {"which": "work"}))
        for what, body in (("remove", {"key": "--help"}), ("remove", {"key": "../../etc/passwd"}), ("remove", {}), ("address", {"which": "--json"}),
                           ("noaddress", {}), ("back", {"undo": "x"}), ("list", {}), ("search", {"q": "x"})):
            self.assertIsNone(mapsview.asked(what, body), (what, body))

    def test_the_command_through_a_home_of_its_own(self):
        with tempfile.TemporaryDirectory() as home:
            env = {"HOME": home, "XDG_DATA_HOME": f"{home}/data", "NIGHTDRIVE_PLACES_WIFI": ""}
            with mock.patch.dict(os.environ, env):
                os.environ.pop("XDG_CONFIG_HOME", None)
                c, demo = mapsview.Computer(), mapsview_demo.Demo()
                before = c.stamp()
                code, got = c.post(["save"], PLACE)
                self.assertEqual((200, ["Testikahvila"]), (code, [p["name"] for p in got["places"]]))
                self.assertNotEqual(before, c.stamp())
                theirs = demo.post(["save"], PLACE)[1]
                self.assertEqual(got["saved"]["key"], theirs["saved"]["key"])
                mine = next(p for p in theirs["places"] if p["key"] == got["saved"]["key"])
                self.assertEqual(set(got["places"][0]), set(mine))
                self.assertEqual("Testikahvila", c.get([])[1]["places"][0]["name"])
                code, gone = c.post(["remove"], {"key": got["saved"]["key"]})
                self.assertEqual((200, []), (code, gone["places"]))
                self.assertEqual(400, c.post(["save"], {"key": got["saved"]["key"], "name": "Too late"})[0])
                self.assertEqual(400, c.post(["save", "more"], PLACE)[0])
                self.assertEqual(400, c.post(["save"], ["x"])[0])
                self.assertEqual(404, c.get(["x"])[0])

    def test_the_saved_routes(self):
        import routestore
        demo = mapsview_demo.Demo().get([])[1]["routes"]
        self.assertTrue(demo and all(routestore.valid(r) for r in demo))
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home, "XDG_DATA_HOME": f"{home}/data", "NIGHTDRIVE_PLACES_WIFI": ""}):
            os.environ.pop("XDG_CONFIG_HOME", None)
            c = mapsview.Computer()
            self.assertEqual([], c.get([])[1]["routes"])
            before = c.stamp()
            mapsview.run("save", given=demo[0], command=mapsview.ROUTES)
            self.assertEqual([demo[0]["name"]], [r["name"] for r in c.get([])[1]["routes"]])
            self.assertNotEqual(before, c.stamp())

    def test_the_traffic(self):
        """The layer of plugins/maps/lib/traffic.py's sources, and only that it is the same when it is"""
        import traffic_service
        env, asked = traffic_service.start(self)
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home, "XDG_CACHE_HOME": f"{home}/cache", **env}):
            c = mapsview.Computer()
            def ask(c, box, **more):
                return c.get(["traffic"], {"box": [box], **{k: [v] for k, v in more.items()}})
            code, got = ask(c, "24.9,60.1,25,60.2")
            self.assertEqual((200, {"accident", "closed", "roadwork", "other"}), (code, {i["kind"] for i in got["items"]}))
            self.assertEqual((200, {"same": True}), ask(c, "24.9,60.1,25,60.2", seen=got["stamp"]))
            self.assertEqual(got["stamp"], ask(c, "24.9,60.1,25,60.2", seen="older")[1]["stamp"])
            many = len(asked)
            for bad in ("", "--help", "1,2,3", "1,2,3,4,5"):
                self.assertEqual(404, ask(c, bad)[0], bad)
            for bad in (["traffic", "x"], ["route"]):
                self.assertEqual(404, c.get(bad, {"box": ["1,2,3,4"]})[0], bad)
            self.assertEqual(404, c.get(["traffic"])[0])
            self.assertEqual(many, len(asked))
            theirs = ask(mapsview_demo.Demo(), "24.9,60.1,25,60.2")[1]
            self.assertEqual((set(got), set(got["items"][0]), set(got["sources"][0])), (set(theirs), set(theirs["items"][0]), set(theirs["sources"][0])))

    def test_one_sent_again_is_done_once(self):
        with tempfile.TemporaryDirectory() as home:
            with mock.patch.dict(os.environ, {"HOME": home, "XDG_DATA_HOME": f"{home}/data", "NIGHTDRIVE_PLACES_WIFI": ""}):
                os.environ.pop("XDG_CONFIG_HOME", None)
                for c in (mapsview.Computer(), mapsview_demo.Demo()):
                    c.post(["noaddress"], {"which": "home"})        # the demo's own
                    given = {"which": "home", "lat": 60.1, "lng": 24.9, "address": "Example Street 1"}
                    first = c.post(["address"], {**given, "op": "a1"})
                    self.assertEqual((200, first), (first[0], c.post(["address"], {**given, "op": "a1"})))
                    self.assertEqual(400, c.post(["address"], {**given, "op": "a2"})[0], "another one is refused")
                    self.assertEqual("Example Street 1", c.places()[0]["brief"])

    def test_refused_is_told_from_failed(self):
        with tempfile.TemporaryDirectory() as home:
            with mock.patch.dict(os.environ, {"HOME": home, "XDG_DATA_HOME": "/proc/none", "NIGHTDRIVE_PLACES_WIFI": ""}):
                self.assertEqual(502, mapsview.Computer().post(["save"], PLACE)[0], "a disk that can't be written")

    def test_one_that_didnt_answer_is_tried_again(self):
        with mock.patch.object(mapsview.subprocess, "run", side_effect=mapsview.subprocess.TimeoutExpired("x", 1)):
            self.assertEqual(502, mapsview.Computer().post(["save"], PLACE)[0])
            self.assertEqual(502, mapsview.Computer().get([])[0])


class Files(unittest.TestCase):
    def test_all_the_map_needs(self):
        """Each module map.js loads is among them, so one added to the desktop's map isn't missed here"""
        seen, todo = set(), ["maps/map.js", "maps/vendor/maplibre-gl-worker.mjs"]
        while todo:
            name = todo.pop()
            if name in seen:
                continue
            seen.add(name)
            data = mapsfiles.served(name)
            self.assertIsNotNone(data, f"{name}: add it to mapsfiles.FILES")
            for m in re.finditer(r"""(?:^|[;}\s])(?:import|export)[^'"`;()]*?from\s*['"](\./[^'"]+)['"]""", data.decode()):
                todo.append(os.path.normpath(os.path.join(os.path.dirname(name), m[1])))
        self.assertIn("maps/style.js", seen)

    def test_only_with_maps_on(self):
        with tempfile.TemporaryDirectory() as d:
            plugins = Path(d) / "plugins"
            with mock.patch.object(mapsfiles, "PLUGINS", str(plugins)):
                self.assertEqual({}, mapsfiles.available())
                plugins.write_text("deck\nmaps\n")
                self.assertIn("maps/map.js", mapsfiles.available())
        self.assertIsNone(mapsfiles.served("maps/../../secret"))

    def test_the_zones(self):
        got = mapsfiles.zones("# a comment\nFI\t+6010+02458\tEurope/Helsinki\nUS\t+404251-0740023\tAmerica/New_York\tEastern\nAU\t-3352+15113\tAustralia/Sydney\n")
        self.assertEqual({"fi": [["Europe/Helsinki", 60.1667, 24.9667]], "us": [["America/New_York", 40.7, -74.0]],
                          "au": [["Australia/Sydney", -33.8667, 151.2167]]}, got)
        json.loads(mapsfiles.served("maps/osmwords.json"))


if __name__ == "__main__":
    unittest.main()
