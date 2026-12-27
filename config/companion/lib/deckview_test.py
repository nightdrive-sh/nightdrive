#!/usr/bin/env python3
"""What Deck plays, for the home's Now playing tile (deckview.py, #4287), with a fake `deck` command in a throwaway
home: the cut (no URIs, queue or radio), the answer kept until a change, the controls allowed and nothing else run,
no `deck` in the state without the plugin, a failing Deck, the cover (from Deck's state file or covers.json, Spotify's
CDN only, fetched once) and the demo.

    .github/ci/check.py --test config/companion/lib/deckview_test.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="deckview-test-"))
os.environ["XDG_RUNTIME_DIR"] = str(TMP / "run")
sys.path.insert(0, str(HERE))
import deckview  # noqa: E402
import deckview_demo  # noqa: E402

STATUS = {"running": True, "playing": True, "title": "Blue Eyes", "artist": "Destroyer", "album": "Kaputt",
          "track_uri": "spotify:track:t", "album_uri": "spotify:album:a", "position_ms": 61000,
          "duration_ms": 247000, "liked": True, "queued": False, "error": None,
          "queue": [{"title": "Secret queued", "uri": "spotify:track:q"}], "radio": {"genre": "g", "name": "Jazz"}}
COVER = "https://i.scdn.co/image/abc"
FAKE = """#!/bin/sh
echo "$@" >> "{log}"
[ -f "{fail}" ] && {{ echo "deck broke" >&2; exit 1; }}
[ "$1" = status ] && cat "{out}"
exit 0
"""


class View(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=TMP))
        self.log, self.fail, self.out = self.dir / "log", self.dir / "fail", self.dir / "out.json"
        self.out.write_text(json.dumps(STATUS))
        cmd = self.dir / "deck"
        cmd.write_text(FAKE.format(log=self.log, fail=self.fail, out=self.out))
        cmd.chmod(0o755)
        self.plugins = self.dir / "plugins"
        self.plugins.write_text("calendar\ndeck\n")
        self.covers = self.dir / "covers.json"
        run = TMP / "run/deck"
        run.mkdir(parents=True, exist_ok=True)
        (run / "state.json").write_text(json.dumps({"info": {"album_uri": "spotify:album:a", "cover": COVER}}))
        self.woken = 0
        self.view = deckview.Computer(self.plugins, cmd, self.covers, listen=False, wake=self.wake)

    def wake(self):
        self.woken += 1

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_cut(self):
        got = self.view.state()
        self.assertEqual(set(got), set(deckview.CUT) | {"at", "cover"})
        self.assertEqual((got["title"], got["artist"], got["album"], got["playing"], got["position_ms"],
                          got["duration_ms"], got["liked"], got["running"]),
                         ("Blue Eyes", "Destroyer", "Kaputt", True, 61000, 247000, True, True))
        self.assertNotIn("spotify:", json.dumps(got))
        self.assertNotIn("Secret queued", json.dumps(got))
        self.assertEqual(got["cover"], deckview.cover_id(COVER))
        self.assertEqual(self.calls(), ["status --json"])
        self.out.write_text(json.dumps({"running": False}))
        self.view.changed()
        self.assertEqual(self.view.state(), {"running": False, "playing": False})
        self.out.write_text(json.dumps({"running": True, "playing": False}))     # nothing loaded
        self.view.changed()
        self.assertEqual((self.view.state()["title"], self.view.state()["cover"]), ("", None))

    def test_kept_until_a_change(self):
        self.view.state()
        self.view.state()
        self.assertEqual(len(self.calls()), 1)
        self.view.changed()                     # a deck.* heard on the bus
        self.assertEqual(self.woken, 1)         # … wakes the state loop
        self.view.state()
        self.assertEqual(len(self.calls()), 2)
        with mock.patch.object(deckview.time, "monotonic", return_value=1e12):   # MAX_AGE passed
            self.view.state()
        self.assertEqual(len(self.calls()), 3)

    def test_controls(self):
        with mock.patch.object(deckview, "AFTER_CONTROL", 0):
            for what in deckview.CONTROLS:
                self.assertEqual(deckview.post(self.view, ["control"], {"action": what})[0], 200)
        self.assertEqual([c for c in self.calls() if c.startswith("ctl")], [f"ctl {w}" for w in deckview.CONTROLS])
        self.log.unlink()
        for bad in ("quit", "play-album", "seek", "toggle; rm -rf ~", "", None, 1, ["next"]):
            status, body = deckview.post(self.view, ["control"], {"action": bad})
            self.assertEqual(status, 400, bad)
        self.assertEqual(deckview.post(self.view, ["control"], "next")[0], 400)
        self.assertEqual(deckview.post(self.view, ["seek"], {"action": "next"})[0], 404)
        self.assertEqual(self.calls(), [])      # nothing else ran

    def test_no_plugin(self):
        self.plugins.write_text("calendar\n")
        self.assertIsNone(self.view.state())
        self.assertEqual(deckview.get(self.view, [], {})[0], 404)
        self.assertEqual(deckview.post(self.view, ["control"], {"action": "next"})[0], 400)
        self.plugins.unlink()
        self.assertIsNone(self.view.state())
        self.assertEqual(self.calls(), [])

    def test_failing_deck(self):
        self.fail.write_text("")
        self.assertEqual(self.view.state(), {"running": False, "playing": False})
        status, body = deckview.post(self.view, ["control"], {"action": "next"})
        self.assertEqual(status, 500)
        self.assertIn("deck broke", body["error"])

    def test_cover(self):
        self.view.state()
        cid = deckview.cover_id(COVER)
        fetched = mock.MagicMock()
        fetched.__enter__.return_value.headers.get_content_type.return_value = "image/jpeg"
        fetched.__enter__.return_value.read.return_value = b"JPEG"
        with mock.patch.object(deckview.urllib.request, "urlopen", return_value=fetched) as urlopen:
            self.assertEqual(deckview.get(self.view, ["cover"], {"v": [cid]}), (200, b"JPEG", "image/jpeg"))
            self.assertEqual(deckview.get(self.view, ["cover"], {"v": [cid]})[1], b"JPEG")
            self.assertEqual(urlopen.call_count, 1)             # kept
            self.assertEqual(urlopen.call_args[0][0].full_url, COVER)
            # only a cover the state named: no address comes from the page
            self.assertEqual(deckview.get(self.view, ["cover"], {"v": ["https://evil.example"]})[0], 404)
            self.assertEqual(deckview.get(self.view, ["cover"], {})[0], 404)
            self.assertEqual(urlopen.call_count, 1)

    def test_only_the_last_covers_named_are_kept(self):
        with mock.patch.object(deckview, "URLS_KEPT", 2):
            for album in "abca":
                with mock.patch.object(self.view, "_cover_url", return_value=f"https://i.scdn.co/image/{album}"):
                    self.view.changed()
                    self.view.state()
        self.assertEqual(list(self.view.urls.values()), ["https://i.scdn.co/image/c", "https://i.scdn.co/image/a"])

    def test_cover_not_an_image(self):
        self.view.state()
        fetched = mock.MagicMock()
        fetched.__enter__.return_value.headers.get_content_type.return_value = "text/html"
        fetched.__enter__.return_value.read.return_value = b"<html>"
        with mock.patch.object(deckview.urllib.request, "urlopen", return_value=fetched):
            self.assertEqual(deckview.get(self.view, ["cover"], {"v": [deckview.cover_id(COVER)]})[0], 502)

    def test_cover_from_covers_json_and_hosts(self):
        (TMP / "run/deck/state.json").write_text(json.dumps({"info": {"album_uri": "spotify:album:other"}}))
        self.covers.write_text(json.dumps({"spotify:album:a": "https://image-cdn-fa.spotifycdn.com/image/x"}))
        self.assertEqual(self.view.state()["cover"], deckview.cover_id("https://image-cdn-fa.spotifycdn.com/image/x"))
        for bad in ("http://i.scdn.co/image/x", "https://evil.example/i.scdn.co", "https://scdn.co.evil.example/x",
                    "file:///etc/passwd", ""):
            self.covers.write_text(json.dumps({"spotify:album:a": bad}))
            self.view.changed()
            self.assertIsNone(self.view.state()["cover"], bad)

    def test_no_bus_without_runtime_dir(self):
        # The listener finds the bus only through XDG_RUNTIME_DIR (#3816): without it, nothing is reached
        with mock.patch.dict(os.environ), mock.patch.object(deckview.follow.time, "sleep", side_effect=SystemExit):
            os.environ.pop("XDG_RUNTIME_DIR", None)
            with mock.patch.object(deckview.follow.socket.socket, "connect") as connect:
                with self.assertRaises(SystemExit):
                    self.view._follow()
                connect.assert_not_called()
        self.assertFalse(self.view.heard)

    def test_demo(self):
        demo = deckview_demo.Demo()
        got = demo.state()
        self.assertEqual(set(got), set(deckview.CUT) | {"at", "cover"})
        self.assertTrue(got["playing"])
        self.assertEqual(demo.state(), got)     # the same until something changes: no push every look
        self.assertEqual(deckview.post(demo, ["control"], {"action": "next"})[1]["deck"]["title"],
                         deckview_demo.TRACKS[1][0])
        deckview.post(demo, ["control"], {"action": "toggle"})
        deckview.post(demo, ["control"], {"action": "like"})
        got = demo.state()
        self.assertEqual((got["playing"], got["liked"]), (False, True))
        self.assertEqual(deckview.post(demo, ["control"], {"action": "quit"})[0], 400)
        status, data, ctype = deckview.get(demo, ["cover"], {"v": [got["cover"]]})
        self.assertEqual((status, ctype), (200, "image/jpeg"))
        self.assertTrue(data.startswith(b"\xff\xd8"))     # the album's own cover (#5590)


if __name__ == "__main__":
    unittest.main()
