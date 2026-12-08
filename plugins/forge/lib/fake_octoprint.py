#!/usr/bin/env python3
"""A stand-in for OctoPrint's REST API, as much of it as Forge uses (#4466, #4468), for the tests and for trying Forge
without a printer: upload with print, /api/job with pause, resume and cancel, a file's last print, files listed, moved, deleted and printed later, /api/printer,
/api/connection, /api/settings' webcam and a snapshot. The printer is on, or switched on and not yet connected (--off). A job runs for JOB_SECONDS (env
FAKE_OCTOPRINT_SECONDS) and then is done. Answers follow OctoPrint 1.10's docs (docs.octoprint.org, REST API).

  fake_octoprint.py [PORT] [--key KEY] [--snapshot FILE] [--off]
  FORGE_OCTOPRINT_URL=http://127.0.0.1:5000 FORGE_OCTOPRINT_KEY=fake-key nightforge status
"""
import argparse
import email.parser
import email.policy
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

JOB_SECONDS = float(os.environ.get("FAKE_OCTOPRINT_SECONDS", "60"))


class Printer:
    """The printer's state: a file selected, printing, paused or done."""

    def __init__(self):
        self.lock = threading.Lock()
        self.files = {}
        self.folders = set()        # a folder stays when its last file goes
        self.selected = None
        self.started = None
        self.paused_at = None
        self.paused_total = 0.0
        self.state = "Operational"
        self.powered = True         # off: a connect fails
        self.finished = None        # the file of the job that ran to its end, still shown at 100 %
        self.prints = {}            # file -> its last print: {date, success, printTime}

    def elapsed(self):
        now = self.paused_at or time.time()
        return max(0.0, now - self.started - self.paused_total) if self.started else 0.0

    def tick(self):
        if self.state == "Printing" and self.elapsed() >= JOB_SECONDS:
            self.remember(True, JOB_SECONDS)
            self.state, self.started, self.finished = "Operational", None, self.selected

    def remember(self, success, seconds):
        self.prints[self.selected] = {"date": time.time(), "success": success, "printTime": seconds}

    def breaks(self, state="Offline after error"):
        """The printer switched off, or an error of its own, in the middle of a print."""
        with self.lock:
            self.tick()
            if self.started:
                self.remember(False, self.elapsed())
            self.state, self.started, self.paused_at, self.finished = state, None, None, None

    def entry(self, name):
        return {"name": name.rsplit("/", 1)[-1], "path": name, "prints": {"last": self.prints[name]} if name in self.prints else {}}

    def forget(self, name):
        """A file gone from its path; a job that was selected goes with it. Returns its bytes."""
        self.prints.pop(name, None)
        if self.selected == name:
            self.selected = self.finished = None
        return self.files.pop(name)

    def file_command(self, name, cmd):
        """Move, and select with print: as OctoPrint's server/api/files.py answers them."""
        if name not in self.files:
            return 404, {"error": "Not found"}
        if cmd["command"] == "move":
            to = cmd["destination"]
            if to in self.files:
                return 409, {"error": "File or folder does already exist"}
            if "/" in to and to.rsplit("/", 1)[0] not in self.folders:
                return 500, {"error": "Unknown error"}          # it makes no folder for a move
            self.files[to] = self.forget(name)
            return 201, {"name": to}
        if self.state != "Operational":
            return 409, {"error": "Printer is not operational, cannot directly start printing"}
        self.selected, self.finished = name, None
        self.state, self.started, self.paused_total, self.paused_at = "Printing", time.time(), 0.0, None
        return 204, None

    def job(self):
        with self.lock:
            self.tick()
            el = self.elapsed()
            sel = self.files.get(self.selected)
            return {
                "job": {"file": {"name": self.selected, "origin": "local", "size": sel and len(sel)},
                        "estimatedPrintTime": JOB_SECONDS if sel else None, "filament": None},
                "progress": {"completion": 100.0 * el / JOB_SECONDS if self.started else 100.0 if self.finished else None,
                             "filepos": int(len(sel) * el / JOB_SECONDS) if self.started else None, "printTime": int(el) if self.started else int(JOB_SECONDS) if self.finished else None,
                             "printTimeLeft": int(JOB_SECONDS - el) if self.started else None},
                "state": self.state,
            }


class Handler(BaseHTTPRequestHandler):
    printer = None
    key = None
    snapshot = None

    def log_message(self, *a):
        pass

    def reply(self, code, body=None, ctype="application/json"):
        data = b"" if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        self.send_response(code)
        if data:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def authorised(self):
        if self.headers.get("X-Api-Key") == self.key:
            return True
        self.reply(403, {"error": "Invalid API key"})
        return False

    def do_GET(self):
        p = self.printer
        if self.path.startswith("/webcam/"):
            # mjpg-streamer on the Pi takes no key.
            return self.reply(200, self.snapshot, "image/jpeg")
        if not self.authorised():
            return
        if self.path == "/api/job":
            return self.reply(200, p.job())
        if self.path.split("?")[0] == "/api/printer":
            with p.lock:
                p.tick()
                if p.state == "Offline":
                    return self.reply(409, {"error": "Printer is not operational"})
                flags = {"operational": True, "printing": p.state == "Printing", "paused": p.state == "Paused",
                         "ready": p.state == "Operational", "error": False}
                return self.reply(200, {"state": {"text": p.state, "flags": flags},
                                        "temperature": {"tool0": {"actual": 209.8, "target": 210.0},
                                                        "bed": {"actual": 60.1, "target": 60.0}}})
        path = self.path.split("?")[0]
        if path.startswith("/api/files/local"):
            name = path.removeprefix("/api/files/local").strip("/")
            with p.lock:
                p.tick()
                if name in p.files:
                    return self.reply(200, p.entry(name))
                below = sorted(n for n in p.files if n.startswith(name + "/"))
                if not name:
                    return self.reply(200, {"files": [p.entry(n) for n in sorted(p.files)]})
                if name in p.folders:
                    return self.reply(200, {"name": name, "type": "folder", "children": [p.entry(n) for n in below]})
        if self.path == "/api/settings":
            return self.reply(200, {"webcam": {"webcamEnabled": self.snapshot is not None, "webcams": [
                {"name": "classic", "snapshot": "/webcam/?action=snapshot"}]}})
        self.reply(404, {"error": "Not found"})

    def do_POST(self):
        p = self.printer
        if not self.authorised():
            return
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path == "/api/connection":
            if json.loads(body or b"{}").get("command") != "connect":
                return self.reply(400, {"error": "Unknown command"})
            with p.lock:
                if p.state == "Offline" and p.powered:
                    p.state = "Operational"
            return self.reply(204)
        if self.path == "/api/files/local":
            msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
                b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + body)
            fields, upload = {}, None
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                if name == "file":
                    upload = (part.get_filename(), part.get_payload(decode=True))
                else:
                    fields[name] = part.get_content().strip()
            if not upload:
                return self.reply(400, {"error": "No file included"})
            with p.lock:
                p.tick()
                if fields.get("print") == "true" and p.state in ("Printing", "Paused"):
                    return self.reply(409, {"error": "Printer is busy"})
                if p.state == "Offline":
                    # OctoPrint takes the file and prints nothing, without an error
                    fields = {}
                upload = ("/".join(filter(None, (fields.get("path"), upload[0]))), upload[1])
                p.files[upload[0]] = upload[1]
                if fields.get("path"):
                    p.folders.add(fields["path"])
                p.prints.pop(upload[0], None)
                if fields.get("select") == "true" or fields.get("print") == "true":
                    p.selected = upload[0]
                if fields.get("print") == "true":
                    p.state, p.started, p.paused_total, p.paused_at = "Printing", time.time(), 0.0, None
                    p.finished = None
            return self.reply(201, {"done": True, "files": {"local": {"name": upload[0], "origin": "local",
                                    "refs": {"resource": "/api/files/local/" + upload[0]}}}})
        if self.path.startswith("/api/files/local/"):
            with p.lock:
                p.tick()
                return self.reply(*p.file_command(self.path.removeprefix("/api/files/local/"), json.loads(body or b"{}")))
        if self.path == "/api/job":
            cmd = json.loads(body or b"{}")
            with p.lock:
                p.tick()
                c, action = cmd.get("command"), cmd.get("action", "toggle")
                if c == "pause" and p.state in ("Printing", "Paused"):
                    if action in ("pause", "toggle") and p.state == "Printing":
                        p.state, p.paused_at = "Paused", time.time()
                    elif action in ("resume", "toggle") and p.state == "Paused":
                        p.paused_total += time.time() - p.paused_at
                        p.state, p.paused_at = "Printing", None
                    return self.reply(204)
                if c == "cancel" and p.state in ("Printing", "Paused"):
                    p.remember(False, p.elapsed())
                    p.state, p.started, p.paused_at = "Operational", None, None
                    return self.reply(204)
            return self.reply(409, {"error": "Printer is not printing"})
        self.reply(404, {"error": "Not found"})


    def do_DELETE(self):
        p = self.printer
        if not self.authorised():
            return
        name = self.path.removeprefix("/api/files/local/")
        with p.lock:
            p.tick()
            if name not in p.files:
                return self.reply(404, {"error": "Not found"})
            if p.started and name == p.selected:
                return self.reply(409, {"error": "Trying to delete a file that is currently in use"})
            p.forget(name)
            self.reply(204)


def serve(port, key, snapshot=b"\xff\xd8\xff\xd9"):
    """Starts it in a thread; returns the server (server_address has the port when 0 was asked)."""
    Handler.printer, Handler.key, Handler.snapshot = Printer(), key, snapshot
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("port", type=int, nargs="?", default=5000)
    ap.add_argument("--key", default="fake-key")
    ap.add_argument("--snapshot")
    ap.add_argument("--off", action="store_true")
    a = ap.parse_args()
    snap = open(a.snapshot, "rb").read() if a.snapshot else b"\xff\xd8\xff\xd9"
    srv = serve(a.port, a.key, snap)
    if a.off:
        Handler.printer.state = "Offline"
    print("fake OctoPrint on http://127.0.0.1:%d" % srv.server_address[1], flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
