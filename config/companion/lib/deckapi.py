"""Deck's requests, for server.py (protocol.md › Deck): GET and POST /api/deck/…. The home's tile's (the state's `deck`,
control, cover) are deckview.py's (#4287); the Deck view's (web/deck*.js, #3186) decklib.py's, deckart.py's for covers,
all of them 404 without the Deck plugin. Each answers (status, body[, type]).
"""
import subprocess

import deckart
import decklib
import decklib_demo
import deckview
import deckview_demo

GETS = ("library", "playing", "search", "album", "artist", "speakers", "art")
OFF = {"error": "Deck isn't on this computer"}
POSTS = ("play", "queue", "unqueue", "jump", "clear", "seek", "speaker", "volume")


class Deck:
    """The server's Deck: `view` the tile's (its state() goes in the state), `lib` and `art` the Deck view's; the demo's
    made-up ones with demo"""
    def __init__(self, demo, plugins, wake):
        self.demo = demo
        self.view = deckview_demo.Demo() if demo else deckview.Computer(plugins, wake=wake)
        self.lib = decklib_demo.Demo(self.view) if demo else decklib.Library(changed=self.view.changed)
        self.art = decklib_demo.Art() if demo else deckart.Art()

    def on(self):
        return self.demo or self.view.installed()

    def get(self, parts, query):
        if len(parts) != 1 or parts[0] not in GETS:
            return deckview.get(self.view, parts, query)
        return get(self.lib, self.art, parts, query) if self.on() else (404, OFF, None)

    def post(self, parts, body):
        if len(parts) != 1 or parts[0] not in POSTS:
            return deckview.post(self.view, parts, body)
        return post(self.lib, parts, body) if self.on() else (404, OFF)


def _one(query, name):
    return (query.get(name) or [""])[0]


def get(lib, art, parts, query):
    if len(parts) != 1 or parts[0] not in GETS:
        return 404, {"error": "Not found"}, None
    what = parts[0]
    try:
        if what == "art":
            data, ctype = art.image(_one(query, "uri"))
            return 200, data, ctype
        if what == "library":
            return 200, lib.library(), None
        if what == "playing":
            return 200, lib.playing(), None
        if what == "speakers":
            return 200, lib.speakers(), None
        if what == "search":
            return 200, lib.search(_one(query, "q")), None
        if what == "album":
            return 200, lib.album(_one(query, "uri")), None
        return 200, lib.artist(_one(query, "id")), None
    except LookupError as e:
        return 404, {"error": str(e)}, None
    except ValueError as e:
        return 400, {"error": str(e)}, None
    except (decklib.Failed, OSError, subprocess.SubprocessError) as e:
        return (502 if what == "art" else 500), {"error": str(e)}, None


def post(lib, parts, body):
    if len(parts) != 1 or parts[0] not in POSTS:
        return 404, {"error": "Not found"}
    what, body = parts[0], body if isinstance(body, dict) else {}
    try:
        if what == "speaker":
            return 200, lib.speaker(body.get("name"))
        if what == "volume":
            return 200, lib.volume(body.get("volume"))
        lib.act(what, body)
        return 200, {"ok": True, "playing": lib.playing()}
    except LookupError as e:
        return 404, {"error": str(e)}
    except ValueError as e:
        return 400, {"error": str(e)}
    except (decklib.Failed, OSError, subprocess.SubprocessError) as e:
        return 500, {"error": str(e)}
