#!/usr/bin/env python3
"""Deck's signals (deck_signals.py, #3771): python3 deck_signals_test.py. The diff on its own, then the watcher on a
state file of the test's own, written as Deck writes it (a temporary file renamed into place)."""

import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import deck_signals as ds   # noqa: E402

A = {"title": "Kaputt", "artist": "Destroyer", "album": "Kaputt", "track_uri": "spotify:track:a", "playing": True,
     "liked": False}
B = dict(A, title="Suicide Demo", track_uri="spotify:track:b")


def topics(events):
    return [(t, d.get("state")) if t == "deck.state" else t for t, d, _ in events]


class Diff(unittest.TestCase):
    def test_first_tells_the_state_only(self):
        self.assertEqual(ds.diff(None, A, first=True), [("deck.state", {"state": "playing"}, "state")])
        self.assertEqual(ds.diff(None, None, first=True), [("deck.state", {"state": "stopped"}, "state")])

    def test_a_new_track(self):
        [(topic, data, kind)] = ds.diff(A, B)
        self.assertEqual((topic, kind), ("deck.track", "event"))
        self.assertEqual(data, {"artist": "Destroyer", "album": "Kaputt", "title": "Suicide Demo",
                                "uri": "spotify:track:b"})

    def test_pause_and_go_on(self):
        self.assertEqual(topics(ds.diff(A, dict(A, playing=False))), [("deck.state", "paused")])
        self.assertEqual(topics(ds.diff(dict(A, playing=False), A)), [("deck.state", "playing")])

    def test_liked(self):
        [(topic, data, _)] = ds.diff(A, dict(A, liked=True))
        self.assertEqual((topic, data), ("deck.liked", {"artist": "Destroyer", "title": "Kaputt",
                                                         "uri": "spotify:track:a"}))
        self.assertEqual(ds.diff(dict(A, liked=None), dict(A, liked=True)), [])   # likes became available: no like

    def test_ran_out(self):
        self.assertEqual(topics(ds.diff(A, None)), [("deck.state", "stopped"), "deck.queue.ended"])

    def test_the_position_alone_is_nothing(self):
        self.assertEqual(ds.diff(A, dict(A, position_ms=5000)), [])


class Follow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.got = []

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, info):
        tmp = os.path.join(self.dir, "state.json.tmp")
        with open(tmp, "w") as f:
            json.dump({"info": info, "updated_ms": 1, "pid": os.getpid()}, f)
        os.replace(tmp, os.path.join(self.dir, "state.json"))
        time.sleep(0.15)

    def test_it_follows_the_file_and_ends_with_the_player(self):
        self.write(None)
        t = threading.Thread(target=ds.follow, args=(self.dir, lambda *e: self.got.append(e)), daemon=True)
        t.start()
        time.sleep(0.2)
        self.write(A)
        self.write(dict(A, playing=False))
        self.write(dict(A, playing=False, liked=True))
        self.write(None)                                  # the album ran out
        self.write(B)
        os.remove(os.path.join(self.dir, "state.json"))  # the player quit: stopped, nothing ran out
        t.join(3)
        self.assertFalse(t.is_alive())
        self.assertEqual(topics(self.got), [
            ("deck.state", "stopped"), "deck.track", ("deck.state", "playing"), ("deck.state", "paused"),
            "deck.liked", ("deck.state", "stopped"), "deck.queue.ended", "deck.track", ("deck.state", "playing"),
            ("deck.state", "stopped")])


if __name__ == "__main__":
    unittest.main()
