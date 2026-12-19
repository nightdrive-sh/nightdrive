"""OctoPrint's REST API as a Forge driver (#4468; printer.py says what one answers)."""
import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from printer import STATUS, PrinterError

QUICK = 1.5                 # seconds for a question; an OctoPrint at home answers in a few hundredths
SLOW = 120                  # and for a file to go over
CONNECT = 30                # a printer just switched on restarts when it is connected to
MAX_PICTURE = 20 << 20
LOCAL = ("127.0.0.1", "localhost", "::1")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """The key goes to the address in the settings and nowhere else."""

    def redirect_request(self, *a):
        return None


# No proxy either: the printer is in the home network
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)


class Unreachable(PrinterError):
    pass


class Refused(PrinterError):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def temperature(t):
    if not isinstance(t, dict) or t.get("actual") is None:
        return None
    return {"actual": round(t["actual"]), "target": round(t.get("target") or 0)}


class OctoPrint:
    def __init__(self, url, key):
        self.url, self.key = url.rstrip("/"), key

    def call(self, method, path, body=None, ctype="application/json", timeout=QUICK):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        try:
            req = urllib.request.Request(self.url + path, data=body, method=method, headers={"X-Api-Key": self.key})
            if body is not None:
                req.add_header("Content-Type", ctype)
            with OPENER.open(req, timeout=timeout) as r:
                data = r.read()
            answer = json.loads(data) if data else {}
            return answer if isinstance(answer, dict) else {}
        except urllib.error.HTTPError as e:
            with e:
                if e.code in (401, 403):
                    raise Refused(e.code, "OctoPrint doesn't accept the API key: nightforge printer %s" % self.url) from None
                try:
                    why = json.loads(e.read(2000)).get("error")
                except (ValueError, AttributeError, OSError):
                    why = None
            raise Refused(e.code, "OctoPrint refused: %s" % (why or e.code)) from None
        except (ValueError, http.client.InvalidURL):
            raise PrinterError("that isn't OctoPrint: %s" % self.url) from None
        except (OSError, http.client.HTTPException):
            raise Unreachable("OctoPrint doesn't answer at %s" % self.url) from None

    def look(self):
        job = self.call("GET", "/api/job")
        return {**STATUS, **self.read_job(job, str(job.get("state") or ""))}

    def status(self):
        try:
            out = self.look()
            if out["state"] not in ("off", "error"):
                try:
                    t = self.call("GET", "/api/printer?exclude=sd,state").get("temperature") or {}
                    out.update(nozzle=temperature(t.get("tool0")), bed=temperature(t.get("bed")))
                except Refused:
                    pass            # 409: it went off in between
            return out
        except Unreachable:
            return dict(STATUS)
        except PrinterError as e:
            return {**STATUS, "state": "error", "message": str(e)}

    @staticmethod
    def read_job(job, text):
        low = text.lower()
        if low.startswith(("printing", "starting", "resuming", "finishing", "cancelling", "transferring", "sending")):
            state = "printing"
        elif low.startswith(("paused", "pausing")):
            state = "paused"
        elif low.startswith("operational"):
            state = "idle"
        elif low.startswith(("error", "offline after error", "offline (error", "closed with error", "unknown")):
            state = "error"
        else:
            state = "off"           # Offline, Closed, or still connecting
        progress = job.get("progress") or {}
        done = progress.get("completion")
        out = {"state": state, "message": text if state == "error" else None}
        busy = state in ("printing", "paused")
        if busy or (state == "idle" and done is not None and done >= 100):
            f = (job.get("job") or {}).get("file") or {}
            out.update(busy=busy, done=not busy, file=f.get("path") or f.get("name"), elapsed=progress.get("printTime"),
                       progress=round(done or 0.0, 1), left=progress.get("printTimeLeft") if busy else 0,
                       position=progress.get("filepos"), size=f.get("size"))
        return out

    def outcome(self, name, since):
        try:
            prints = self.call("GET", "/api/files/local/" + urllib.parse.quote(name)).get("prints") or {}
        except Refused as e:
            if e.code == 404:
                return None         # deleted there
            raise
        last = prints.get("last") or {}
        if not isinstance(last.get("date"), (int, float)) or last["date"] < since:
            return None
        return {"done": last.get("success") is True, "seconds": last.get("printTime"), "date": last["date"]}

    def connect(self):
        """OctoPrint connects by itself only when it starts, so a printer switched on later waits for this (#4466)."""
        self.call("POST", "/api/connection", {"command": "connect"})
        end = time.monotonic() + CONNECT
        while time.monotonic() < end:
            time.sleep(0.5)
            state = self.status()["state"]
            if state == "idle":
                return
        raise PrinterError("OctoPrint can't connect to the printer: is it switched on?")

    def ready(self):
        """Connected and free, or PrinterError says why not."""
        s = self.status()
        if s["state"] == "offline":
            raise Unreachable("OctoPrint doesn't answer at %s" % self.url)
        if s["busy"]:
            raise PrinterError("the printer is busy with %s" % (s["file"] or "another print"))
        if s["state"] != "idle":
            # A wrong key is an "error" too, and connecting tells it
            self.connect()

    def start(self, path, name):
        self.ready()
        self.upload(path, name, {"select": "true", "print": "true"})

    def upload(self, path, name, values):
        boundary = uuid.uuid4().hex
        fields = "".join('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (boundary, n, v)
                         for n, v in values.items())
        head = ('%s--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\n'
                'Content-Type: application/octet-stream\r\n\r\n' % (fields, boundary, os.path.basename(name)))
        with open(path, "rb") as f:
            body = head.encode() + f.read() + ("\r\n--%s--\r\n" % boundary).encode()
        self.call("POST", "/api/files/local", body, "multipart/form-data; boundary=" + boundary, timeout=SLOW)

    # --- A print that begins later (later.py) ---

    def send(self, path, name):
        self.upload(path, name, {"path": os.path.dirname(name)})        # OctoPrint makes the folder

    def file_call(self, method, name, body=None, query="", timeout=10):
        """False when there is no such file."""
        try:
            return self.call(method, "/api/files/local/" + urllib.parse.quote(name) + query, body, timeout=timeout) or True
        except Refused as e:
            if e.code == 404:
                return False
            raise

    def files(self, folder):
        found = self.file_call("GET", folder, query="?force=true")           # not a listing from before a rename
        return [c["name"] for c in found.get("children") or []] if found not in (True, False) else []

    def move(self, name, to):
        return bool(self.file_call("POST", name, {"command": "move", "destination": to}))

    def delete(self, name):
        return bool(self.file_call("DELETE", name))

    def run(self, name):
        try:
            return bool(self.file_call("POST", name, {"command": "select", "print": True}, timeout=SLOW))
        except Refused as e:
            if e.code == 409:
                return False        # it went off, or began something else
            raise

    def printed_since(self, since):
        def dates(entries):
            for e in entries or []:
                yield ((e.get("prints") or {}).get("last") or {}).get("date") or 0
                yield from dates(e.get("children"))
        return any(d >= since for d in dates(self.call("GET", "/api/files/local?recursive=true", timeout=SLOW).get("files")))

    def job_command(self, body, idle):
        try:
            self.call("POST", "/api/job", body, timeout=10)
        except Refused as e:
            raise PrinterError(idle) if e.code == 409 else e from None

    def pause(self):
        self.job_command({"command": "pause", "action": "pause"}, "nothing is printing")

    def resume(self):
        self.job_command({"command": "pause", "action": "resume"}, "nothing is paused")

    def stop(self):
        self.job_command({"command": "cancel"}, "nothing is printing")

    def camera_urls(self):
        """The still's addresses to try, in turn: OctoPrint 1.9+ lists its webcams, an older one has a snapshotUrl."""
        cam = self.call("GET", "/api/settings").get("webcam") or {}
        if cam.get("webcamEnabled") is False:
            return []
        urls = [c.get("snapshot") or (c.get("compat") or {}).get("snapshot") for c in cam.get("webcams") or []]
        url = next((u for u in urls if u), None) or cam.get("snapshotUrl")
        if not url:
            return []
        said, server = urllib.parse.urlsplit(url), urllib.parse.urlsplit(self.url)
        if said.hostname not in LOCAL or server.hostname in LOCAL:
            return [urllib.parse.urljoin(self.url + "/", url)]
        # The server's own view of its camera. OctoPi's haproxy puts it behind the server's address at /webcam/; a
        # plain OctoPrint (pip, a venv) has no proxy, so then the camera's own port and path on the server's host (#5489).
        host = "[%s]" % server.hostname if ":" in server.hostname else server.hostname
        try:
            port = said.port
        except ValueError:
            port = None
        own = urllib.parse.urlunsplit((said.scheme, host + (":%d" % port if port else ""), said.path or "/",
                                       said.query, ""))
        proxied = self.url + "/webcam/?action=snapshot"
        return [proxied] + ([own] if own != proxied else [])

    def camera(self):
        urls = [u for u in self.camera_urls() if u.startswith(("http://", "https://"))]
        if not urls:
            raise PrinterError("the printer has no camera")
        problem = None
        for url in urls:
            try:
                with OPENER.open(url, timeout=10) as r:      # without the key: a camera takes none
                    data = r.read(MAX_PICTURE)
            except (OSError, ValueError, http.client.HTTPException, socket.timeout):
                problem = "the camera doesn't answer"
                continue
            if data.startswith((b"\xff\xd8", b"\x89PNG")):
                return data
            problem = "the camera doesn't answer with a picture"
        raise PrinterError(problem)
