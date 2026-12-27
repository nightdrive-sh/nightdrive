"""Maps' favourites between two devices through a Hub (maps_rule.py, #5932): each device a throwaway home whose favourites
Maps' own favourites.py writes, the Hub in memory (testhub.py; the real one in e2e_test.py). One saved, changed and removed
on one computer is so on the other; one changed on both has both changes; the files stay mode 600; a file that isn't one
is neither sent nor taken; a computer without Maps gets none.

    .github/ci/check.py --test config/hub/lib/maps_sync_test.py
"""
import json
import os
import stat
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import manifest as mf  # noqa: E402
import testhub  # noqa: E402

FAVOURITES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../plugins/maps/lib/favourites.py")
CAFE = {"id": "N1", "name": "Café", "glyph": "coffee", "kind": "Café", "lat": 60.17, "lng": 24.94}
ROUTE = {"name": "To the park", "mode": "car", "places": [{"name": "Home", "lat": 60.1, "lng": 24.8}, {"name": "Park", "lat": 60.2, "lng": 24.9}]}
PARK = {"name": "Park", "glyph": "trees", "lat": 60.2, "lng": 24.9}


class Favourites:
    def __init__(self, device):
        self.device = device
        self.folder = os.path.join(device.home, ".local/share/nightdrive/maps")

    def cmd(self, *args, given=None):
        r = subprocess.run([sys.executable, FAVOURITES, *args], env=self.device.env, capture_output=True, text=True, timeout=30,
                           input=None if given is None else json.dumps(given))
        if r.returncode:
            raise AssertionError("favourites %s failed: %s%s" % (" ".join(args), r.stdout, r.stderr))
        return json.loads(r.stdout)

    def route(self, *args, given=None):
        r = subprocess.run([sys.executable, FAVOURITES.replace("favourites.py", "savedroutes.py"), *args], env=self.device.env, capture_output=True, text=True, timeout=30,
                           input=None if given is None else json.dumps(given))
        if r.returncode:
            raise AssertionError("savedroutes %s failed: %s" % (" ".join(args), r.stderr))
        return json.loads(r.stdout)

    def save(self, place):
        return self.cmd("save", given=place)["saved"]["key"]

    def all(self):
        return self.cmd("list", "--json")

    def names(self):
        return [f["name"] for f in self.all()]

    def file(self, key):
        return os.path.join(self.folder, key + ".json")


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


class Scenarios:
    """The scenarios, for any Hub: a subclass gives start_hub() -> (url, stop)."""

    def setUp(self):
        self.url, self.stop_hub = self.start_hub()
        self.a, self.b = devices.Device("a"), devices.Device("b")
        self.fa, self.fb = Favourites(self.a), Favourites(self.b)
        for d in (self.a, self.b):      # Maps is on, as the desktop's list says
            cache = os.path.join(d.home, ".cache/nightdrive")
            os.makedirs(cache)
            with open(os.path.join(cache, "plugins"), "w") as f:
                f.write("maps\ntasks\n")

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def join(self):
        self.a.run("join", self.url)
        self.b.run("join", self.url)

    def round(self):
        """Both synced until each has the other's changes. Returns a's last report for the favourites."""
        self.a.sync()
        self.b.sync()
        return self.a.sync()["collections"]["maps"]

    def test_one_saved_changed_and_removed_is_so_on_the_other(self):
        key = self.fa.save(CAFE)
        self.join()
        self.assertEqual(self.fa.all(), self.fb.all())
        self.assertEqual((self.fb.names(), mode(self.fb.folder), mode(self.fb.file(key))), (["Café"], 0o700, 0o600))
        self.fb.save({"key": key, "name": "Morning coffee"})
        self.b.sync()
        self.a.sync()
        self.assertEqual(self.fa.names(), ["Morning coffee"])
        # The last one removed: gone on both, not held as a folder that went missing
        self.fa.cmd("remove", key)
        self.a.sync()
        self.b.sync()
        self.assertEqual((self.fb.all(), os.path.exists(self.fb.file(key))), ([], False))

    def test_the_same_place_saved_on_both_before_joining_is_one(self):
        self.fa.save({**CAFE, "note": "from a"})
        self.fb.save({**CAFE, "name": "My café", "note": "from b"})
        self.fb.save(PARK)
        self.join()
        rep = self.round()
        self.assertEqual(self.fa.all(), self.fb.all())
        self.assertEqual([(f["name"], f["note"]) for f in self.fa.all()], [("My café", "from a\n\nfrom b"), ("Park", "")])
        self.assertEqual(rep["skipped"], {})

    def test_one_changed_on_both_has_both_changes(self):
        key = self.fa.save(CAFE)
        self.join()
        self.fa.save({"key": key, "name": "Morning coffee"})
        self.fb.save({"key": key, "note": "Closed on Mondays"})
        for _ in range(2):      # and once more: settled
            self.round()
            self.assertEqual([(f["name"], f["note"]) for f in self.fa.all()], [("Morning coffee", "Closed on Mondays")])
            self.assertEqual(self.fa.all(), self.fb.all())

    def test_a_change_beats_a_removal(self):
        key = self.fa.save(CAFE)
        self.join()
        self.fa.cmd("remove", key)
        self.fb.save({"key": key, "note": "still good"})
        self.round()
        self.assertEqual((self.fa.names(), self.fb.names()), (["Café"], ["Café"]))

    def test_the_users_own_order_is_the_same_on_both(self):
        keys = [self.fa.save({**CAFE, "id": "N%d" % i, "name": n}) for i, n in enumerate("abcd")]
        self.join()
        self.assertEqual(self.fb.names(), list("abcd"))
        self.fa.cmd("move", keys[3])
        self.round()
        self.assertEqual((self.fa.names(), self.fb.names()), (list("dabc"), list("dabc")))
        # Moved on both, and one saved on each, before they met: the later order, and nobody's is lost
        self.fa.cmd("move", keys[0], keys[2])
        self.fa.cmd("move", self.fa.save({**CAFE, "id": "N8", "name": "from a"}))
        self.fb.save({**CAFE, "id": "N9", "name": "from b"})
        self.fb.cmd("move", keys[2])
        for _ in range(2):
            self.round()
            self.assertEqual(self.fa.names(), self.fb.names())
        self.assertEqual([n for n in self.fb.names() if len(n) == 1], list("cdab"))
        self.assertEqual(sorted(self.fb.names()), ["a", "b", "c", "d", "from a", "from b"])

    def test_a_saved_route_is_the_same_on_both(self):
        key = self.fa.route("save", given=ROUTE)["saved"]["key"]
        self.join()
        self.assertEqual(self.fa.route("list", "--json"), self.fb.route("list", "--json"))
        self.assertEqual(mode(self.fb.file("route-" + key)), 0o600)
        # Renamed on one and its way of travel changed on the other: both
        self.fa.route("save", given={"key": key, "name": "Picnic"})
        self.fb.route("save", given={**ROUTE, "key": key, "mode": "bike"})
        for _ in range(2):
            self.round()
            self.assertEqual([(r["name"], r["mode"]) for r in self.fa.route("list", "--json")], [("Picnic", "bike")])
            self.assertEqual(self.fa.route("list", "--json"), self.fb.route("list", "--json"))
        self.fb.route("remove", key)
        self.round()
        self.assertEqual(self.fa.route("list", "--json"), [])
        self.assertEqual(self.fa.names(), [], "a route is no favourite")

    def test_what_isnt_a_favourite_is_neither_sent_nor_taken(self):
        key = self.fa.save(CAFE)
        self.join()
        with open(self.fa.file(key), "w") as f:
            f.write('{"name": "cut o')
        rep = self.a.sync()["collections"]["maps"]
        self.assertIn("not sent", rep["skipped"].get(key + ".json", ""))
        hub = hubclient.Client(self.url)
        try:
            body = json.dumps({**self.fb.all()[0], "key": "0" * 16, "lat": 1000}).encode()
            hub.put("maps", "0" * 16 + ".json", body, 0, mf.data_hash(body))
        finally:
            hub.close()
        rep = self.b.sync()["collections"]["maps"]
        self.assertEqual((list(rep["skipped"]), self.fb.names()), (["0" * 16 + ".json"], ["Café"]))


class MapsSyncTest(Scenarios, unittest.TestCase):
    def start_hub(self):
        hub = testhub.TestHub()
        return hub.url, hub.stop

    def test_a_computer_without_maps_and_the_hubs_ask_copy_get_none(self):
        self.fa.save(CAFE)
        with open(os.path.join(self.b.home, ".cache/nightdrive/plugins"), "w") as f:
            f.write("tasks\n")
        self.join()
        self.assertFalse(os.path.exists(self.fb.folder))
        os.makedirs(self.fb.folder)
        self.b.env["NIGHTDRIVE_HUB_APPS"] = "tasks notes inbox"      # as config/hub/ask/turn.py's child_env
        self.assertNotIn("maps", self.b.sync()["collections"])
        self.assertEqual(os.listdir(self.fb.folder), [])


if __name__ == "__main__":
    unittest.main()
