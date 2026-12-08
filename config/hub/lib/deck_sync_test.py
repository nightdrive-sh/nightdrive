"""Deck between two devices through a Hub (deck_rule.py, #3412): each device a throwaway home with ~/.local/share/deck,
the Hub in memory (testhub.py), and a fake `deck merge` on its PATH that merges a shelf as Deck does (by album: what
either side added or removed; without an agreed version, both). The shelf travels and Deck's other files stay; a shelf
changed on both is merged, also on the first sync; a computer without `deck merge` keeps its side aside.

    .github/ci/check.py --test config/hub/lib/deck_sync_test.py
"""
import json
import os
import stat
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client as hubclient  # noqa: E402
import devices  # noqa: E402
import testhub  # noqa: E402

# Deck's merge of a shelf (a list of albums by uri), enough for the sync's side of it
FAKE = """#!%s
import json, sys
_, name, base, mine, theirs = sys.argv[1:]
read = lambda p: json.load(open(p)) if p else []
base, mine, theirs = read(base), read(mine), read(theirs)
uris = lambda side: [a["uri"] for a in side]
gone = set(uris(base)) - set(uris(mine))
out = [a for a in theirs if a["uri"] not in gone]
out += [a for a in mine if a["uri"] not in uris(base) and a["uri"] not in uris(out)]
json.dump(out, sys.stdout, indent=2)
""" % sys.executable


def album(n):
    return {"uri": "spotify:album:%d" % n, "name": "Album %d" % n, "artist": "A", "artist_id": "a", "year": None}


class Deck:
    """A device's Deck: its data folder, and `deck` on its PATH (merge=False: a Deck without `deck merge`)."""

    def __init__(self, device, merge=True):
        self.root = os.path.join(device.home, ".local/share/deck")
        os.makedirs(self.root)      # Deck has made its folder: this computer syncs Deck (deck_rule.wanted)
        bin_dir = os.path.join(device.home, "bin")
        os.makedirs(bin_dir)
        deck = os.path.join(bin_dir, "deck")
        with open(deck, "w") as f:
            f.write(FAKE if merge else "#!/bin/sh\nexit 2\n")     # before the computer's own Deck, which can merge
        os.chmod(deck, os.stat(deck).st_mode | stat.S_IXUSR)
        device.env["PATH"] = bin_dir + os.pathsep + device.env["PATH"]
        self.state = os.path.join(device.home, ".local/state/nightdrive/hub")

    def write(self, name, value):
        with open(os.path.join(self.root, name), "w") as f:
            json.dump(value, f)

    def read(self, name):
        try:
            with open(os.path.join(self.root, name)) as f:
                return json.load(f)
        except FileNotFoundError:
            return None

    def shelf(self):
        return sorted(a["uri"] for a in self.read("shelf.json") or [])

    def conflicts(self):
        d = os.path.join(self.state, "conflicts", "deck")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []


def uris(*ns):
    return sorted("spotify:album:%d" % n for n in ns)


class DeckSyncTest(unittest.TestCase):
    def setUp(self):
        hub = testhub.TestHub()
        self.url, self.stop_hub = hub.url, hub.stop
        self.a, self.b = devices.Device("a"), devices.Device("b")

    def tearDown(self):
        self.a.close()
        self.b.close()
        self.stop_hub()

    def decks(self, b_merges=True):
        self.da, self.db = Deck(self.a), Deck(self.b, merge=b_merges)

    def on_hub(self):
        hub = hubclient.Client(self.url)
        live = {}
        try:
            for changes, _ in hub.changes("deck", 0):
                for c in changes:
                    live[c["path"]] = not c["deleted"]
        finally:
            hub.close()
        return sorted(p for p, alive in live.items() if alive)

    def test_the_data_travels_and_the_rest_stays(self):
        self.decks()
        self.da.write("shelf.json", [album(1)])
        self.da.write("history.json", [])
        self.da.write("picked.json", {})            # not Deck's synced data
        with open(os.path.join(self.da.root, ".shelf.json.7.0.tmp"), "w") as f:
            f.write("[")                            # a save under way
        self.a.run("join", self.url)
        self.b.run("join", self.url)
        self.assertEqual(self.db.shelf(), uris(1))
        self.assertEqual(self.on_hub(), ["history.json", "shelf.json"])

    def test_a_shelf_changed_on_both_is_merged(self):
        self.decks()
        self.da.write("shelf.json", [album(1), album(2)])
        self.a.run("join", self.url)
        self.b.run("join", self.url)
        self.da.write("shelf.json", [album(1), album(2), album(3)])
        self.db.write("shelf.json", [album(2), album(4)])
        self.a.sync()
        self.b.sync()
        self.a.sync()
        self.assertEqual(self.da.shelf(), uris(2, 3, 4))
        self.assertEqual(self.db.shelf(), uris(2, 3, 4))
        self.assertEqual(self.db.conflicts(), [])

    def test_two_shelves_from_before_joining_become_one(self):
        self.decks()
        self.da.write("shelf.json", [album(1)])
        self.db.write("shelf.json", [album(2)])
        self.a.run("join", self.url)
        self.b.run("join", self.url)
        self.a.sync()
        self.assertEqual(self.da.shelf(), uris(1, 2))
        self.assertEqual(self.db.shelf(), uris(1, 2))

    def test_without_deck_merge_this_side_is_kept_aside(self):
        self.decks(b_merges=False)
        self.da.write("shelf.json", [album(1)])
        self.a.run("join", self.url)
        self.b.run("join", self.url)
        self.da.write("shelf.json", [album(1), album(2)])
        self.db.write("shelf.json", [album(1), album(3)])
        self.a.sync()
        self.b.sync()
        self.assertEqual(self.db.shelf(), uris(1, 2))
        self.assertEqual(len(self.db.conflicts()), 1)


if __name__ == "__main__":
    unittest.main()
