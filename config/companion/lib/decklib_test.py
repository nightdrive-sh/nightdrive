#!/usr/bin/env python3
"""The Deck view's computer side (decklib.py, deckapi.py, deckart.py, decklib_demo.py; #3186), with fake `deck`,
playback.py and `nightdrive sound` commands in a throwaway home: Deck's files read as the window reads them, the
commands each request runs and nothing from the page reaching a command line unchecked, Spotify's answers kept, the
speakers and volume, covers from covers.json or oEmbed on Spotify's CDN only, and the demo through deckapi.

    .github/ci/check.py --test config/companion/lib/decklib_test.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="decklib-test-"))
os.environ["XDG_RUNTIME_DIR"] = str(TMP / "run")
sys.path.insert(0, str(HERE))
import deckapi  # noqa: E402
import deckart  # noqa: E402
import decklib  # noqa: E402
import decklib_demo  # noqa: E402
import deckview_demo  # noqa: E402

ALBUM = "spotify:album:" + "A" * 22
TRACK = "spotify:track:" + "T" * 22
ARTIST = "R" * 22
# Each fake logs its arguments, one call a line, and answers from a file named for its first argument
FAKE = """#!/bin/sh
echo "$@" >> "{log}"
[ -f "{dir}/fail" ] && {{ echo "deck: it broke" >&2; exit 1; }}
f="{dir}/$1.json"; [ -f "$f" ] && cat "$f" || echo '{{"ok": true}}'
exit 0
"""
SOUND = {"volume": 30, "muted": False, "output": {"name": "alsa.a", "description": "Speakers"},
         "outputs": [{"name": "alsa.a", "description": "Speakers", "current": True},
                     {"name": "raop_sink.room", "description": "Room", "current": False}]}


class Lib(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=TMP))
        self.log = self.dir / "log"
        cmds = {}
        for name in ("deck", "playback", "sound"):
            d = self.dir / name
            d.mkdir()
            c = d / "cmd"
            c.write_text(FAKE.format(log=self.log, dir=d))
            c.chmod(0o755)
            cmds[name] = c
        self.home = self.dir / "home"
        (self.home / ".config/deck").mkdir(parents=True)
        (self.home / ".local/state/deck").mkdir(parents=True)
        (self.dir / "sound/cmd.json").write_text(json.dumps(SOUND))
        # `nightdrive sound` with no argument: the fake answers from cmd.json by its first argument; give it one
        self.answer("sound", "", SOUND)
        self.answer("playback", "genres", [{"id": "jazz", "name": "jazz", "artists": ["x"]},
                                           {"id": "synthwave", "name": "synthwave", "own": True}])
        self.changed = 0
        self.lib = decklib.Library(deck=cmds["deck"], home=self.home, playback=[str(cmds["playback"])],
                                   sound=[str(cmds["sound"]), "--"], changed=self.bump)

    def bump(self):
        self.changed += 1

    def answer(self, cmd, first, body):
        (self.dir / cmd / f"{first or '--'}.json").write_text(json.dumps(body))

    def calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_library_reads_decks_files(self):
        cfg, state = self.home / ".config/deck", self.home / ".local/state/deck"
        (cfg / "shelf.json").write_text(json.dumps([{"uri": ALBUM, "name": "Kaputt", "artist": "Destroyer",
                                                     "artist_id": ARTIST, "year": 2011, "secret": 1}]))
        (cfg / "curated.json").write_text(json.dumps({"round": "W49", "albums": [{"uri": ALBUM, "name": "K",
                                                                                   "reason": "Why"}]}))
        (cfg / "genres.json").write_text(json.dumps({"favorites": ["synthwave"]}))
        (state / "history.json").write_text(json.dumps([{"uri": ALBUM, "name": "K", "artist": "D", "at": 5}]))
        (state / "listened.json").write_text(json.dumps({ALBUM: {"played": [1, 2], "tracks": 9}}))
        lib = self.lib.library()
        self.assertEqual(lib["shelf"], [{"uri": ALBUM, "name": "Kaputt", "artist": "Destroyer", "artist_id": ARTIST,
                                         "year": 2011}])
        self.assertEqual(lib["curated"]["albums"][0]["reason"], "Why")
        self.assertEqual(lib["history"][0]["at"], 5)
        self.assertEqual(lib["heard"], {ALBUM: "2 of 9"})
        self.assertEqual([(g["id"], g["fav"], g["own"]) for g in lib["genres"]],
                         [("synthwave", True, True), ("jazz", False, False)])

    def test_library_reads_decks_data_folder_first(self):
        data, cfg = self.home / ".local/share/deck", self.home / ".config/deck"
        data.mkdir(parents=True)
        (cfg / "shelf.json").write_text(json.dumps([{"uri": "old"}]))     # left behind by hand: the new one wins
        (data / "shelf.json").write_text(json.dumps([{"uri": ALBUM}]))
        (data / "listened.json").write_text(json.dumps({ALBUM: {"listened": True}}))
        (data / "genres.json").write_text(json.dumps({"favorites": ["jazz"]}))
        (cfg / "curated.json").write_text(json.dumps({"round": "W49", "albums": []}))   # not moved yet: the old place
        lib = self.lib.library()
        self.assertEqual(lib["shelf"], [{"uri": ALBUM}])
        self.assertEqual(lib["heard"], {ALBUM: "Listened"})
        self.assertEqual(lib["curated"]["round"], "W49")
        self.assertEqual([g["id"] for g in lib["genres"] if g["fav"]], ["jazz"])

    def test_library_without_files(self):
        lib = self.lib.library()
        self.assertEqual((lib["shelf"], lib["curated"]["albums"], lib["history"], lib["heard"]), ([], [], [], {}))

    def test_library_with_odd_files(self):
        # a file of the wrong shape is as good as none: the request isn't dropped with an AttributeError
        cfg, state = self.home / ".config/deck", self.home / ".local/state/deck"
        for f in (cfg / "genres.json", cfg / "curated.json", cfg / "shelf.json", state / "listened.json",
                  state / "history.json"):
            f.write_text(json.dumps(["x"] if f.name in ("genres.json", "listened.json", "curated.json") else {"a": 1}))
        lib = self.lib.library()
        self.assertEqual((lib["shelf"], lib["curated"]["albums"], lib["history"], lib["heard"]), ([], [], [], {}))
        self.assertFalse(any(g["fav"] for g in lib["genres"]))
        (state / "listened.json").write_text(json.dumps({"a": {"played": 3, "tracks": 9}, "b": {"played": [1]}}))
        self.assertEqual(self.lib.library()["heard"], {})
        (cfg / "genres.json").write_text(json.dumps({"favorites": "synthwave"}))
        self.assertFalse(any(g["fav"] for g in self.lib.library()["genres"]))

    def test_spotify_answers_are_kept(self):
        self.answer("deck", "album-tracks", {"album": {"uri": ALBUM}, "tracks": []})
        self.answer("deck", "search", {"artists": [], "albums": [], "songs": []})
        for _ in range(2):
            self.lib.album(ALBUM)
            self.lib.search("  Destroyer   Kaputt ")
            self.lib.search("destroyer kaputt")
        self.assertEqual(self.calls(), [f"album-tracks --json {ALBUM}", "search --json Destroyer Kaputt"])

    def test_bad_values_never_reach_a_command(self):
        for call in (lambda: self.lib.album("--help"), lambda: self.lib.album("spotify:album:x"),
                     lambda: self.lib.artist("../x"), lambda: self.lib.search("a"),
                     lambda: self.lib.act("play", {"album": "-x"}), lambda: self.lib.act("play", {"genre": "-x"}),
                     lambda: self.lib.act("play", {"pick": "all"}), lambda: self.lib.act("queue", {"track": TRACK}),
                     lambda: self.lib.act("seek", {"ms": -1}), lambda: self.lib.act("seek", {"ms": True}),
                     lambda: self.lib.act("unqueue", {"index": "1"}), lambda: self.lib.volume(101),
                     lambda: self.lib.speaker("alsa.other")):
            with self.assertRaises(ValueError):
                call()
        with self.assertRaises(LookupError):
            self.lib.act("quit", {})
        self.assertNotIn("--help", " ".join(self.calls()))
        self.assertEqual(self.changed, 0)

    def test_a_search_starting_with_a_dash_isnt_an_option(self):
        self.lib.search("--version x")
        self.assertEqual(self.calls(), ["search --json version x"])

    def test_actions_run_decks_commands(self):
        self.lib.act("play", {"album": ALBUM})
        self.lib.act("play", {"track": TRACK, "album": ALBUM})
        self.lib.act("play", {"genre": "synthwave"})
        self.lib.act("play", {"pick": "curated"})
        self.lib.act("queue", {"album": ALBUM})
        self.lib.act("queue", {"track": TRACK, "album": ALBUM})
        self.lib.act("unqueue", {"index": 2})
        self.lib.act("clear", {})
        self.lib.act("seek", {"ms": 61000.5})
        self.assertEqual(self.calls(), [f"play-album {ALBUM}", f"play-song {TRACK} {ALBUM}", "radio synthwave",
                                        "pick curated", f"queue-album {ALBUM}", f"queue-song {TRACK} {ALBUM}",
                                        "ctl unqueue 2", "ctl queue-clear", "ctl seek 61000"])
        self.assertEqual(self.changed, 9)

    def test_a_tap_on_a_queued_track_plays_it_now(self):
        # As the desktop's Enter on it (#5434): the tracks before it leave the queue, then Next takes it
        other = "spotify:track:" + "O" * 22
        self.answer("deck", "status", {"track_uri": TRACK, "queue": [{"uri": other}, {"uri": other}, {"uri": TRACK}]})
        self.lib.act("jump", {"index": 2, "track": TRACK})
        self.assertEqual([c for c in self.calls() if c.startswith("ctl")], ["ctl unqueue 0", "ctl unqueue 0", "ctl next"])
        self.assertEqual(self.changed, 1)
        decklib.JUMP_WAIT, wait = 0.3, decklib.JUMP_WAIT     # the fake never plays `other`: don't wait for it
        try:
            got = deckapi.post(self.lib, ["jump"], {"index": 0, "track": other})
        finally:
            decklib.JUMP_WAIT = wait
        self.assertEqual(got[0], 200)
        # A queue changed meanwhile isn't played into: nothing is unqueued
        self.log.unlink()
        self.assertEqual(deckapi.post(self.lib, ["jump"], {"index": 1, "track": TRACK})[0], 404)
        self.assertEqual(deckapi.post(self.lib, ["jump"], {"index": 5, "track": TRACK})[0], 404)
        self.assertEqual(deckapi.post(self.lib, ["jump"], {"index": "0", "track": TRACK})[0], 400)
        self.assertEqual(deckapi.post(self.lib, ["jump"], {"index": 0, "track": "--help"})[0], 400)
        self.assertFalse([c for c in self.calls() if c.startswith("ctl")])

    def test_the_demo_jumps_in_its_queue(self):
        demo = decklib_demo.Demo(deckview_demo.Demo())
        second = demo.queue[1]
        self.assertEqual(deckapi.post(demo, ["jump"], {"index": 1, "track": second["uri"]})[0], 200)
        p = demo.playing()
        self.assertEqual((p["track_uri"], p["queue"]), (second["uri"], []))

    def test_speaker_and_volume(self):
        self.assertEqual(self.lib.speakers()["output"]["name"], "alsa.a")
        self.lib.speaker("raop_sink.room")
        self.lib.volume(55.4)
        self.assertIn("-- output raop_sink.room", self.calls())
        self.assertIn("-- volume 55", self.calls())

    def test_a_failing_deck_says_why(self):
        (self.dir / "deck/fail").touch()
        with self.assertRaisesRegex(decklib.Failed, "^it broke$"):
            self.lib.act("clear", {})
        self.assertEqual(self.lib.playing(), {"running": False, "error": "it broke"})
        self.assertEqual(deckapi.post(self.lib, ["clear"], {})[0], 500)

    def test_api_routes(self):
        self.assertEqual(deckapi.get(self.lib, None, ["nope"], {})[0], 404)
        self.assertEqual(deckapi.get(self.lib, None, ["album"], {"uri": ["x"]})[0], 400)
        self.assertEqual(deckapi.post(self.lib, ["volume"], {"volume": "x"})[0], 400)
        self.assertEqual(deckapi.post(self.lib, ["control"], {})[0], 404)     # deckview's, not here


class Art(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(dir=TMP))
        self.covers = self.dir / "covers.json"
        self.fetched = []
        self.web = {}
        self.art = deckart.Art(self.covers, fetch=self.fetch)

    def fetch(self, url, limit=0):
        self.fetched.append(url)
        if url not in self.web:
            raise OSError("404")
        return self.web[url]

    def test_from_covers_json_then_kept(self):
        self.covers.write_text(json.dumps({ALBUM: "https://i.scdn.co/image/a"}))
        self.web["https://i.scdn.co/image/a"] = (b"jpg", "image/jpeg")
        self.assertEqual(self.art.image(ALBUM), (b"jpg", "image/jpeg"))
        self.assertEqual(self.art.image(ALBUM), (b"jpg", "image/jpeg"))
        self.assertEqual(self.fetched, ["https://i.scdn.co/image/a"])

    def test_from_oembed_on_spotifys_cdn_only(self):
        artist = "spotify:artist:" + ARTIST
        oembed = deckart.OEMBED + "artist%2F" + ARTIST
        self.web[oembed] = (json.dumps({"thumbnail_url": "https://evil.example/x.jpg"}).encode(), "application/json")
        with self.assertRaises(LookupError):
            self.art.image(artist)
        self.art.addresses.clear()      # the evil answer was remembered as none
        self.web[oembed] = (json.dumps({"thumbnail_url": "https://image-cdn-ak.spotifycdn.com/i"}).encode(), "x")
        self.web["https://image-cdn-ak.spotifycdn.com/i"] = (b"<svg/>", "image/svg+xml")
        with self.assertRaises(OSError):
            self.art.image(artist)      # an SVG isn't a cover
        self.assertTrue(self.fetched[0].startswith("https://open.spotify.com/oembed?url="))

    def test_only_an_albums_or_artists_uri(self):
        for uri in ("spotify:track:" + "T" * 22, "https://x", "spotify:album:../x", None):
            with self.assertRaises(LookupError):
                self.art.image(uri)
        self.assertEqual(self.fetched, [])


class Demo(unittest.TestCase):
    def test_demo_plays_its_albums(self):
        now = deckview_demo.Demo()
        lib, art = decklib_demo.Demo(now), decklib_demo.Art()
        got = deckapi.get(lib, art, ["library"], {})[1]
        self.assertTrue(got["shelf"] and got["curated"]["albums"] and got["genres"])
        uri = got["curated"]["albums"][0]["uri"]
        tracks = deckapi.get(lib, art, ["album"], {"uri": [uri]})[1]["tracks"]
        self.assertEqual(deckapi.post(lib, ["play"], {"album": uri, "track": tracks[1]["uri"]})[0], 200)
        self.assertEqual(now.state()["title"], tracks[1]["name"])
        self.assertEqual(deckapi.post(lib, ["queue"], {"album": uri})[1]["playing"]["queue"][-1]["uri"],
                         tracks[-1]["uri"])
        self.assertEqual(deckapi.post(lib, ["speaker"], {"name": "raop_sink.kitchen"})[1]["output"]["description"],
                         "Kitchen")
        self.assertEqual(deckapi.get(lib, art, ["art"], {"uri": [uri]})[2], "image/svg+xml")
        self.assertEqual(now.cover(now.state()["cover"])[1], "image/svg+xml")
        self.assertTrue(deckapi.get(lib, art, ["search"], {"q": ["night"]})[1]["albums"])


if __name__ == "__main__":
    unittest.main()
