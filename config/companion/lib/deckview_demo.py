"""The demo's Deck (deckview.py): a made-up album that plays, its controls working on it, and a drawn cover; the
computer's Deck isn't asked. The Deck view's demo (decklib_demo.py) plays its albums here: `album`, `tracks`."""
import time

import deckview

ALBUM = ("Harbour Lights", "The Night Ferries")
TRACKS = [("Low Tide", 214000), ("Signal Fires", 187000), ("Across the Sound", 262000), ("Last Crossing", 239000)]
COVER = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300">
<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d2b53"/>
<stop offset="1" stop-color="#e07a5f"/></linearGradient></defs>
<rect width="300" height="300" fill="url(#g)"/><circle cx="150" cy="170" r="48" fill="#f2cc8f"/>
<rect y="190" width="300" height="110" fill="#14213d"/></svg>"""


class Demo:
    def __init__(self):
        self.track, self.liked = 0, set()
        self.album = {"uri": "", "name": ALBUM[0], "artist": ALBUM[1]}
        self.tracks = [{"name": t, "duration_ms": d, "uri": ""} for t, d in TRACKS]
        self.playing, self.started, self.position = True, time.time() - 63, 0

    def _position(self):
        ms = self.position + (int((time.time() - self.started) * 1000) if self.playing else 0)
        return min(ms, self.tracks[self.track]["duration_ms"])

    def state(self):
        t = self.tracks[self.track]
        title, duration = t["name"], t["duration_ms"]
        status = {"running": True, "playing": self.playing, "title": title, "artist": self.album["artist"],
                  "album": self.album["name"],
                  "position_ms": self.position, "duration_ms": duration, "liked": self.track in self.liked}
        # the position as it was when it last started or stopped, as Deck's own: the state doesn't change every look
        out = deckview.cut(status, "demo", now_ms=self.started * 1000)
        out["cover"] = "demo" if not self.album["uri"] else self.album["uri"].split(":")[-1]
        return out

    def play(self, album, tracks, at=0):
        """The Deck view's demo: an album from its start or one of its tracks"""
        self.album, self.tracks, self.track = album, tracks, at
        self.position, self.playing, self.started = 0, True, time.time()

    def seek(self, ms):
        self.position, self.started = int(ms), time.time()

    def control(self, what):
        if what not in deckview.CONTROLS:
            raise ValueError(f"Deck takes {', '.join(deckview.CONTROLS)}")
        if what == "toggle":
            self.position, self.playing = self._position(), not self.playing
        elif what == "like":
            self.liked ^= {self.track}
            return
        else:
            self.track = (self.track + (1 if what == "next" else -1)) % len(self.tracks)
            self.position = 0
        self.started = time.time()

    def cover(self, cid):
        if cid == "demo":
            return COVER, "image/svg+xml"
        if self.album["uri"].endswith(":" + str(cid)):
            return self.art(self.album["uri"])
        raise LookupError("No such cover")

    art = None      # decklib_demo's drawn covers, set by it
