"""A Hub in memory on 127.0.0.1, for the client's tests (not a server to use).

CI has only this repo, not the Hub's (~/Projects/nightdrive-hub), so the tests that sync speak to this one. It keeps
the protocol's rules the client depends on (docs/protocol.md there): one version counter, base checked on every write
and deletion, the same content is no change whatever the base, tombstones, 409 with the Hub's state, changes in
pages, a changes request that waits for a write, uploads in pieces and reads from a byte on (protocol.md › Big files,
#3400). e2e_test.py runs the same syncs against the real Hub when its checkout is there.
"""
import hashlib
import json
import threading
import time
import unicodedata
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit


class Memory:
    def __init__(self):
        self.server_id = str(uuid.uuid4())
        self.version = 0
        self.files = {}     # (collection, path): {"version", "hash", "body", "deleted"}
        self.lock = threading.Condition()     # a write wakes a waiting changes request (protocol.md › Changes)
        self.page = 1000    # changes per page; a test sets it small to see paging
        self.refuse = set()     # paths answered 400 bad_name, as the real Hub does for a name it won't take
        self.closed = False     # stop(): a waiting request answers now, as a stopped Hub's connections end
        self.offsite = None     # Info's offsite: the Hub's copy off its machine (None: it has none)
        self.chunk = 8 << 20    # Info's uploads.chunk; None: a Hub from before uploads (whole writes only)
        self.uploads = {}       # id: {"coll", "path", "hash", "size", "data"}
        self.pieces = []        # (id, offset) of every piece received, for a test to see where a sync went on
        self.reads = []         # (path, offset) of every read of a file
        self.cut_pieces = None  # a number: after that many more pieces, every next one's connection breaks unanswered
        self.cut_read = None    # bytes: a read of a file sends this many of its body and breaks off
        self.away = False       # a cut network: new connections break unanswered, a waiting request stays open (#6074)
        self.garbage = set()    # collections whose changes are answered with a page that isn't JSON (a proxy's)
        self.read_hash = {}     # path: the Hub-Hash a read of it sends instead of its own (a hostile Hub, #4347)
        self.list_size = {}     # path: the size its changes row lists instead of its own (a hostile Hub, #5622)

    def lose(self, coll, path):
        """The live version's content lost (a disk fault): listed as damaged, a read 500, a 409 without content, and
        the same content sent again gives it back (protocol.md › Changes, #4916)."""
        with self.lock:
            self.files[(coll, path)]["lost"] = True


def lost_hash(f):
    """The hash a version made on f names as replaced_lost: f's, when its content is lost."""
    return f["hash"] if f and f.get("lost") and not f["deleted"] else None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    # Headers and body go out in two writes: with Nagle on, each answer waits ~40 ms for the client's delayed ACK
    disable_nagle_algorithm = True
    mem = None

    def log_message(self, *a):
        pass

    def handle(self):
        if not self.mem.away:
            super().handle()

    def send(self, status, body=b"", headers=None, ctype="application/octet-stream"):
        if isinstance(body, dict):
            body, ctype = json.dumps(body).encode(), "application/json"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Hub-Server", self.mem.server_id)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def state(self, status, f):
        if f is None:
            return self.send(status, b"", {"Hub-Version": "0"})
        if f["deleted"]:
            return self.send(status, b"", {"Hub-Version": str(f["version"]), "Hub-Deleted": "1"})
        if f.get("lost"):
            return self.send(status, b"", {"Hub-Version": str(f["version"]), "Hub-Hash": f["hash"],
                                           "Hub-Damaged": "1"})
        self.send(status, f["body"], {"Hub-Version": str(f["version"]), "Hub-Hash": f["hash"]})

    def do_GET(self):
        u = urlsplit(self.path)
        q = parse_qs(u.query)
        if u.path == "/v1/info":
            info = {"name": "Nightdrive Hub", "protocol": 1, "server": self.mem.server_id}
            if self.mem.chunk:
                info["uploads"] = {"chunk": self.mem.chunk}
            if self.mem.offsite:
                info["offsite"] = self.mem.offsite
            return self.send(200, info)
        if u.path == "/v1/collections":
            with self.mem.lock:
                names = sorted({k[0] for k in self.mem.files})
                return self.send(200, {"collections": [
                    {"name": n, "version": max(f["version"] for k, f in self.mem.files.items() if k[0] == n),
                     "files": sum(1 for k, f in self.mem.files.items() if k[0] == n and not f["deleted"])}
                    for n in names]})
        coll, _, rest = u.path[len("/v1/c/"):].partition("/")
        with self.mem.lock:
            if rest == "changes":
                if coll in self.mem.garbage:
                    return self.send(200, b"<html>Sign in</html>", ctype="text/html")
                since = int(q.get("since", ["0"])[0])
                deadline = time.monotonic() + int(q.get("wait", ["0"])[0])
                while True:
                    rows = sorted(((k[1], f) for k, f in self.mem.files.items()
                                   if k[0] == coll and f["version"] > since), key=lambda r: r[1]["version"])
                    left = deadline - time.monotonic()
                    if rows or left <= 0 or self.mem.closed:
                        self.close_connection = self.mem.closed
                        break
                    self.mem.lock.wait(left)
                page = rows[:self.mem.page]
                cursor = page[-1][1]["version"] if page else since
                return self.send(200, {"changes": [dict({"path": p, "version": f["version"], "hash": f["hash"],
                                                         "size": self.mem.list_size.get(p, len(f["body"])),
                                                         "deleted": f["deleted"]},
                                                        **({"replaced_lost": f["replaced_lost"]}
                                                           if f.get("replaced_lost") else {}))
                                                   for p, f in page],
                                       "cursor": cursor, "more": len(rows) > len(page),
                                       "damaged": [{"path": k[1], "version": f["version"], "hash": f["hash"],
                                                    "size": len(f["body"])}
                                                   for k, f in sorted(self.mem.files.items(),
                                                                      key=lambda kv: kv[1]["version"])
                                                   if k[0] == coll and f.get("lost") and not f["deleted"]]})
            path = unquote(rest[len("files/"):])
            f = self.mem.files.get((coll, path))
            if f is None:
                return self.send(404, {"error": "not_found", "message": "No such file"})
            if f["deleted"]:
                return self.state(410, f)
            if f.get("lost"):
                return self.send(500, {"error": "damaged", "message": "This file's content is lost on the Hub"})
            rng = self.headers.get("Range") if self.mem.chunk else None     # a Hub from before reads whole
            start = int(rng[len("bytes="):].rstrip("-")) if rng else 0
            self.mem.reads.append((path, start))
            if start >= len(f["body"]) and start:
                return self.send(416, {"error": "range", "message": "Past the end"})
            body = f["body"][start:]
            hdrs = {"Hub-Version": str(f["version"]), "Hub-Hash": self.mem.read_hash.get(path, f["hash"])}
            if rng:
                hdrs["Content-Range"] = "bytes %d-%d/%d" % (start, len(f["body"]) - 1, len(f["body"]))
            if self.mem.cut_read is not None and len(body) > self.mem.cut_read:
                # A read that breaks off: the whole length promised, a part of it sent, the connection gone
                cut, self.mem.cut_read = self.mem.cut_read, None
                self.send_response(206 if rng else 200)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Hub-Server", self.mem.server_id)
                for k, v in hdrs.items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body[:cut])
                self.wfile.flush()
                self.close_connection = True
                return
            self.send(206 if rng else 200, body, hdrs)

    def write(self, delete):
        u = urlsplit(self.path)
        coll, _, rest = u.path[len("/v1/c/"):].partition("/")
        path = unquote(rest[len("files/"):])
        base = int(parse_qs(u.query)["base"][0])
        body = b"" if delete else self.rfile.read(int(self.headers["Content-Length"]))
        if path in self.mem.refuse or unicodedata.normalize("NFC", path) != path:
            return self.send(400, {"error": "bad_name", "message": "refused"})
        with self.mem.lock:
            key = (coll, path)
            f = self.mem.files.get(key)
            h = hashlib.sha256(body).hexdigest()
            if delete:
                if f is None:
                    return self.send(404, {"error": "not_found", "message": "No such file"})
                if f["deleted"]:
                    return self.send(200, {"version": f["version"], "changed": False})
            elif f and not f["deleted"] and f["hash"] == h:
                f.pop("lost", None)     # sent again: the Hub has it back
                return self.send(200, {"version": f["version"], "hash": h, "size": len(body), "changed": False})
            if (f["version"] if f else 0) != base:
                return self.state(409, f)
            self.mem.version += 1
            self.mem.files[key] = {"version": self.mem.version, "hash": None if delete else h, "body": body,
                                   "deleted": delete, "replaced_lost": lost_hash(f)}
            self.mem.lock.notify_all()
            if delete:
                return self.send(200, {"version": self.mem.version, "changed": True})
            self.send(200, {"version": self.mem.version, "hash": h, "size": len(body), "changed": True})

    def do_PUT(self):
        if self.path.startswith("/v1/uploads/"):
            return self.piece()
        self.write(False)

    def do_POST(self):
        u = urlsplit(self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if u.path.startswith("/v1/uploads/") and u.path.endswith("/commit"):
            return self.commit(u.path.split("/")[3], int(parse_qs(u.query)["base"][0]))
        coll, _, rest = u.path[len("/v1/c/"):].partition("/")
        path = unquote(rest[len("uploads/"):])
        if unicodedata.normalize("NFC", path) != path:
            return self.send(400, {"error": "bad_name", "message": "refused"})
        h, size = self.headers["Hub-Hash"], int(self.headers["Hub-Size"])
        with self.mem.lock:
            up = next((k for k, x in self.mem.uploads.items()
                       if (x["coll"], x["path"], x["hash"]) == (coll, path, h)), None)
            if up is None:
                up = uuid.uuid4().hex
                known = next((f["body"] for f in self.mem.files.values() if f["hash"] == h), None)
                self.mem.uploads[up] = {"coll": coll, "path": path, "hash": h, "size": size,
                                        "data": bytearray(known or b"")}
            x = self.mem.uploads[up]
            self.send(200, {"upload": up, "received": len(x["data"]), "size": size, "chunk": self.mem.chunk})

    def piece(self):
        u = urlsplit(self.path)
        up = u.path.split("/")[3]
        offset = int(parse_qs(u.query)["offset"][0])
        if self.mem.cut_pieces is not None:
            if self.mem.cut_pieces <= 0:
                # The laptop's lid closed: the piece never arrives, and the connection is gone (every try, until
                # the test sets cut_pieces back to None)
                self.close_connection = True
                self.connection.shutdown(2)
                return
            self.mem.cut_pieces -= 1
        body = self.rfile.read(int(self.headers["Content-Length"]))
        with self.mem.lock:
            x = self.mem.uploads.get(up)
            if x is None:
                return self.send(404, {"error": "not_found", "message": "No such upload"})
            if offset != len(x["data"]):
                return self.send(409, {"error": "offset", "message": "Not where it ends", "received": len(x["data"])})
            if offset + len(body) > x["size"]:
                return self.send(400, {"error": "bad_request", "message": "Past its size"})
            x["data"] += body
            self.mem.pieces.append((up, offset))
            self.send(200, {"received": len(x["data"])})

    def commit(self, up, base):
        with self.mem.lock:
            x = self.mem.uploads.get(up)
            if x is None:
                return self.send(404, {"error": "not_found", "message": "No such upload"})
            body = bytes(x["data"])
            if len(body) != x["size"] or hashlib.sha256(body).hexdigest() != x["hash"]:
                if len(body) == x["size"]:
                    del self.mem.uploads[up]
                return self.send(400, {"error": "bad_request", "message": "Not the upload's hash or size"})
            key = (x["coll"], x["path"])
            f = self.mem.files.get(key)
            if f and not f["deleted"] and f["hash"] == x["hash"]:
                f.pop("lost", None)
                del self.mem.uploads[up]
                return self.send(200, {"version": f["version"], "hash": f["hash"], "size": len(body),
                                       "changed": False})
            if (f["version"] if f else 0) != base:
                # As a write's 409, without the content (it may be big)
                if f is None:
                    return self.send(409, b"", {"Hub-Version": "0"})
                if f["deleted"]:
                    return self.send(409, b"", {"Hub-Version": str(f["version"]), "Hub-Deleted": "1"})
                return self.send(409, b"", dict({"Hub-Version": str(f["version"]), "Hub-Hash": f["hash"]},
                                                **({"Hub-Damaged": "1"} if f.get("lost") else {})))
            del self.mem.uploads[up]
            self.mem.version += 1
            self.mem.files[key] = {"version": self.mem.version, "hash": x["hash"], "body": body, "deleted": False,
                                   "replaced_lost": lost_hash(f)}
            self.mem.lock.notify_all()
            self.send(200, {"version": self.mem.version, "hash": x["hash"], "size": len(body), "changed": True})

    def do_DELETE(self):
        self.write(True)


class TestHub:
    """start() → url; .mem is the Hub's content; stop()."""

    def __init__(self, port=0, host="127.0.0.1"):
        self.mem = Memory()
        self.handler = type("H", (Handler,), {"mem": self.mem})
        self.server = ThreadingHTTPServer((host, port), self.handler)
        self.server.daemon_threads = True
        self.url = "http://%s:%d" % (host, self.server.server_address[1])
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def replace(self):
        """Another Hub at the same address, empty, with an id of its own: the old one lost and set up again."""
        self.mem = self.handler.mem = Memory()

    def snapshot(self):
        """The Hub's content now, as a backup holds it (restore() puts it back)."""
        with self.mem.lock:
            return self.mem.server_id, self.mem.version, {k: dict(f) for k, f in self.mem.files.items()}

    def restore(self, snap, same_id=False):
        """The Hub put back from a backup: by `hub restore`, which gives it a new id, or by hand (same_id)."""
        mem = Memory()
        sid, mem.version, files = snap
        if same_id:
            mem.server_id = sid
        mem.files = {k: dict(f) for k, f in files.items()}
        self.mem = self.handler.mem = mem

    def live(self, coll="tasks"):
        """{path: body} of the live files."""
        return {k[1]: f["body"] for k, f in self.mem.files.items() if k[0] == coll and not f["deleted"]}

    def stop(self):
        with self.mem.lock:
            self.mem.closed = True
            self.mem.lock.notify_all()
        self.server.shutdown()
        self.server.server_close()
