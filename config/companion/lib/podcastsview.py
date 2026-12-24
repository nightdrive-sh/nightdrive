"""The Podcasts view on the computer (#5741, protocol.md › Podcasts): its subscriptions, New episodes, Up Next and what
plays, through the Podcasts plugin's own command, for a browser. The iOS app answers the same paths itself (its
PodcastsAPI), from its copy of the Hub's, as it plays the episodes too; a browser plays none.

    GET  /api/podcasts[?page=ID]      {host, podcasts, new, queue, now, fetching, page?}: the window's view (window.py)
    GET  /api/podcasts/search?q=      {found: [podcast]} from Apple's directory
    GET  /api/podcasts/look?of=       {id}: a podcast by its feed's address, Apple address or id, read so its page shows
    GET  /api/podcasts/cover?of=URL   a feed's picture, fetched and kept by the plugin (covers.py: the public web only)
    POST /api/podcasts/act {do, …}    subscribe, unsubscribe {podcast}; queue {episode, at}, unqueue, move {episode, at},
                                      played, unplayed {episode}, place {episode, to}; fetch

`feed` beside an episode is its podcast's address, when that isn't subscribed to.
"""
import json
import subprocess
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CLI = REPO / "plugins/podcasts/lib/cli.py"
TIMEOUT = 90            # s: a feed or the directory that is slow to answer (web.py gives up before)
FETCH_TIMEOUT = 900     # every subscription's feed
WORDS = 300             # characters of a search or an address asked for by hand
ADDRESS = 4000
KINDS = ((b"\xff\xd8\xff", "image/jpeg"), (b"\x89PNG", "image/png"), (b"GIF8", "image/gif"), (b"RIFF", "image/webp"))


class Error(Exception):
    pass


def run(*args, names=(), timeout=TIMEOUT, json_flag=("--json",)):
    """The command's JSON. names come after --: what a page sent is never an option."""
    try:
        done = subprocess.run(["python3", str(CLI), *args, *json_flag, *(["--"] if names else []), *names], capture_output=True, text=True,
                              timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Error("It took too long") from None
    try:
        got = json.loads(done.stdout)
    except ValueError:
        raise Error((done.stderr.strip().splitlines() or ["Podcasts didn't answer"])[-1]) from None
    if done.returncode:
        raise Error(got.get("error") or "It didn't work")
    return got


_fetching = threading.Event()
_covers = {}            # {address: its file}, so that a cover seen once needs no command
_few = threading.Semaphore(4)       # a big library's covers are asked for at once: so many commands at a time
COVERS = 5000


def _fetch():
    try:
        run("fetch", timeout=FETCH_TIMEOUT)
    except Error:
        pass            # each podcast's row says why its feed failed
    finally:
        _fetching.clear()


def fetch():
    if not _fetching.is_set():
        _fetching.set()
        threading.Thread(target=_fetch, name="podcasts-fetch", daemon=True).start()


def view(page=""):
    # --view=ID: one word, whatever the page sent
    got = run("list", "--view=" + page) if page else run("view")
    got.pop("downloads", None)          # the computer's own: what plays there, not in the page
    return {**got, "fetching": _fetching.is_set()}


def cover(url):
    """(path, its type), or None"""
    if not url.startswith(("http://", "https://")) or len(url) > ADDRESS:
        return None
    try:
        path = _covers.get(url)
        if not path or not Path(path).is_file():
            with _few:
                path = run("covers", names=[url], json_flag=()).get("path")       # its own line of JSON
            if not path:
                return None
            if len(_covers) >= COVERS:
                _covers.clear()
            _covers[url] = path
        with open(path, "rb") as f:
            start = f.read(8)
    except (Error, OSError):
        return None
    kind = next((k for sign, k in KINDS if start.startswith(sign)), None)
    return (path, kind) if kind else None


def get(parts, q, demo=None):
    """(code, body), or (code, (path, type)) for a picture."""
    word = {k: v[0].strip() for k, v in q.items()}
    if demo:
        return demo.get(parts, word)
    if not CLI.is_file():
        return 404, {"error": "This computer has no Podcasts"}
    try:
        if not parts:
            return 200, view(word.get("page", "")[:64])
        if parts == ["search"]:
            words = word.get("q", "")[:WORDS]
            return 200, {"found": run("search", names=[words]) if words else []}
        if parts == ["look"]:
            return 200, {"id": run("show", "--limit", "1", names=[word.get("of", "")[:ADDRESS]])["id"]}
        if parts == ["cover"]:
            got = cover(word.get("of", ""))
            return (200, got) if got else (404, {"error": "No picture"})
    except Error as e:
        return 502, {"error": str(e)}
    return 404, {"error": "No such page"}


def command(body):
    """A change's (options, names) for the command, or None when it isn't one"""
    def words(key):
        v = body.get(key)
        return v if isinstance(v, str) and 0 < len(v) <= ADDRESS else None

    def number(key):
        v = body.get(key)
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v < 1e7 else None
    what, ep, pod, at = body.get("do"), words("episode"), words("podcast"), number("at")
    if what in ("subscribe", "unsubscribe"):
        return ([what], [pod]) if pod else None
    if not ep:
        return None
    feed = ["--feed=" + words("feed")] if words("feed") else []
    if what == "queue":
        return ["queue", *feed, *(["--at=%d" % at] if at else [])], ["add", ep]
    if what == "unqueue":
        return ["queue"], ["remove", ep]
    if what == "move":
        return (["queue"], ["move", ep, "%d" % at]) if at else None
    if what in ("played", "unplayed"):
        return [what, *feed], [ep]
    if what == "place" and number("to") is not None:
        return ["place", *feed], [ep, "%.1f" % number("to")]
    return None


def post(parts, body, demo=None):
    """(code, body)"""
    if parts != ["act"] or not isinstance(body, dict):
        return 404, {"error": "No such request"}
    if demo:
        return demo.act(body)
    if not CLI.is_file():
        return 404, {"error": "This computer has no Podcasts"}
    if body.get("do") == "fetch":
        fetch()
        return 200, {"ok": True}
    asked = command(body)
    if not asked:
        return 400, {"error": "No such request"}
    try:
        run(*asked[0], names=asked[1])
    except Error as e:
        return 502, {"error": str(e)}
    return 200, {"ok": True}
