#!/usr/bin/env python3
"""Deck's place over a crash, a restart and the user's close (DeckKeep.qml, #5905; kit/placeapp.py runs it): an artist
of the shelf, an album of theirs with its song picked and the list scrolled, and the way back out of it; a search. The
deck command is a stand-in: no player, no Spotify."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

DECK = """#!%s
import json, os, sys, time
album = {"uri": "spotify:album:a1", "name": "First", "artist": "Artist 20", "artist_id": "id20", "year": 1999}
a = sys.argv[1:]
with open(os.path.expanduser("~/asked"), "a") as f:
    f.write(" ".join(a) + "\\n")
if os.path.exists(os.path.expanduser("~/slow")) and a[0] == "album-tracks":
    time.sleep(60)
if a[0] == "album-tracks":
    print(json.dumps({"album": album, "tracks": [{"uri": "spotify:track:t%%d" %% i, "name": "Song %%d" %% i, "artist": "Artist 20", "duration_ms": 1000} for i in range(60)]}))
elif a[0] == "search":
    print(json.dumps({"artists": [], "albums": [dict(album, uri="spotify:album:s%%d" %% i, name="Found %%d" %% i) for i in range(50)], "songs": []}))
elif a[0] == "genre":
    print("[]")
elif a[0] == "christmas":
    print(json.dumps({"tracks": [], "season": False}))
else:
    sys.exit(1)
"""


class Data(placeapp.Base):
    name = "deck"
    go = ""

    @property
    def fields(self):
        return """
            function read(): string { const n = win.nav
                return JSON.stringify({ ready: win.lib.shelf.length > 0, section: n.section, views: n.stack.map(v => v.kind), heading: win.page.heading, rows: win.page.rows.length,
                    row: (win.page.rows[win.list.currentIndex] || {}).title || "", cursors: n.cursors, top: win.list.indexAt(200, win.list.contentY + 3), query: win.searchField.text }) }
            function go(): void { """ + self.go + """ }
            function album(): void { win.nav.openAlbum(win.page.rows[0].data) }
            function row(i: int, top: int): void { win.nav.moveTo(i); win.list.positionViewAtIndex(top, ListView.Beginning) }
            function back(): void { win.nav.back() }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("deck")
        for f in ("DeckState.qml",):
            (self.root / "plugins/deck" / f).symlink_to(ROOT / "plugins/deck" / f)
        self.probe()
        home = self.root / "home"
        deck = home / "deck"
        deck.write_text(DECK % sys.executable)
        deck.chmod(0o755)
        self.env["DECK_BIN"] = str(deck)
        data = home / ".local/share/deck"
        data.mkdir(parents=True)
        (data / "shelf.json").write_text(json.dumps([
            {"uri": f"spotify:album:a{i}", "name": f"Album {i}", "artist": f"Artist {i:02}", "artist_id": f"id{i}", "year": 2000} for i in range(60)]))


class Album(Data, placeapp.Case):
    """The shelf scrolled to an artist, an album of theirs open, a song in its middle"""
    go = "win.nav.moveTo(20); win.nav.openArtist(win.page.rows[20].data, true)"

    def there(self, now):
        return now.get("views") == ["shelf", "artist"] and now["rows"] == 1

    def went(self):
        super().went()
        self.ipc("album")
        self.assertTrue(until(lambda: self.read()["rows"] == 60), self.read())
        self.ipc("row", "30", "24")
        now = self.still()
        self.assertEqual((now["row"], now["cursors"]), ("Song 30", [0, 20, 0]))
        self.assertGreater(now["top"], 20)
        return now

    def rest(self, now):
        return (now["section"], now["views"], now["row"], now["top"] <= 0) == ("shelf", ["shelf"], "Artist 00", True)

    def test_the_way_back_out(self):
        was = self.went()
        self.restart()
        self.back(was)
        self.ipc("back")
        self.ipc("back")
        now = self.still()
        self.assertEqual((now["views"], now["row"]), (["shelf"], "Artist 20"))

    def test_an_album_still_being_read_is_read_again(self):
        (self.root / "home/slow").touch()
        super().went()
        self.ipc("album")
        self.assertTrue(until(lambda: self.read()["views"] == ["shelf", "artist", "album"]))
        self.restart()
        (self.root / "home/slow").unlink()
        self.start()
        self.assertTrue(until(lambda: self.read()["rows"] == 60), self.read())


class Search(Data, placeapp.Round):
    """A search with what it found: not asked of Spotify again"""
    go = 'win.nav.pickSection("search"); win.searchField.text = "some"; win.deck.search()'

    def there(self, now):
        return now.get("section") == "search" and now["rows"] == 50

    def went(self):
        super().went()
        self.ipc("row", "25", "20")
        return self.still()

    def back(self, was):
        super().back(was)
        self.assertEqual((self.root / "home/asked").read_text().count("search"), 1)

    def test_a_search_not_answered_is_asked_again(self):
        self.went()
        self.restart()
        d = json.loads(self.file.read_text())
        for results in (None, {"query": "some", "artists": [], "albums": [], "songs": [], "error": "offline"}):
            d["place"]["results"] = results
            self.file.write_text(json.dumps(d))
            self.start()
            self.assertTrue(until(lambda: self.read()["rows"] == 50), self.read())
            self.kill()

    def rest(self, now):
        return (now["section"], now["rows"], now["query"]) == ("search", 0, "")


if __name__ == "__main__":
    unittest.main()
