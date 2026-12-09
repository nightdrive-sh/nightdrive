#!/usr/bin/env python3
"""The undos of Deck's tools for Claude (#4797): snapshot, restore, unqueue, undo-control and like, against a stand-in
`deck` on PATH that keeps its state in a file, so no real Deck or Spotify is asked. Run it with
`.github/ci/check.py --test plugins/deck/lib/playback_undo_test.py`."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import playback  # noqa: E402

# A Deck that answers status --json from status.json, logs each call, and does what ctl's commands do to that state
FAKE_DECK = """#!/usr/bin/env python3
import json, os, sys
d = os.environ["FAKE_DECK"]
st = json.load(open(d + "/status.json"))
a = sys.argv[1:]
open(d + "/log", "a").write(" ".join(a) + "\\n")
if a[:2] == ["status", "--json"]:
    print(json.dumps(st))
elif a[0] == "ctl":
    c = a[1]
    if c == "save":
        open(a[2], "w").write(json.dumps({"now_playing": {"uri": st.get("track_uri")}}))
    elif c == "like":
        st["liked"] = not st["liked"]
    elif c in ("play", "pause"):
        st["playing"] = c == "play"
    elif c == "restore":
        st["track_uri"], st["playing"] = json.load(open(a[2]))["now_playing"]["uri"], False
    elif c == "unqueue":
        del st["queue"][int(a[2])]
    json.dump(st, open(d + "/status.json", "w"))
"""

PLAYING = {"running": True, "playing": True, "track_uri": "spotify:track:one", "liked": False,
           "queue": [{"uri": "spotify:track:q1"}]}


class Undo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "deck").write_text(FAKE_DECK)
        (self.dir / "deck").chmod(0o755)
        self.state(PLAYING)
        env = mock.patch.dict(os.environ, {"PATH": f"{self.dir}{os.pathsep}{os.environ['PATH']}",
                                           "FAKE_DECK": str(self.dir)})
        env.start()
        self.addCleanup(env.stop)
        for name, value in (("SNAPSHOTS", self.dir / "snapshots"), ("WAIT", 0.5)):
            p = mock.patch.object(playback, name, value)
            p.start()
            self.addCleanup(p.stop)

    def state(self, st=None, **changes):
        f = self.dir / "status.json"
        st = {**(st if st is not None else json.loads(f.read_text())), **changes}
        f.write_text(json.dumps(st))

    def calls(self):
        log = self.dir / "log"
        return [line for line in log.read_text().splitlines() if line != "status --json"] if log.exists() else []

    def now(self):
        return json.loads((self.dir / "status.json").read_text())


class Snapshot(Undo):
    def test_keeps_what_an_undo_needs(self):
        snap = playback.snapshot()
        self.assertEqual({k: snap[k] for k in ("playing", "queue_length", "liked", "track_uri")},
                         {"playing": True, "queue_length": 1, "liked": False, "track_uri": "spotify:track:one"})
        self.assertEqual(json.loads(Path(snap["snapshot"]).read_text())["now_playing"]["uri"], "spotify:track:one")

    def test_nothing_loaded_has_no_copy(self):
        self.state({"running": True, "playing": False})
        snap = playback.snapshot()
        self.assertEqual((snap["snapshot"], snap["track_uri"]), ("", ""))
        self.assertEqual(self.calls(), [])


class Restore(Undo):
    def test_back_to_the_track_and_playing(self):
        snap = playback.snapshot()
        self.state(track_uri="spotify:track:two")
        self.assertEqual(playback.restore(snap["snapshot"], "true"), {"restored": True})
        self.assertEqual((self.now()["track_uri"], self.now()["playing"]), ("spotify:track:one", True))

    def test_paused_stays_paused(self):
        snap = playback.snapshot()
        playback.restore(snap["snapshot"], "false")
        self.assertFalse(self.now()["playing"])
        self.assertNotIn("ctl play", self.calls())

    def test_nothing_before_pauses(self):
        self.assertEqual(playback.restore("", "false"), {"restored": False})
        self.assertEqual(self.calls(), ["ctl pause"])


class Unqueue(Undo):
    def test_takes_off_only_the_queued_run(self):
        self.state(queue=[{"uri": u} for u in ("spotify:track:q1", "spotify:track:a", "spotify:track:b",
                                                "spotify:track:mine")])
        self.assertEqual(playback.unqueue("1", "spotify:track:a", "spotify:track:b"), {"unqueued": 2})
        self.assertEqual([t["uri"] for t in self.now()["queue"]], ["spotify:track:q1", "spotify:track:mine"])

    def test_gone_removes_nothing(self):
        with self.assertRaises(playback.Failed):
            playback.unqueue("1", "spotify:track:a")
        self.assertEqual(len(self.now()["queue"]), 1)


class UndoControl(Undo):
    def test_a_pause_that_changed_nothing_doesnt_start_the_music(self):
        self.state(playing=False)
        playback.undo_control("pause", "", "false")
        self.assertFalse(self.now()["playing"])

    def test_a_play_that_changed_nothing_doesnt_pause_it(self):
        playback.undo_control("play", "", "true")
        self.assertTrue(self.now()["playing"])

    def test_a_real_pause_plays_again(self):
        playback.undo_control("pause", "", "true")
        self.assertTrue(self.now()["playing"])


class Like(Undo):
    def test_undo_while_another_track_plays_changes_nothing(self):
        snap = playback.snapshot()
        playback.like("true")
        self.assertTrue(self.now()["liked"])
        # The track changed before Undo: the new one's like stays as it was
        self.state(track_uri="spotify:track:two", liked=False)
        with self.assertRaisesRegex(playback.Failed, "Another track"):
            playback.like(str(snap["liked"]).lower(), snap["track_uri"])
        self.assertFalse(self.now()["liked"])

    def test_undo_on_the_same_track(self):
        snap = playback.snapshot()
        playback.like("true")
        playback.like(str(snap["liked"]).lower(), snap["track_uri"])
        self.assertFalse(self.now()["liked"])
        self.assertEqual(self.calls().count("ctl like"), 2)

    def test_already_so_changes_nothing(self):
        self.assertEqual(playback.like("false")["liked"], False)
        self.assertNotIn("ctl like", self.calls())


class Stuck(Undo):
    def test_a_deck_that_doesnt_answer_is_a_failure_in_words(self):
        with mock.patch.object(playback.subprocess, "run", side_effect=subprocess.TimeoutExpired("deck", 20)), \
                self.assertRaisesRegex(playback.Failed, "didn't answer"):
            playback.status()


if __name__ == "__main__":
    unittest.main()
