"""Made-up podcasts for the tests: a web server on 127.0.0.1 with their feeds and a directory as Apple's, and a device
that runs the podcasts command in its own throwaway home."""
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from email.utils import formatdate
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

CLI = str(Path(__file__).resolve().parent / "cli.py")


def item(n, days=1.0, title=None, secs=1800, url=None):
    return ('<item><title>%s</title><guid>guid-%s</guid><pubDate>%s</pubDate><itunes:duration>%d</itunes:duration>'
            '<description>About %s.</description><enclosure url="%s" type="audio/mpeg"/></item>'
            % (title or "Episode %s" % n, n, formatdate(time.time() - days * 86400), secs, n, url or "https://cdn.example.com/%s.mp3" % n))


def rss(title, *items):
    return ('<?xml version="1.0"?><rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
            '<title>%s</title><itunes:author>Mill Lane</itunes:author><description>All about it.</description>'
            '<itunes:image href="https://cdn.example.com/cover.jpg"/>%s</channel></rss>' % (title, "".join(items))).encode()


def fake_claude(folder, *podcasts, say=None):
    """A `claude` in FOLDER, for PATH: it keeps what it was given (argv and stdin, as JSON) in FOLDER/asked and names
    these (title, maker, why), or says SAY as it is."""
    answer = say if say is not None else "Here:\n```json\n%s\n```" % json.dumps(
        {"podcasts": [dict(zip(("title", "maker", "why"), p)) for p in podcasts]})
    path = Path(folder) / "claude"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!%s\nimport json, sys\njson.dump([sys.argv[1:], sys.stdin.read()], open(%r, 'w'))\nprint(%r)\n" % (
        sys.executable, str(path.parent / "asked"), json.dumps({"result": answer, "is_error": False})))
    path.chmod(0o755)


class Feeds:
    def __init__(self):
        self.pages, self.asked, self.directory, me = {}, [], [], self
        self.files = {}         # path: bytes, given in pieces (Range) as a podcast's server gives its episodes
        self.whole = set()      # those of them it gives only whole
        self.cuts = {}          # path: [bytes sent before the connection breaks, for each of its next replies]
        self.ranges = []        # (path, the Range asked)

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                me.asked.append(self.path)
                u = urlsplit(self.path)
                if u.path in me.files:
                    return self.piece(u.path, me.files[u.path])
                body = me.pages.get(u.path)
                if u.path in ("/search", "/lookup"):
                    q = parse_qs(u.query)
                    body = json.dumps({"results": [
                        r for r in me.directory if u.path == "/search" or str(r["collectionId"]) == q["id"][0]]}).encode()
                self.send_response(404 if body is None else 200)
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                self.wfile.write(body or b"")

            def piece(self, path, data):
                asked = self.headers.get("Range") or ""
                me.ranges.append((path, asked))
                at = int(asked[6:].partition("-")[0]) if asked and path not in me.whole else 0
                self.send_response(206 if asked and path not in me.whole else 200)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(len(data) - at))
                if asked and path not in me.whole:
                    self.send_header("Content-Range", "bytes %d-%d/%d" % (at, len(data) - 1, len(data)))
                self.end_headers()
                cut = me.cuts.get(path)
                self.wfile.write(data[at:at + cut.pop(0)] if cut else data[at:])
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def put(self, name, *items, title=None):
        """A feed at NAME.xml; its address."""
        self.pages["/%s.xml" % name] = rss(title or name.capitalize(), *items)
        return "%s/%s.xml" % (self.url, name)

    def list(self, name, number):
        """The feed in the directory."""
        self.directory.append({"collectionId": number, "collectionName": name.capitalize(), "artistName": "Mill Lane",
                               "feedUrl": "%s/%s.xml" % (self.url, name), "trackCount": 3, "primaryGenreName": "Food",
                               "artworkUrl600": "https://cdn.example.com/600.jpg"})

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Listener:
    """The podcasts command in a home (a hub test's devices.Device, or one's env)."""

    def __init__(self, env, feeds):
        self.env = {**env, "NIGHTDRIVE_PODCASTS_DIRECTORY": feeds.url,
                    "NIGHTDRIVE_PODCASTS_TEST_LOCAL": "1", "NIGHTDRIVE_HOST": os.path.basename(env["HOME"])}

    def run(self, *args):
        return subprocess.run([sys.executable, CLI, *map(str, args)], env=self.env, capture_output=True, text=True,
                              timeout=60)

    def __call__(self, *args, ok=True):
        """The command's JSON."""
        r = self.run(*args, "--json")
        if ok and r.returncode:
            raise AssertionError("podcasts %s: %s%s" % (args, r.stdout, r.stderr))
        return json.loads(r.stdout)

    def bus(self):
        """Stands for the signal bus from now on; signals() gives what came. In /tmp: a socket's path may be 107 bytes."""
        run = tempfile.mkdtemp(prefix="sig", dir="/tmp")
        os.mkdir(os.path.join(run, "nightdrive"))
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sock.bind(os.path.join(run, "nightdrive/emit.sock"))
        self.sock.setblocking(False)
        self.env["XDG_RUNTIME_DIR"] = run

        def close():
            self.sock.close()
            shutil.rmtree(run, ignore_errors=True)
        return close

    def signals(self):
        out = []
        while True:
            try:
                out.append(json.loads(self.sock.recv(1 << 16)))
            except BlockingIOError:
                return out

    def titles(self, *args):
        return [e["title"] for e in self(*args)]
