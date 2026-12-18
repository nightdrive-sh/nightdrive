"""The Deck view's computer side (web/deck*.js, #3186): what the desktop's Deck window shows, read the way it reads it,
and what its buttons do, through Deck's own commands (protocol.md › Deck).

- The shelf, Curated, the history and what was listened to are Deck's files (plugins/deck/app/Library.qml reads the
  same); the genre radios and the favourites from playback.py's `genres` and genres.json.
- What plays, with its URIs, the queue and the radio: `deck status --json` whole (the state's `deck` is cut: deckview).
- Search, an artist's albums and an album's tracks are Spotify's, through `deck search|artist-albums|album-tracks
  --json`: each a request that counts toward Spotify's limit (too many block Deck for hours), so an answer is kept
  (KEEP) and the page searches only when asked to, never per key.
- Playing, queueing, a radio and Pick for me go through plugins/deck/lib/playback.py, as Claude's tools do: it starts
  Deck's player when none runs and waits for the new track. Seek, unqueue and clear are `deck ctl`; a tap on a queued
  track (jump) is the desktop's Enter on it (plugins/deck/app/Player.qml playQueued, #5434).
- The speaker and the volume are the desktop's sound output (`nightdrive sound`, as the Sound menu and sound_output):
  Deck plays through it.
Every value from the page is checked before it reaches a command line (URI, ARTIST, GENRE, a listed output's name).
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path

import deckview

REPO = Path(__file__).resolve().parents[3]
PLAYBACK = [sys.executable, str(REPO / "plugins/deck/lib/playback.py")]
SOUND = ["nightdrive", "sound"]
HOME = Path(os.path.expanduser("~"))
# Where a Deck from before kept its data files: _deck_file reads ~/.local/share/deck first (#3412)
CONFIG, STATE = ".config/deck", ".local/state/deck"
URIS = {"album": re.compile(r"spotify:album:[0-9A-Za-z]{22}"), "track": re.compile(r"spotify:track:[0-9A-Za-z]{22}")}
ARTIST = re.compile(r"[0-9A-Za-z]{22}")
GENRE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
PICK = ("any", "shelf", "curated")
QUERY_MAX = 200
TIMEOUT = 20            # seconds for a read
PLAY_TIMEOUT = 60       # … and for a play, which may start Deck and waits for its track
KEEP = 64               # Spotify's answers kept (albums, artists, searches)
SEARCH_AGE = 600        # seconds a search's answer is good for
GENRES_AGE = 3600
JUMP_WAIT = 4.0         # seconds a jump waits for Deck to play the track, so the answer shows it playing
JUMP_STEP = 0.2


class Failed(Exception):
    """Deck or the sound said no: its words go to the page (500)"""


def _json_file(path, default):
    """The file's JSON, or default when it is missing, broken or of another type (a list where a dict belongs): an
    odd file must not fail the request with an AttributeError (#4781)."""
    try:
        got = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default
    return got if isinstance(got, type(default)) else default


def _deck_file(home, name, old):
    """One of Deck's data files: in ~/.local/share/deck, the folder the Hub syncs (#3412), or in its old place (old,
    ~/.config/deck or ~/.local/state/deck) while a Deck from before hasn't moved it there."""
    new = Path(home) / ".local/share/deck" / name
    return new if new.exists() else Path(home) / old / name


def _album(a):
    """An album as the page reads it: Deck's fields, nothing else"""
    return {k: a.get(k) for k in ("uri", "name", "artist", "artist_id", "year", "reason", "genres", "at") if k in a}


class Library:
    def __init__(self, deck=deckview.DECK, home=HOME, playback=PLAYBACK, sound=SOUND, changed=None):
        self.deck, self.home, self.playback, self.sound = str(deck), Path(home), list(playback), list(sound)
        self.changed = changed or (lambda: None)    # deckview's: the state's `deck` is asked again
        self.lock = threading.Lock()
        self.kept = OrderedDict()                   # (kind, key) → (at, answer)
        self.genre_list = (0, [])

    def _run(self, args, timeout=TIMEOUT):
        try:
            got = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        except FileNotFoundError:
            raise Failed(f"No {Path(args[0]).name} command")
        except subprocess.TimeoutExpired:
            raise Failed("Deck didn't answer in time")
        if got.returncode != 0:
            raise Failed(((got.stderr or got.stdout).strip() or "It didn't work").removeprefix("deck: "))
        return got.stdout

    def _json(self, args, timeout=TIMEOUT):
        try:
            return json.loads(self._run(args, timeout) or "null")
        except ValueError:
            raise Failed("Deck's answer wasn't JSON")

    def _kept(self, kind, key, age, make):
        with self.lock:
            hit = self.kept.get((kind, key))
            if hit and (age is None or time.monotonic() - hit[0] < age):
                self.kept.move_to_end((kind, key))
                return hit[1]
        answer = make()
        with self.lock:
            self.kept[(kind, key)] = (time.monotonic(), answer)
            while len(self.kept) > KEEP:
                self.kept.popitem(last=False)
        return answer

    # MARK: Reading

    def genres(self):
        """The genre radios, favourites first as on the desktop: [{id, name, fav, own}]"""
        at, got = self.genre_list
        if not got or time.monotonic() - at > GENRES_AGE:
            try:
                got = self._json(self.playback + ["genres"])
                got = [g for g in (got if isinstance(got, list) else []) if isinstance(g, dict) and g.get("id")]
                self.genre_list = (time.monotonic(), got)
            except Failed:
                pass
        favs = _json_file(_deck_file(self.home, "genres.json", CONFIG), {}).get("favorites")
        favs = [f for f in favs if isinstance(f, str)] if isinstance(favs, list) else []
        rows = [{"id": g["id"], "name": g.get("name") or g["id"], "fav": g["id"] in favs, "own": bool(g.get("own"))}
                for g in got]
        order = {g: i for i, g in enumerate(favs)}
        return sorted(rows, key=lambda g: (not g["fav"], order.get(g["id"], 0)))

    def library(self):
        """Deck's own files: {shelf, curated, history, heard, genres}"""
        shelf = _json_file(_deck_file(self.home, "shelf.json", CONFIG), [])
        curated = _json_file(_deck_file(self.home, "curated.json", CONFIG), {})
        history = _json_file(_deck_file(self.home, "history.json", STATE), [])
        heard = {}
        for uri, l in _json_file(_deck_file(self.home, "listened.json", STATE), {}).items():
            if isinstance(l, dict) and l.get("listened"):
                heard[uri] = "Listened"
            elif isinstance(l, dict) and isinstance(l.get("played"), list) and l["played"] and l.get("tracks"):
                heard[uri] = f"{len(l['played'])} of {l['tracks']}"
        lists = lambda v: v if isinstance(v, list) else []
        return {"shelf": [_album(a) for a in lists(shelf) if isinstance(a, dict)],
                "curated": {"round": curated.get("round") if isinstance(curated, dict) else None,
                            "albums": [_album(a) for a in lists(curated.get("albums") if isinstance(curated, dict)
                                                                else None) if isinstance(a, dict)]},
                "history": [_album(a) for a in lists(history) if isinstance(a, dict)],
                "heard": heard, "genres": self.genres()}

    def playing(self):
        """`deck status --json` whole: the URIs, the queue and the radio; {running: false} without an answer"""
        try:
            got = self._json([self.deck, "status", "--json"])
            return got if isinstance(got, dict) else {"running": False}
        except Failed as e:
            return {"running": False, "error": str(e)}

    def search(self, query):
        q = " ".join(str(query or "").split())[:QUERY_MAX].lstrip("-")
        if len(q) < 2:
            raise ValueError("Search for at least two letters")
        return self._kept("search", q.lower(), SEARCH_AGE, lambda: self._json([self.deck, "search", "--json", q]))

    def album(self, uri):
        if not isinstance(uri, str) or not URIS["album"].fullmatch(uri):
            raise ValueError("Not an album's URI")
        return self._kept("album", uri, None, lambda: self._json([self.deck, "album-tracks", "--json", uri]))

    def artist(self, aid):
        if not isinstance(aid, str) or not ARTIST.fullmatch(aid):
            raise ValueError("Not an artist's id")
        return self._kept("artist", aid, None, lambda: self._json([self.deck, "artist-albums", "--json", aid]))

    # MARK: Playing

    def _uri(self, body, kind):
        uri = body.get(kind)
        if not isinstance(uri, str) or not URIS[kind].fullmatch(uri):
            raise ValueError(f"Not a{'n' if kind == 'album' else ''} {kind}'s URI")
        return uri

    def act(self, what, body):
        """POST /api/deck/WHAT: play (album, song, radio, pick), queue (album, song), unqueue, jump, clear, seek"""
        body = body if isinstance(body, dict) else {}
        if what == "play":
            if body.get("genre") is not None:
                genre = body["genre"]
                if not isinstance(genre, str) or not GENRE.fullmatch(genre):
                    raise ValueError("Not a genre")
                args = ["radio", genre]
            elif body.get("pick") is not None:
                if body["pick"] not in PICK:
                    raise ValueError(f"Pick takes {', '.join(PICK)}")
                args = ["pick", body["pick"]]
            elif body.get("track") is not None:
                args = ["play-song", self._uri(body, "track"), self._uri(body, "album")]
            else:
                args = ["play-album", self._uri(body, "album")]
            got = self._json(self.playback + args, PLAY_TIMEOUT)
        elif what == "queue":
            args = (["queue-song", self._uri(body, "track"), self._uri(body, "album")] if body.get("track") is not None
                    else ["queue-album", self._uri(body, "album")])
            got = self._json(self.playback + args, PLAY_TIMEOUT)
        elif what == "unqueue":
            n = body.get("index")
            if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n < 10000:
                raise ValueError("Not a place in the queue")
            got = self._run([self.deck, "ctl", "unqueue", str(n)])
        elif what == "jump":
            got = self._jump(body)
        elif what == "clear":
            got = self._run([self.deck, "ctl", "queue-clear"])
        elif what == "seek":
            ms = body.get("ms")
            if not isinstance(ms, (int, float)) or isinstance(ms, bool) or not 0 <= ms < 24 * 3600 * 1000:
                raise ValueError("Not a position")
            got = self._run([self.deck, "ctl", "seek", str(int(ms))])
        else:
            raise LookupError("No such request")
        self.changed()
        return got

    def _jump(self, body):
        """A queued track played now, as the desktop's Enter on it: Deck has no command to jump into its queue, so the
        tracks before it leave the queue (skipped, as in Spotify) and Next takes it, playing even from a pause; what was
        queued after it and the album or radio go on after it. The page names the track by its place and URI: a queue
        changed meanwhile (the desktop, another phone) is refused rather than playing another track."""
        n, uri = body.get("index"), body.get("track")
        if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n < 10000:
            raise ValueError("Not a place in the queue")
        self._uri(body, "track")
        queue = self.playing().get("queue")
        queue = queue if isinstance(queue, list) else []
        if n >= len(queue) or not isinstance(queue[n], dict) or queue[n].get("uri") != uri:
            raise LookupError("The queue changed: look again")
        for _ in range(n):
            self._run([self.deck, "ctl", "unqueue", "0"])
        got = self._run([self.deck, "ctl", "next"])
        # The answer's `playing` is what the page shows: wait a moment for Deck to be on the track
        end = time.monotonic() + JUMP_WAIT
        while time.monotonic() < end and self.playing().get("track_uri") != uri:
            time.sleep(JUMP_STEP)
        return got

    # MARK: The speaker

    def speakers(self):
        """{volume, muted, output, outputs: [{name, description, current}]}, as `nightdrive sound` gives it"""
        got = self._json(self.sound)
        if not isinstance(got, dict):
            raise Failed("The sound didn't answer")
        return got

    def speaker(self, name):
        if not isinstance(name, str) or name not in {o.get("name") for o in self.speakers().get("outputs") or []}:
            raise ValueError("No such speaker")
        self._run(self.sound + ["output", name])
        return self.speakers()

    def volume(self, value):
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 100:
            raise ValueError("The volume is 0–100")
        self._run(self.sound + ["volume", str(round(value))])
        return self.speakers()
