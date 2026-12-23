"""Studio's control surface (#5726, protocol.md › Studio's control surface): an iPad's fingers to the song open in
Studio on this computer, and the song's changes back.

    GET  /api/studio/live    an event stream: the song's parts at once, then each change; open only while the page shows it
    POST /api/studio/live    {client, era, ops, held}: changes for the song, answered once Studio has made them
    POST /api/studio/open    opens Studio's window on this computer (#5727)

Studio's window listens on a Unix socket (plugins/studio/app/RemoteControl.qml) and checks every change itself
(remote.js), so nothing here knows what a synth's knob is. Each stream has a connection of its own there, and a page's
POSTs go through its stream's (`client`, told in the stream's first event): when the page goes, the connection does, and
Studio ends the drag it was in as one undo step.
"""
import json
import os
import secrets
import shutil
import socket
import struct
import subprocess
import threading

import access

SOCKET = os.path.join(access.RUNTIME, "nightdrive", "studio-remote.sock")
BIN = os.path.expanduser("~/.local/bin")    # where link.sh links it: a service's PATH may lack it (#3891)
PING = 15           # seconds between pings on a quiet stream, as the state's (server.KEEPALIVE)
RETRY = 1.0         # seconds between looks for a Studio that isn't open
ANSWER = 3.0        # seconds Studio has to answer a change before the page is told it didn't
PASSED = ("era", "ops", "held", "levels")   # what of a POST goes on to Studio


class Closed(Exception):
    """Studio isn't open, or didn't answer"""


class Stream:
    """One page's: what it is yet to be told. Only the newest of each part waits, so a page on a slow network gets the
    song as it is now, not every step on the way there"""

    def __init__(self):
        self.client = secrets.token_urlsafe(12)
        self.cond = threading.Condition()
        self.open, self.era, self.parts = False, None, {}
        self.whole, self.changed, self.levels = False, set(), None
        self.says = []
        self.knows = False      # it was told once whether Studio is open: not before a first look
        self.ended = False

    def told(self, era, parts):
        with self.cond:
            self.era = era
            self.parts.update(parts)
            self.changed.update(parts)
            if not self.open:
                self.open = self.whole = self.knows = True
            # An era alone (the song replaced by one just like it) is told too: changes for the old one are refused
            self.changed.add("era")
            self.cond.notify_all()

    def shut(self):
        """Studio closed: the page is told, unless it knows"""
        with self.cond:
            if self.open or not self.knows:
                self.open, self.era, self.parts, self.whole, self.levels = False, None, {}, True, None
                self.knows = True
                self.cond.notify_all()

    def loud(self, levels):
        with self.cond:
            self.levels = levels
            self.cond.notify_all()

    def said(self, text):
        """Something that went wrong in Studio, in its words: each is told, the last few on a slow network"""
        with self.cond:
            self.says = self.says[-3:] + [text]
            self.cond.notify_all()

    def next(self, timeout=PING):
        """[(event, data)] once there is something to tell, or a ping after `timeout` seconds without"""
        with self.cond:
            self.cond.wait_for(lambda: self.whole or self.changed or self.says or self.levels is not None
                               or self.ended, timeout)
            out = []
            if self.whole:
                out.append(("state", {"client": self.client, "open": self.open, "era": self.era, "parts": dict(self.parts)}))
            elif self.changed:
                out.append(("change", {"era": self.era, "parts": {k: self.parts[k] for k in self.changed if k in self.parts}}))
            if self.levels is not None:
                out.append(("levels", self.levels))
            out += [("say", {"text": s}) for s in self.says]
            self.whole, self.changed, self.levels, self.says = False, set(), None, []
            return out or [("ping", None)]

    def close(self):
        with self.cond:
            self.ended = True
            self.cond.notify_all()


class Wire(Stream):
    """A page's connection to Studio's window, looked for again while there is none"""

    def __init__(self, path):
        super().__init__()
        self.path = path
        self.conn, self.sending = None, threading.Lock()
        self.asked, self.answers, self.n = {}, {}, 0
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while not self.ended:
            conn = socket.socket(socket.AF_UNIX)
            try:
                conn.connect(self.path)
                # A window that hangs doesn't hold a POST for ever
                conn.setsockopt(socket.SOL_SOCKET, socket.SO_SNDTIMEO, struct.pack("ll", int(ANSWER), 0))
                with self.cond:
                    if self.ended:
                        return
                    self.conn = conn
                with conn.makefile("r", encoding="utf-8") as lines:
                    for line in lines:
                        self._heard(json.loads(line))
            except (OSError, ValueError, KeyError):
                pass
            finally:
                with self.cond:
                    self.conn = None
                    self.asked.clear()          # their POSTs hear that Studio closed
                    self.cond.notify_all()
                conn.close()
            self.shut()
            with self.cond:
                self.cond.wait_for(lambda: self.ended, RETRY)

    def _heard(self, m):
        if m["ev"] == "state":
            self.told(m["era"], m["parts"])
        elif m["ev"] == "levels":
            self.loud({k: m[k] for k in ("levels", "peak", "input") if k in m})
        elif m["ev"] == "say":
            self.said(m["text"])
        elif m["ev"] == "answer":
            with self.cond:
                if m.get("id") in self.asked:
                    self.answers[m["id"]] = m
                    self.cond.notify_all()

    def ask(self, body):
        """Studio's answer to a page's changes; Closed when there is none"""
        with self.cond:
            conn = self.conn
            if conn is None or not self.open:
                raise Closed("Studio isn't open")
            self.n += 1
            n = self.n
            self.asked[n] = True
        try:
            line = json.dumps(dict({k: body[k] for k in PASSED if k in body}, id=n), allow_nan=False) + "\n"
            with self.sending:
                conn.sendall(line.encode())
            with self.cond:
                self.cond.wait_for(lambda: n in self.answers or n not in self.asked, ANSWER)
                if n not in self.answers:
                    raise Closed("Studio closed" if n not in self.asked else "Studio didn't answer")
                return self.answers.pop(n)
        except OSError as e:
            # Half a line may have gone: the connection is of no more use, and a new one starts clean
            self._drop(conn)
            raise Closed("Studio didn't answer") from e
        finally:
            with self.cond:
                self.asked.pop(n, None)
                self.answers.pop(n, None)

    @staticmethod
    def _drop(conn):
        try:
            conn.shutdown(socket.SHUT_RDWR)     # wakes the reading thread, which closes it
        except OSError:
            pass

    def close(self):
        super().close()
        with self.cond:
            conn = self.conn
        if conn:
            self._drop(conn)


class Live:
    """The pages that have it open, by their `client`"""

    def __init__(self, path=SOCKET):
        self.path = path
        self.streams = {}

    def _stream(self):
        return Wire(self.path)

    def installed(self):
        """Whether this computer has Studio to control (its engine: plugin.conf's own test), or one is open (a branch's)"""
        return os.access(os.path.join(BIN, "nightstudio-engine"), os.X_OK) or os.path.exists(self.path)

    def open_studio(self):
        """POST open: its window started, or brought forward. (code, answer); the stream tells when it is there"""
        app = os.path.join(BIN, "nightstudio")
        if not self.installed() or not os.access(app, os.X_OK):
            return 400, {"error": "Studio isn't installed on this computer"}
        argv = [app, "open"]
        # In a scope of its own: a child of this service would go with it when Companion starts again
        if shutil.which("systemd-run"):
            argv = ["systemd-run", "--user", "--scope", "--collect", "--quiet", "--slice=app.slice", "--"] + argv
        try:
            subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError as e:
            return 500, {"error": f"Studio didn't open: {e}"}
        return 200, {"ok": True}

    def stream(self, handler):
        """GET: the event stream, on this request's thread until the page goes"""
        s = self._stream()
        self.streams[s.client] = s
        try:
            handler.send_response(200)
            for k, v in (("Content-Type", "text/event-stream"), ("Cache-Control", "no-cache"), ("X-Accel-Buffering", "no")):
                handler.send_header(k, v)
            handler.end_headers()
            while True:
                out = "".join(f"event: {event}\ndata: {'' if data is None else json.dumps(data, separators=(',', ':'))}\n\n"
                              for event, data in s.next())
                handler.wfile.write(out.encode())
                handler.wfile.flush()
        except OSError:         # the page went
            pass
        finally:
            self.streams.pop(s.client, None)
            s.close()

    def post(self, body):
        """POST: (code, answer). 409 with `gone` (no such stream: open it again) or `stale` (made for the song before)"""
        if not isinstance(body, dict):
            return 400, {"error": "Not a change"}
        s = self.streams.get(body.get("client")) if isinstance(body.get("client"), str) else None
        if s is None:
            return 409, {"error": "Open the stream again", "gone": True}
        try:
            got = s.ask(body)
        except Closed as e:
            return 503, {"error": str(e)}
        except ValueError:      # NaN or Infinity, which Python's JSON takes and Studio's doesn't
            return 400, {"error": "Not a number"}
        if got.get("error"):
            return (409, {"error": got["error"], "stale": True}) if got.get("stale") else (400, {"error": got["error"]})
        return 200, {"ok": True}
