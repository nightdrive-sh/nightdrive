"""What Deck plays on the computer, for the home's Now playing tile (web/tiledeck.js, #4288): the state's `deck`,
POST /api/deck/control and GET /api/deck/cover (protocol.md › Deck).

The track comes from `deck status --json`, cut to what the tile draws (CUT, with `at` and `cover`): no URIs, queue or
radio. It isn't asked on every look of the state loop (a process each POLL): the answer is kept until Deck says
something changed (deck.track, deck.state, deck.liked on the signal bus, heard by a thread of its own, which wakes the
loop), a control was sent, or MAX_AGE passed (NO_BUS_AGE while there's no bus to hear). Deck's state file is written
only when more than the position changes, so the position is the one at `at`: the page moves it on while playing.

The cover's address is Spotify's CDN, which the page's CSP doesn't let it load (img-src 'self'), and shouldn't learn of
the tailnet's page either: the server fetches it (from COVER_HOSTS only) and hands it over as /api/deck/cover?v=ID,
the ID the state's `cover`; the last COVERS are kept.
Without the Deck plugin on (the plugins file `nightdrive plugins installed` writes) there is no `deck` in the state.
"""
import hashlib
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from collections import OrderedDict
from pathlib import Path
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "config/signals"))
import wire  # noqa: E402  (the bus's paths, with no /run/user fallback: #3816)

PLUGINS = Path(os.path.expanduser("~/.cache/nightdrive/plugins"))
DECK = "deck"
# The addresses Deck's covers have (its state file's info.cover, the window's covers.json by album)
COVERS_JSON = Path(os.path.expanduser("~/.cache/deck/covers.json"))
COVER_HOSTS = (".scdn.co", ".spotifycdn.com")
TOPICS = ["deck.track", "deck.state", "deck.liked"]
CONTROLS = ("toggle", "next", "previous", "like")   # all the page may send: nothing else reaches `deck ctl`
CUT = ("title", "artist", "album", "playing", "position_ms", "duration_ms", "liked", "running")
MAX_AGE = 60            # seconds an answer is kept with the bus heard (a seek sends no signal)
NO_BUS_AGE = 5          # … and without it
RETRY = 30              # seconds between tries to reach a bus that isn't there
TIMEOUT = 10            # seconds for a `deck` command
AFTER_CONTROL = 1.0     # seconds after a control the state is asked again
COVERS = 16             # covers kept in memory
URLS_KEPT = 256         # cover ids the page may still ask for (an album a page showed a while ago)
COVER_MAX = 2 * 1024 * 1024
COVER_TIMEOUT = 8


def cover_id(url):
    return hashlib.sha256(url.encode()).hexdigest()[:16] if url else None


def cut(status, cover=None, now_ms=None):
    """`deck status --json` as the tile reads it: CUT, `at` (ms, when the position was), `cover` (an id or null)"""
    if not isinstance(status, dict) or not status.get("running"):
        return {"running": False, "playing": False}
    return {"running": True, "playing": bool(status.get("playing")), "title": str(status.get("title") or ""),
           "artist": str(status.get("artist") or ""), "album": str(status.get("album") or ""),
           "position_ms": int(status.get("position_ms") or 0), "duration_ms": int(status.get("duration_ms") or 0),
           "liked": bool(status.get("liked")), "at": int(now_ms if now_ms is not None else time.time() * 1000),
           "cover": cover_id(cover)}


def allowed_cover(url):
    try:
        u = urlsplit(url or "")
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host.endswith(h) for h in COVER_HOSTS)


class Computer:
    def __init__(self, plugins=PLUGINS, deck=DECK, covers_json=COVERS_JSON, listen=True, wake=None):
        self.plugins, self.deck, self.covers_json = Path(plugins), str(deck), Path(covers_json)
        self.lock = threading.Lock()
        self.cached = None      # (changes, at, answer)
        self.changes = 0        # bumped by each change heard on the bus, and each control sent
        self.heard = False      # the bus is connected: MAX_AGE, else NO_BUS_AGE
        self.listen = listen
        self.listener = None
        self.wake = wake        # the state loop's: a change heard reaches the page at once
        self.urls = OrderedDict()       # cover id → its address for /api/deck/cover, the last URLS_KEPT
        self.images = OrderedDict()     # address → (bytes, type)

    def installed(self):
        try:
            return "deck" in {line.strip() for line in self.plugins.read_text().splitlines()}
        except OSError:
            return False

    def _status(self):
        got = subprocess.run([self.deck, "status", "--json"], capture_output=True, text=True, timeout=TIMEOUT)
        if got.returncode != 0:
            raise OSError((got.stderr or got.stdout).strip() or "Deck didn't answer")
        return json.loads(got.stdout or "{}")

    def _cover_url(self, album_uri):
        """The playing track's cover: Deck's state file has it; the window's covers.json by album, else"""
        try:
            info = json.loads((Path(os.environ["XDG_RUNTIME_DIR"]) / "deck/state.json").read_text()).get("info")
            if isinstance(info, dict) and info.get("album_uri") == album_uri and allowed_cover(info.get("cover")):
                return info["cover"]
        except (OSError, KeyError, ValueError, AttributeError):
            pass
        try:
            url = json.loads(self.covers_json.read_text()).get(album_uri or "")
            return url if allowed_cover(url) else None
        except (OSError, ValueError, AttributeError):
            return None

    def state(self):
        """The state's `deck`, or None without the plugin (no key at all)"""
        if not self.installed():
            return None
        self._listen()
        with self.lock:
            changes = self.changes
            age = MAX_AGE if self.heard else NO_BUS_AGE
            if self.cached and self.cached[0] == changes and time.monotonic() - self.cached[1] < age:
                return self.cached[2]
        try:
            status = self._status()
            url = self._cover_url(status.get("album_uri")) if status.get("running") else None
            answer = cut(status, url)
        except (OSError, ValueError, subprocess.SubprocessError):
            answer = cut(None)
            url = None
        with self.lock:
            if url:
                self.urls[cover_id(url)] = url
                self.urls.move_to_end(cover_id(url))
                while len(self.urls) > URLS_KEPT:
                    self.urls.popitem(last=False)
            self.cached = (changes, time.monotonic(), answer)
        return answer

    def control(self, what):
        if what not in CONTROLS:
            raise ValueError(f"Deck takes {', '.join(CONTROLS)}")
        if not self.installed():
            raise ValueError("Deck isn't on this computer")
        got = subprocess.run([self.deck, "ctl", what], capture_output=True, text=True, timeout=TIMEOUT)
        if got.returncode != 0:
            raise OSError((got.stderr or got.stdout).strip() or "Deck didn't answer")
        self.changed()
        # Deck writes its state file a moment after: once more then, as an unlike or a seek sends no signal
        later = threading.Timer(AFTER_CONTROL, self.changed)
        later.daemon = True
        later.start()

    def cover(self, cid):
        """(bytes, type) of a cover the state named, fetched once"""
        with self.lock:
            url = self.urls.get(cid or "")
            if url in self.images:
                self.images.move_to_end(url)
                return self.images[url]
        if not url:
            raise LookupError("No such cover")
        req = urllib.request.Request(url, headers={"User-Agent": "NightdriveCompanion"})
        with urllib.request.urlopen(req, timeout=COVER_TIMEOUT) as r:
            ctype = r.headers.get_content_type()
            data = r.read(COVER_MAX + 1)
        if not ctype.startswith("image/") or ctype == "image/svg+xml" or len(data) > COVER_MAX:
            raise OSError("Not a cover")
        with self.lock:
            self.images[url] = (data, ctype)
            while len(self.images) > COVERS:
                self.images.popitem(last=False)
        return data, ctype

    def changed(self):
        with self.lock:
            self.changes += 1
        if self.wake:
            self.wake()

    # The bus

    def _listen(self):
        if self.listen and self.listener is None:
            self.listener = threading.Thread(target=self._follow, daemon=True, name="deck-signals")
            self.listener.start()

    def _follow(self):
        """deck.track|state|liked from now on; with no bus (or it went away), a try every RETRY"""
        while True:
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                    s.connect(wire.stream_path())
                    with s.makefile("rwb") as f:
                        f.write(json.dumps({"op": "watch", "patterns": TOPICS}).encode() + b"\n")
                        f.flush()
                        self.heard = True
                        self.changed()      # what came while it wasn't heard
                        for line in f:
                            if line.strip():
                                self.changed()
            except (OSError, ValueError):
                pass
            self.heard = False
            time.sleep(RETRY)


# The server's side (server.py): (status, body[, type]) for /api/deck/…

def get(view, parts, query):
    if parts == [] or parts == ["state"]:
        s = view.state()
        return (200, s, None) if s is not None else (404, {"error": "Deck isn't on this computer"}, None)
    if parts != ["cover"]:
        return 404, {"error": "Not found"}, None
    try:
        data, ctype = view.cover((query.get("v") or [""])[0])
    except LookupError as e:
        return 404, {"error": str(e)}, None
    except (OSError, ValueError) as e:
        return 502, {"error": f"No cover: {e}"}, None
    return 200, data, ctype


def post(view, parts, body):
    if parts != ["control"]:
        return 404, {"error": "Not found"}
    what = body.get("action") if isinstance(body, dict) else None
    try:
        view.control(what)
    except ValueError as e:
        return 400, {"error": str(e)}
    except (OSError, subprocess.SubprocessError) as e:
        return 500, {"error": f"Deck didn't answer: {e}"}
    return 200, {"ok": True, "deck": view.state()}
