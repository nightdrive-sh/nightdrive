"""The demo's Deck view (decklib.py, deckart.py): a made-up shelf, Curated list, history, genres, search, queue and
speakers, each cover drawn from its URI but the first album's, Mummypowder's own. Playing an album plays it in the
demo's Now playing (deckview_demo.py); the computer's Deck and sound aren't asked."""
import hashlib

import deckview_demo

SHELF = [
    ("Bitter Oblivion", "Mummypowder", 2026, deckview_demo.TRACKS),     # its own tracks and lengths
    ("Paper Lanterns", "The Night Ferries", 2016, ["Paper Lanterns", "Slow Boat", "North Pier"]),
    ("Glass Orchard", "Marla Ives", 2021, ["Glass Orchard", "Windfall", "Pale Blossom", "The Ladder"]),
    ("Sodium Skies", "Kilometre", 2018, ["Sodium Skies", "Night Bus", "Overpass", "Tail Lights", "Dawn Shift"]),
    ("Velvet Static", "Kilometre", 2022, ["Velvet Static", "Radio Silence", "Long Wave"]),
    ("Quiet Machines", "Otto Lind", 2020, ["Quiet Machines", "Copper Wire", "Idle Hands"]),
]
CURATED = [
    ("Salt & Cedar", "Hanne Vik", 1998, ["Salt & Cedar", "Ferry Song", "Weather Vane"],
     "Hushed Nordic folk with the same unhurried warmth as The Night Ferries on your shelf: fiddle, harmonium and "
     "a voice recorded in a wooden church, songs about the coast that take their time and never raise their voice."),
    ("Midnight Arcade", "Neon Harbour", 1986, ["Midnight Arcade", "High Score", "Coin Slot"],
     "Analogue synths and drum machines: where Kilometre's night drives began. A Japanese city-pop session band's "
     "only record under its own name, glossy and melancholy, made for the motorway after midnight."),
    ("The Long Afternoon", "Clara Moss Trio", 1972, ["The Long Afternoon", "Shade", "Iced Tea"],
     "A warm, brushed-drums jazz record for the calm hours, after Otto Lind's quiet electronics."),
]
GENRES = [("synthwave", "Synthwave", True), ("indie-rock", "Indie Rock", True), ("lofi", "Lofi", True),
          ("ambient", "Ambient", False), ("dream-pop", "Dream Pop", False), ("jazz", "Jazz", False),
          ("nordic-folk", "Nordic Folk", False), ("soul", "Soul", False)]
SPEAKERS = [("alsa_output.speakers", "Built-in Speakers"), ("raop_sink.living-room", "Living Room"),
            ("raop_sink.kitchen", "Kitchen"), ("bluez_output.headphones", "Headphones")]
DAY = 86400


def sid(*parts):
    return hashlib.sha256("/".join(parts).encode()).hexdigest()[:22]


def album(name, artist, year, tracks, reason=None):
    a = {"uri": "spotify:album:" + sid(artist, name), "name": name, "artist": artist, "artist_id": sid(artist),
         "year": year}
    if reason:
        a["reason"] = reason
    # a track is its name, its length made up from it, or (name, ms)
    tracks = [t if isinstance(t, tuple) else (t, 150000 + int(sid(t)[:4], 16) % 150000) for t in tracks]
    a["tracks"] = [{"uri": "spotify:track:" + sid(artist, name, t), "name": t, "artist": artist, "duration_ms": ms}
                   for t, ms in tracks]
    return a


ALBUMS = [album(*a) for a in SHELF] + [album(*a) for a in CURATED]
BY_URI = {a["uri"]: a for a in ALBUMS}


def cover(uri):
    """A drawn cover: two colours and a sun from the URI's hash; the album that plays first has its own"""
    if uri == ALBUMS[0]["uri"]:
        return deckview_demo.COVER
    h = hashlib.sha256(uri.encode()).hexdigest()
    c1, c2, c3 = f"#{h[:6]}", f"#{h[6:12]}", f"#{h[12:18]}"
    y = 90 + int(h[18:20], 16) % 120
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300"><defs><linearGradient id="g" x1="0" '
            f'y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/>'
            f'</linearGradient></defs><rect width="300" height="300" fill="url(#g)"/><circle cx="150" cy="{y}" '
            f'r="52" fill="{c3}" opacity=".85"/><rect y="{y + 40}" width="300" height="300" fill="#0b0b0d" '
            f'opacity=".35"/></svg>').encode(), "image/svg+xml"


class Art:
    def image(self, uri):
        if not isinstance(uri, str) or not uri.startswith(("spotify:album:", "spotify:artist:")):
            raise LookupError("Not an album's or an artist's URI")
        return cover(uri)


class Demo:
    def __init__(self, now):
        self.now = now                   # deckview_demo.Demo: what plays
        now.art = lambda uri: cover(uri)
        self.queue = [self._qt(ALBUMS[2], 1), self._qt(ALBUMS[4], 0)]
        self.radio = None
        self.volume_at, self.output = 42, SPEAKERS[1][0]
        self._play(ALBUMS[0], 0)
        now.started -= 63               # a minute in, as the tile's demo

    @staticmethod
    def _qt(a, i):
        t = a["tracks"][i]
        return {"uri": t["uri"], "title": t["name"], "artist": t["artist"], "duration_ms": t["duration_ms"],
                "album_uri": a["uri"]}

    def _play(self, a, at):
        self.radio = None
        self.now.play({"uri": a["uri"], "name": a["name"], "artist": a["artist"]}, a["tracks"], at)

    def library(self):
        strip = lambda a: {k: v for k, v in a.items() if k != "tracks"}
        return {"shelf": [strip(a) for a in ALBUMS[:len(SHELF)]],
                "curated": {"round": "2026-W49", "albums": [strip(a) for a in ALBUMS[len(SHELF):]]},
                "history": [{**strip(a), "at": 1796300000 - i * DAY // 2} for i, a in enumerate(ALBUMS[:5])],
                "heard": {ALBUMS[0]["uri"]: "Listened", ALBUMS[len(SHELF)]["uri"]: "1 of 3"},
                "genres": [{"id": g, "name": n, "fav": f, "own": False} for g, n, f in GENRES]}

    def playing(self):
        s = self.now.state()
        t = self.now.tracks[self.now.track]
        return {**{k: v for k, v in s.items() if k not in ("at", "cover")}, "position_ms": self.now._position(),
                "track_uri": t.get("uri", ""), "album_uri": self.now.album["uri"], "queued": False,
                "queue": self.queue, "radio": self.radio, "error": None}

    def search(self, query):
        q = " ".join(str(query or "").split()).lower()
        if len(q) < 2:
            raise ValueError("Search for at least two letters")
        hit = [a for a in ALBUMS if q in a["name"].lower() or q in a["artist"].lower()
               or any(q in t["name"].lower() for t in a["tracks"])]
        artists = list(dict.fromkeys((a["artist_id"], a["artist"]) for a in hit))
        strip = lambda a: {k: v for k, v in a.items() if k != "tracks"}
        songs = [{**t, "album": strip(a)} for a in hit for t in a["tracks"]
                 if q in t["name"].lower() or q in a["artist"].lower()][:10]
        return {"artists": [{"id": i, "name": n} for i, n in artists], "albums": [strip(a) for a in hit],
                "songs": songs}

    def album(self, uri):
        a = BY_URI.get(uri)
        if not a:
            raise ValueError("Not an album's URI")
        return {"album": {k: v for k, v in a.items() if k != "tracks"}, "tracks": a["tracks"]}

    def artist(self, aid):
        return [{k: v for k, v in a.items() if k != "tracks"} for a in ALBUMS if a["artist_id"] == aid]

    def act(self, what, body):
        body = body if isinstance(body, dict) else {}
        a = BY_URI.get(body.get("album") or "")
        if what == "play":
            if body.get("genre"):
                g = next((g for g in GENRES if g[0] == body["genre"]), None)
                if not g:
                    raise ValueError("Not a genre")
                self._play(ALBUMS[(GENRES.index(g) + 2) % len(ALBUMS)], 1)
                self.radio = {"genre": g[0], "name": g[1]}
            elif body.get("pick"):
                self._play(ALBUMS[len(SHELF)], 0)
            elif a:
                at = next((i for i, t in enumerate(a["tracks"]) if t["uri"] == body.get("track")), 0)
                self._play(a, at)
            else:
                raise ValueError("Not an album's URI")
        elif what == "queue":
            if not a:
                raise ValueError("Not an album's URI")
            picked = [i for i, t in enumerate(a["tracks"]) if not body.get("track") or t["uri"] == body["track"]]
            self.queue += [self._qt(a, i) for i in picked]
        elif what == "unqueue":
            n = body.get("index")
            if not isinstance(n, int) or not 0 <= n < len(self.queue):
                raise ValueError("Not a place in the queue")
            del self.queue[n]
        elif what == "jump":
            n = body.get("index")
            if not isinstance(n, int) or not 0 <= n < len(self.queue) or self.queue[n]["uri"] != body.get("track"):
                raise LookupError("The queue changed: look again")
            t = self.queue[n]
            del self.queue[:n + 1]
            a = BY_URI[t["album_uri"]]
            self._play(a, next(i for i, x in enumerate(a["tracks"]) if x["uri"] == t["uri"]))
        elif what == "clear":
            self.queue = []
        elif what == "seek":
            self.now.seek(body.get("ms") or 0)
        else:
            raise LookupError("No such request")

    def speakers(self):
        out = [{"name": n, "description": d, "current": n == self.output} for n, d in SPEAKERS]
        return {"volume": self.volume_at, "muted": False, "output": next(o for o in out if o["current"]),
                "outputs": out}

    def speaker(self, name):
        if name not in {n for n, _ in SPEAKERS}:
            raise ValueError("No such speaker")
        self.output = name
        return self.speakers()

    def volume(self, value):
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 100:
            raise ValueError("The volume is 0–100")
        self.volume_at = round(value)
        return self.speakers()

