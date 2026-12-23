#!/usr/bin/env python3
"""nightdrive-hub-ask: Ask Claude on the Hub's machine while the user's computer is off (#4399, #4421).

    server.py --socket PATH --hub URL --owner LOGIN [--claude PATH] [--limit N]

A service of its own beside the Hub (the Hub's process has no network and no Nightdrive), installed by `nightdrive hub
setup USER@HOST ask on` (install.py). It listens on a Unix socket that `tailscale serve --https=8471` proxies to, and
lets in as the Hub does (nightdrive-hub's access.py): only tailscaled (root) on the socket, checked from the socket
itself, and only the owner's Tailscale-User-Login, which tailscale serve sets itself. Its HOME holds a copy of the
user's Tasks, Notes, Inbox and Podcasts, a Hub client like any computer (host "hub"), joined to --hub at the first start.

The requests are Companion's Ask Claude's (config/companion/lib/ask.py, protocol.md › Ask Claude), so the phone reads
both the same way:
    GET  /api/ask/state             {ask: the latest conversation (ask.Ask.state), limit: {used, max}, hub: true}
    GET  /api/ask?id=ID&from=N      its events from byte N, slimmed
    POST /api/ask {text, fresh?}    a request: 409 while one runs, 429 past the day's limit
    POST /api/ask/cancel            stops the running turn
    GET, POST /api/ask/podcasts     Podcasts' For you (podcastsuggest.py, #5742); counted as a request too
A POST needs the header X-Companion: 1, as Companion's (a web page elsewhere can't send it without asking first).
"""
import argparse
import http.server
import json
import os
import re
import socket
import socketserver
import struct
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "config/companion/lib"))
import ask  # noqa: E402  (Companion's: the same conversations, read the same way)
import joined  # noqa: E402
import turn  # noqa: E402

TAILSCALED_UID = 0      # tailscaled runs as root; the unit has no user namespace, so it shows as 0
DAY_LIMIT = 30          # requests a day (#4399: a stolen token or a loop can't spend the subscription's quota)
BODY_MAX = 64 * 1024
LINGER = 2              # seconds an answered client may still take to send its body (Handler.finish)
PLUGINS = "tasks\nnotes\ninbox\npodcasts\n"   # the apps the copy syncs (the Hub rules' wanted(): not Recorder)


def peer_uid(conn):
    creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    return struct.unpack("3i", creds)[1]


class Counter:
    """Requests today, kept in a file so a restart doesn't reset it."""

    def __init__(self, path, limit):
        self.path, self.limit = Path(path), limit

    def _read(self):
        try:
            c = json.loads(self.path.read_text())
        except (OSError, ValueError):
            c = {}
        today = time.strftime("%Y-%m-%d")
        return today, (c.get("count", 0) if isinstance(c, dict) and c.get("day") == today else 0)

    def used(self):
        return self._read()[1]

    def take(self):
        """True and counted when one more is allowed today."""
        today, n = self._read()
        if n >= self.limit:
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps({"day": today, "count": n + 1}))
        os.replace(str(tmp), str(self.path))
        return True


class HubAsk(ask.Ask):
    """Companion's Ask with the turn run here (turn.Runner) instead of the desktop's ask-claude."""

    def __init__(self, runner, counter):
        super().__init__(script=None, state_dir=str(runner.dir))
        self.runner, self.counter = runner, counter
        self.podcasts.env = runner.podcasts_env
        # What they follow and have heard, as it is now; the copy as it is when the sync fails. A turn under way syncs it
        self.podcasts.before = lambda: None if runner.running() else runner.sync()

    def state(self):
        look = super().state()
        if look and look.get("running") and not self.runner.running():
            turn.seal(self.dir)      # its end line was never written: the service stopped meanwhile
            look = super().state()
        return look

    def start(self, body):
        text = str(body.get("text") or "").strip()
        if not text:
            raise ask.AskError(400, "Nothing to ask")
        if len(text) > ask.TEXT_MAX:
            raise ask.AskError(413, "Too long")
        if self.runner.running():
            raise ask.AskError(409, "Claude is still on the last request")
        cid, look = self.current(), self.state()
        stale = not look or (not look["running"] and time.time() * 1000 - look["at"] > ask.FRESH_AFTER * 1000)
        name, resumed = None, False
        if body.get("fresh") is True or stale or not cid:
            cid = str(uuid.uuid4())
            first = text.split("\n")[0]
            name = first if len(first) <= ask.NAME_MAX else re.sub(r"\s+\S*$", "", first[:ask.NAME_MAX]) + "…"
        else:
            resumed = True
        self.allow()
        if not self.runner.start(cid, text, name, resumed):
            raise ask.AskError(409, "Claude is still on the last request")
        return {"id": cid, "hub": True}      # the page knows which machine answered (#5105)

    def allow(self):
        if not self.counter.take():
            raise ask.AskError(429, "The Hub's Ask Claude has had its %d requests today" % self.counter.limit)

    def cancel(self):
        self.runner.cancel()
        return {"ok": True}

    def _run(self, args):
        return 0, ""


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "nightdrive-hub-ask"
    # One request a connection, as Companion's. Kept open, a body that an answer (403, 404, 413, any GET) left unread
    # would be read as the next request, whose Tailscale-User-Login its sender wrote: tailscale serve cleans only the
    # outer request's headers, so anyone on the tailnet or a web page could ask as the owner (#4673)
    protocol_version = "HTTP/1.0"

    def log_message(self, fmt, *args):       # no request lines in the journal: they would only say "someone asked"
        pass

    def address_string(self):
        return "tailscale"

    def send(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def finish(self):
        """The answer goes out, then what the client still sends is read and thrown away before the socket closes. A
        refusal is answered with the body unread: closed right then, the client's write of it fails with a broken pipe,
        and it may never read the 403 (#5806). At most BODY_MAX and LINGER, so nobody refused holds a thread."""
        super().finish()
        end, left = time.monotonic() + LINGER, BODY_MAX
        try:
            self.connection.shutdown(socket.SHUT_WR)     # the client sees the answer's end now, not after the wait
            while left > 0 and (wait := end - time.monotonic()) > 0:
                self.connection.settimeout(wait)
                got = self.connection.recv(min(left, 65536))
                if not got:
                    break
                left -= len(got)
        except OSError:          # the client went away, or the time is up
            pass

    def allowed(self):
        login = self.headers.get("Tailscale-User-Login")
        if not login or login != self.server.owner:
            self.send(403, {"error": "Only the Hub's owner may ask"})
            return False
        return True

    def length(self):
        """The body's length, or None when it isn't said in one plain way (the Hub's _framing)."""
        said = self.headers.get_all("Content-Length") or ["0"]
        if self.headers.get("Transfer-Encoding") is not None or len(said) > 1:
            return None
        return int(said[0]) if re.fullmatch(r"[0-9]{1,18}", said[0]) else None

    def route(self):
        u = urlsplit(self.path)
        parts = [p for p in u.path.split("/") if p]
        if parts[:2] != ["api", "ask"]:
            return None, None
        return parts[2:], parse_qs(u.query)

    def do_GET(self):
        if not self.allowed():
            return
        parts, query = self.route()
        if parts is None:
            return self.send(404, {"error": "Not found"})
        a = self.server.ask
        if parts == ["state"]:
            return self.send(200, {"ask": a.state(), "hub": True,
                                   "limit": {"used": a.counter.used(), "max": a.counter.limit}})
        if parts and parts[0] == "files":
            return self.send(404, {"error": "No such file"})   # no tool here leaves one
        code, body = a.get(parts, query)
        self.send(code, body)

    def do_POST(self):
        if not self.allowed():
            return
        if self.headers.get("X-Companion") != "1":
            return self.send(403, {"error": "X-Companion: 1 is needed"})
        parts, _ = self.route()
        if parts is None:
            return self.send(404, {"error": "No such request"})
        n = self.length()
        if n is None:
            return self.send(400, {"error": "One Content-Length is needed, and no Transfer-Encoding"})
        if n > BODY_MAX:
            return self.send(413, {"error": "Too long"})
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self.send(400, {"error": "Not JSON"})
        code, out = self.server.ask.post(parts, body)
        self.send(code, out)


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def __init__(self, path, ask_, owner, peer=None):
        self.ask, self.owner = ask_, owner
        self.peer = TAILSCALED_UID if peer is None else peer
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, mode=0o700, exist_ok=True)
        if os.path.exists(path):
            os.unlink(path)
        super().__init__(path, Handler)

    def verify_request(self, request, client_address):
        # Only tailscaled: any other process on the machine (another user's, a container) is refused at the socket
        try:
            return peer_uid(request) == self.peer
        except OSError:
            return False

    def handle_error(self, request, client_address):
        # One line, not a traceback per client that went away mid-answer (a phone losing its connection)
        print("A request failed: %s" % (sys.exc_info()[1],), flush=True)

    def get_request(self):
        conn, _ = self.socket.accept()
        return conn, ("tailscale", 0)


def prepare(home, hub, hub_id=None):
    """The service's home: the apps it syncs, and joined to the Hub `ask on` named (joined.py; its first sync fetches
    all). None, or why it isn't: each turn tries again, and says so if it still isn't."""
    home = Path(home)
    plugins = home / ".cache/nightdrive/plugins"
    plugins.parent.mkdir(parents=True, exist_ok=True)
    plugins.write_text(PLUGINS)
    why = joined.ensure(home, hub, hub_id, env=turn.child_env(home, None))
    if why:
        print(why, flush=True)
    return why


def main(argv=None):
    p = argparse.ArgumentParser(prog="nightdrive-hub-ask")
    p.add_argument("--socket", required=True)
    p.add_argument("--hub", required=True, help="the Hub's address, which the copy syncs with")
    p.add_argument("--hub-id", default=None, help="the Hub's id, as the computer that ran ask on syncs with it")
    p.add_argument("--owner", required=True, help="the Tailscale login let in")
    p.add_argument("--claude", default=str(Path.home() / ".local/bin/claude"))
    p.add_argument("--limit", type=int, default=DAY_LIMIT, help="requests a day")
    p.add_argument("--model", default=None)
    a = p.parse_args(argv)
    home = Path.home()
    prepare(home, a.hub, a.hub_id)
    state = home / ".local/state/nightdrive/ask"
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    turn.seal(state)
    runner = turn.Runner(home, a.claude, state, model=a.model, hub=a.hub, hub_id=a.hub_id)
    srv = Server(a.socket, HubAsk(runner, Counter(home / ".local/state/nightdrive/hub-ask/count.json", a.limit)),
                 a.owner)
    print("Listening on %s for %s" % (a.socket, a.owner), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
