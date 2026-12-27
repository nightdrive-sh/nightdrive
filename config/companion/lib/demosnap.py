"""Companion's demo as one file, for Nightdrive's iOS app to show with no computer (#4996): Apple's beta review, and
anyone trying the app before setting up Nightdrive, taps "Try the demo" and gets this page with the demo's made-up
sessions, tasks, notes, inbox, calendar and music, from the app itself.

Recorded from the demo server (server.serve(PORT, True)) run here in-process: the page's files (as the app's copy gets
them, through /api/app/manifest), the state its event stream sends, and every GET the page makes for what the state and
the lists name (each task, message, note, album …). The app answers from it (Nightdrive's iOS app,
Nightdrive/Core/DemoSnapshot.swift) by the rules in `answer()` here, which `serve` uses too:
- a GET: the answer recorded for its path and query (the query percent-decoded), else for its path alone (a list's
  `?since=` gets the whole list), else 404;
- a POST: 409 with DENIED's words, which the page shows as its toast: the demo shows, it does nothing;
- the times move with the day the demo is opened, so "today" is today: every date (YYYY-MM-DD, in a JSON text) by
  the whole days since the recording, and every epoch time (seconds or ms, from 2020 to 2059, as a JSON number) by the
  time since it.

  python3 demosnap.py OUT.json             record it
  python3 demosnap.py --serve SNAP [PORT]  the snapshot as the app answers, on http://127.0.0.1:PORT (default 18763)
"""
import base64
import datetime
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote

FORMAT = 1
DENIED = "This is the demo: with your own computer, this happens there."
KEPT_HEADERS = ("Content-Type", "Content-Disposition", "Content-Security-Policy")
# The page's own GETs that the lists don't name
SEEDS = ["/", "/api/state", "/api/presets", "/api/push", "/api/tasks", "/api/tasks/live", "/api/inbox",
         "/api/inbox?archived=1", "/api/notes", "/api/calendar/today", "/api/today", "/api/deck/playing", "/api/deck/library",
         "/api/deck/speakers", "/api/deck", "/api/ask/state", "/api/studio", "/api/reader", "/api/recorder",
         "/api/podcasts", "/api/podcasts/search?q=moss", "/api/ask/podcasts", "/api/maps"]
# Asked for whatever part of the map is in view, which no recording can name: the demo's is the same for every box, so it
# is kept under the path alone, where answer() looks when the query isn't known (#6108)
ANY_QUERY = {"/api/maps/traffic": "box=24.5,60.05,25.5,60.4"}
LIMIT = 2000        # answers at most: a loop in the crawl stops here
DATE = re.compile(r'(?<=")(20[2-5]\d)-(\d\d)-(\d\d)(?=[T"])')       # a whole text, or its date
# Epoch seconds (10 digits, a fraction allowed) or ms (13) from 2020 to 2059, as a JSON number (after : [ or ,)
EPOCH = re.compile(r'(?<=[:\[,])(\s*)(1[6-9]\d{8}|2[0-8]\d{8})(\d{3})?(\.\d+)?(?=\s*[,\]}])')


def key(path, query=""):
    """What an answer is kept under: its path, and its query percent-decoded (the page's encodeURIComponent)"""
    return path + ("?" + unquote(query) if query else "")


def shift(text, days, ms):
    """A JSON text with its dates moved by `days` and its epoch times by `ms`"""
    if days:
        def date(m):
            d = datetime.date(int(m[1]), int(m[2]), int(m[3])) + datetime.timedelta(days=days)
            return d.isoformat()
        text = DATE.sub(date, text)
    if ms:
        def epoch(m):
            if m[3]:                                    # ms
                return f"{m[1]}{int(m[2] + m[3]) + ms}{m[4] or ''}"
            return f"{m[1]}{int(m[2]) + ms // 1000}{m[4] or ''}"
        text = EPOCH.sub(epoch, text)
    return text


def answer(snap, method, path, query="", now_ms=None):
    """(status, headers, body bytes) as the app answers: the rules in the module's doc"""
    if method == "POST":
        return 409, {"Content-Type": "application/json"}, json.dumps({"error": DENIED}).encode()
    a = snap["answers"].get(key(path, query)) or snap["answers"].get(path)
    if not a:
        return 404, {"Content-Type": "application/json"}, b'{"error": "Not in the demo"}'
    body = base64.b64decode(a["b64"]) if "b64" in a else a["text"].encode()
    if "text" in a and a["headers"].get("Content-Type", "").startswith("application/json"):
        body = moved(snap, a["text"], now_ms).encode()
    return a["status"], a["headers"], body


def state_event(snap, now_ms=None):
    return f"event: state\ndata: {moved(snap, snap['state'], now_ms)}\n\n".encode()


def moved(snap, text, now_ms=None):
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    then = datetime.date.fromisoformat(snap["today"])
    today = datetime.datetime.fromtimestamp(now_ms / 1000).date()
    return shift(text, (today - then).days, now_ms - snap["recorded"])


# MARK: Recording

def _record_handler(server, book, busy):
    """The demo's Handler, every GET answer kept in `book` as it goes out (its event stream aside). `busy` counts the
    answers under way: the crawl may have read one before its handler has kept it, so the book is read once it is 0."""
    class Recording(server.Handler):
        def do_GET(self):
            if self.path.split("?")[0] == "/api/events":
                return super().do_GET()
            with busy:
                busy.n += 1
            real, tee = self.wfile, _Tee(self.wfile)
            self.wfile = tee
            try:
                super().do_GET()
            finally:
                self.wfile = real
                path, _, query = self.path.partition("?")
                with busy:
                    book[key(path, query)] = _parse(bytes(tee.data))
                    busy.n -= 1
                    busy.notify_all()
    return Recording


class _Tee:
    def __init__(self, inner):
        self.inner, self.data = inner, bytearray()

    def write(self, b):
        self.data += b
        return self.inner.write(b)

    def flush(self):
        self.inner.flush()


def _parse(raw):
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split()[1])
    headers = {}
    for line in lines[1:]:
        name, _, value = line.partition(":")
        for kept in KEPT_HEADERS:
            if name.strip().lower() == kept.lower():
                headers[kept] = value.strip()
    a = {"status": status, "headers": headers}
    ctype = headers.get("Content-Type", "")
    if ctype.startswith(("application/json", "text/")) or ctype.endswith(("javascript", "+json", "+xml")):
        try:
            a["text"] = body.decode()
            return a
        except UnicodeDecodeError:
            pass
    a["b64"] = base64.b64encode(body).decode()
    return a


def _names(path, data):
    """The GETs an answer names: each task, list, session, message, note, story, picture and Deck's albums, artists, art"""
    out = []
    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
            if path == "/api/deck/playing" and isinstance(v.get("cover"), str):
                out.append("/api/deck/cover?v=" + v["cover"])
            if isinstance(v.get("artist_id"), str):
                out.append("/api/deck/artist?id=" + v["artist_id"])
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and v.startswith("spotify:"):
            if v.startswith("spotify:album:"):     # its page, and its cover (a track's row has its album's)
                out.extend(["/api/deck/album?uri=" + v, "/api/deck/art?uri=" + v])
    walk(data)
    if path == "/api/state":
        for s in data.get("sessions") or []:
            out += [f"/api/sessions/{quote(s['id'], safe='')}/log", f"/api/sessions/{quote(s['id'], safe='')}/permission"]
        for c in data.get("cards") or []:
            out.append(f"/api/cards/{c['id']}")
        ask = (data.get("ask") or {}).get("id")
        if ask:                 # Ask Claude's conversation whole: the page reads on from where it is only as it grows
            out += [f"/api/ask?id={ask}&from=0", f"/api/ask/results?id={ask}"]
        if (data.get("deck") or {}).get("cover"):
            out.append("/api/deck/cover?v=" + data["deck"]["cover"])
    elif path == "/api/tasks":
        for t in data.get("tasks") or []:
            if t.get("number"):
                out += [f"/api/tasks/{t['number']}", f"/api/tasks/{t['number']}/thread"]
        for lst in data.get("lists") or []:
            out.append(f"/api/pm/{quote(lst['id'], safe='')}/thread")
    elif path == "/api/inbox":
        for m in data.get("messages") or []:
            out.append(f"/api/inbox/{m['id']}")
    elif path.startswith("/api/inbox/") and isinstance(data.get("attachments"), list):
        for f in data["attachments"]:
            out.append(f"/api/inbox/{data['id']}/files/{quote(f['name'], safe='')}")
    elif path == "/api/reader":
        for x in data.get("items") or []:
            out.append("/api/reader/article/" + x["id"])
    elif path == "/api/podcasts":       # each podcast's page, and their covers
        for p in data.get("podcasts") or []:
            out += ["/api/podcasts?page=" + p["id"], "/api/podcasts/cover?of=" + p["image"]]
    elif path == "/api/podcasts/search":
        for p in data.get("found") or []:
            out += ["/api/podcasts?page=" + p["id"], "/api/podcasts/look?of=" + p["feed"], "/api/podcasts/cover?of=" + p["image"]]
    elif path == "/api/notes":
        for n in data.get("notes") or []:
            out.append("/api/notes/note?id=" + n["id"])
    elif path == "/api/notes/note":
        n = data.get("note") or {}
        for pic in re.findall(r"!\[[^\]]*\]\(([^)\s]+)", n.get("text", "")):
            if "://" not in pic:
                out.append("/api/notes/file?id=" + os.path.normpath(os.path.join(n.get("folder", ""), unquote(pic))))
    return out


def record(out_path=None):
    """The demo, recorded: the snapshot as a dict (written to out_path when given)"""
    here = os.path.dirname(os.path.realpath(__file__))
    sys.path.insert(0, here)
    import mapsfiles
    import server
    book = {}
    busy = threading.Condition()
    busy.n = 0
    server.Handler.state = server.State(True)
    # Studio's Control is a live stream there and back, which a recording has none of (#5727)
    server.Handler.state.studiolive.installed = lambda: False
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _record_handler(server, book, busy))
    httpd.daemon_threads = True     # the event stream's handler never ends
    server.Handler.port = port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    threading.Thread(target=server.Handler.state.loop, daemon=True).start()
    base = f"http://127.0.0.1:{port}"
    try:
        state = _first_state(base)
        manifest = json.loads(_get(base, "/api/app/manifest")[1])
        # Maps' map too, which the manifest has only where Maps is on (mapsfiles.py)
        todo = SEEDS + [f"{p}?{q}" for p, q in ANY_QUERY.items()] + ["/" + quote(n) for n in sorted({*manifest["files"], *mapsfiles.FILES})]
        todo += _names("/api/state", json.loads(state))
        seen = set()
        while todo and len(seen) < LIMIT:
            p = todo.pop(0)
            path, _, query = p.partition("?")
            if key(path, query) in seen:
                continue
            seen.add(key(path, query))
            status, body = _get(base, path + ("?" + quote(unquote(query), safe="=&:/") if query else ""))
            if status == 200 and body[:1] in (b"{", b"["):
                try:
                    todo += _names(path, json.loads(body))
                except ValueError:
                    pass
        with busy:
            busy.wait_for(lambda: busy.n == 0, timeout=30)
            book = dict(book)
        for p, q in ANY_QUERY.items():
            book[p] = book.pop(key(p, q))
    finally:
        httpd.shutdown()
        httpd.server_close()
    now = time.time()
    snap = {"format": FORMAT, "recorded": int(now * 1000), "today": datetime.date.fromtimestamp(now).isoformat(),
            # Only what answered: anything else is the app's 404 anyway
            "state": state, "answers": {k: a for k, a in sorted(book.items()) if a["status"] == 200}}
    if out_path:
        with open(out_path, "w") as f:
            json.dump(snap, f, separators=(",", ":"))
    return snap


def _parse_json(data):
    return {"status": 200, "headers": {"Content-Type": "application/json"}, "text": json.dumps(data)}


def _get(base, path):
    req = urllib.request.Request(base + path, headers={"Host": base.split("//")[1]})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _first_state(base):
    """The first state the event stream sends: the demo's, built"""
    with urllib.request.urlopen(base + "/api/events", timeout=30) as r:
        for line in r:
            if line.startswith(b"data: "):
                return line[6:].decode().strip()
    raise RuntimeError("the demo's stream sent no state")


# MARK: Replay

def serve(snap_path, port=18763):
    with open(snap_path) as f:
        snap = json.load(f)

    class Replay(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            path, _, query = self.path.partition("?")
            if path == "/api/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(state_event(snap))
                self.wfile.flush()
                while True:
                    time.sleep(15)
                    self.wfile.write(b"event: ping\ndata:\n\n")
                    self.wfile.flush()
            self._out(*answer(snap, "GET", path, query))

        def do_POST(self):
            self._out(*answer(snap, "POST", self.path.split("?")[0]))

        def _out(self, status, headers, body):
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = ThreadingHTTPServer(("127.0.0.1", port), Replay)
    httpd.daemon_threads = True
    return httpd


def main(argv):
    if len(argv) >= 2 and argv[0] == "--serve":
        httpd = serve(argv[1], int(argv[2]) if len(argv) > 2 else 18763)
        print(f"demosnap: http://127.0.0.1:{httpd.server_address[1]}", flush=True)
        httpd.serve_forever()
    elif len(argv) == 1 and not argv[0].startswith("-"):
        snap = record(argv[0])
        size = os.path.getsize(argv[0])
        print(f"demosnap: {len(snap['answers'])} answers, {size // 1024} KiB in {argv[0]}")
    else:
        print(__doc__.strip().splitlines()[-2:][0].strip(), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
