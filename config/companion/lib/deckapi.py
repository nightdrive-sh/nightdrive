"""The Deck view's requests (web/deck*.js, #3186), for server.py: GET and POST /api/deck/… past what the home's tile
asks (deckview.py: the state's `deck`, control, cover). What they do is decklib.py's (deckart.py's for covers);
protocol.md › Deck lists them. Each answers (status, body[, type]).
"""
import subprocess

import decklib

GETS = ("library", "playing", "search", "album", "artist", "speakers", "art")
POSTS = ("play", "queue", "unqueue", "clear", "seek", "speaker", "volume")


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
