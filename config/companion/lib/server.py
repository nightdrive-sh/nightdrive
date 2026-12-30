"""The companion's server: the web app's files and its API (protocol.md), on 127.0.0.1:access.PORT for tailscaled alone;
`tailscale serve` puts it on the tailnet over HTTPS (who gets in: access.py; its entry there: tailserve.py). One thread looks at the desktop and keeps
the state (state.py); each page open holds a Server-Sent Events stream that gets the whole state when it changes.
"""
import json
import os
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, unquote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import access
import calendarview
import cards
import forgeview
import control
import inbox
import linger
import mapsfiles
import media
import mic
import mic_socket
import noteview
import pagepolicy
import podcastsview
import pictures
import devices
import push
import pushwatch
import readerview
import recorderview
import sends
import sharedjs
import sleepsave
import state
import studioview
import tailserve
import taskruns
import todayview
import webfiles
try:
    import taskview
except ImportError:     # a copy of Companion without the repo's Tasks beside it (the app's simulator tests)
    taskview = None

KEEPALIVE = 15      # seconds between pings on a quiet event stream: the page reconnects when they stop
FRESH_WAIT = 5      # seconds a page opening the stream waits for a look made after it came, before the last one
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "web")
MAX_BODY = 64 * 1024  # bytes a request's body may have: a send is at most control.MAX_TEXT characters
NOTE_BODY = 4 * 1024 * 1024     # a note's save: its whole text (noteview.TEXT_MAX characters)
EDIT_BODY = 1024 * 1024         # a task's note and the one it was written from (taskview.NOTE_MAX characters each)
ATTACH_BODY = 12 * 1024 * 1024  # a new task's picture in base64 (taskview.PICTURE_MAX, #4416)
PICTURE_BODY = 12 * 1024 * 1024  # a message's picture in base64 (pictures.PICTURE_MAX, #4793)
# The page's files, hashed for the app's copy (webfiles.py); its version is the state's `web`
WEBFILES = webfiles.WebFiles(WEB, pagepolicy.HEADERS, more=mapsfiles.available)


class State(state.State):
    """The state, with web/'s stamp: the page offers to reload when it changes (webfiles.py)"""
    def web(self):
        return WEBFILES.version()


class Handler(linger.Linger, BaseHTTPRequestHandler):
    server_version = "NightdriveCompanion"
    state: State = None
    owner: access.Owner = None
    port = 0                # the demo's, for its Host check

    def setup(self):
        # Each small write at once: Studio's control surface sends several a second, and Nagle's algorithm holds one back
        # until the last one's acknowledgement, up to 40 ms (#5726). Not on the old Unix socket, which knows no such option
        self.disable_nagle_algorithm = self.request.family == socket.AF_INET
        # The request's own from here to its end: a test puts a new State on the class while the last one's event stream is
        # still closing, and that stream's watch(-1) taken off the new one stopped its looks (#5749)
        self.state = type(self).state
        super().setup()

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        for k, v in pagepolicy.HEADERS.items():
            self.send_header(k, v)
        super().end_headers()

    def _allowed(self):
        if self.state.demo:
            return access.allowed_demo(self.headers, self.port)
        return access.allowed_tailnet(self.headers, self.owner)

    def do_GET(self):
        if not self._allowed():
            return self._send(403, {"error": "Only this computer's own Tailscale user"})
        path = self.path.split("?")[0]
        if path != "/api/events" and self.state.devices:    # the stream counts itself (_events)
            self.state.devices.touched(self.headers)         # a device that only GETs (curl) is seen too
        if path == "/api/state":
            return self._send(200, self.state.json.encode())
        if path == "/api/push":
            return self._send(*push.api(self.state.push, "GET", None))      # the VAPID key, for the app's relay (#4361)
        if path == "/api/places":       # the circles the app watches (placesapi.py, #5790)
            return self._send(*self.state.places.get())
        if path == "/api/presets":
            return self._send(200, control.presets())
        if path == "/api/events":
            # the app's page, ready to be the computer's microphone, gets its commands on its stream (mic.py)
            query = parse_qs(self.path.partition("?")[2])
            return self._events(None if self.state.demo else mic.device_id((query.get("mic") or [None])[0]))
        parts = path.strip("/").split("/")
        if len(parts) == 4 and parts[:2] == ["api", "sessions"] and parts[3] in ("log", "permission"):
            ses = self.state.sessions
            try:
                # permission: the request whole, for Review before its Allow (permission.py)
                if parts[3] == "log":
                    return self._send(200, self.state.named.lines("session:" + parts[2], ses.log(parts[2])))
                return self._send(200, ses.request(ses.window(parts[2])))
            except ValueError as e:
                return self._send(404, {"error": str(e)})
        if parts[:2] == ["api", "named"]:
            # a picture Claude names in a conversation, by the ID its line came with, never a path (namedpics.py, #6024)
            code, body, ctype = self.state.named.get(parts[2:], parse_qs(self.path.partition("?")[2]))
            return self._cover(body, ctype) if ctype else self._send(code, body)
        if parts[:2] == ["api", "inbox"]:
            return self._inbox(parts[2:])
        if parts[:2] == ["api", "notes"]:
            # the Notes view's (noteview.py): the list, a search, a note, a picture in one
            code, body, ctype = noteview.get(self.state.noteview, parts[2:], parse_qs(self.path.partition("?")[2]))
            return self._send(code, body, ctype or "application/json")
        if parts[:2] == ["api", "calendar"]:
            # today's and tomorrow's events (calendarview.py); {installed: false} without the Calendar plugin
            return self._send(*calendarview.get(self.state.calendarview, parts[2:]))
        if parts[:2] == ["api", "today"]:
            # the day's review as the desktop's Today has it (todayview.py, #6026)
            return self._send(*todayview.get(self.state.todayview, parts[2:], parse_qs(self.path.partition("?")[2])))
        if parts[:2] == ["api", "ask"]:
            # Ask Claude's conversation, its result cards and a card's file (ask.py)
            code, body = self.state.ask.get(parts[2:], parse_qs(self.path.partition("?")[2]))
            if code == 200 and isinstance(body, tuple):
                return media.send(self, *body)
            return self._send(code, body)
        if parts[:2] == ["api", "cards"]:
            # a confirmation card whole, for the phone to show before its Allow (cards.py)
            return self._send(*self.state.cards.get(parts[2:]))
        if parts[:2] == ["api", "deck"]:
            # what Deck plays, the Deck view's library, search, queue and speakers, covers (deckapi.py)
            code, body, ctype = self.state.deck.get(parts[2:], parse_qs(self.path.partition("?")[2]))
            return self._cover(body, ctype) if ctype else self._send(code, body)
        if parts[:2] == ["api", "studio"]:
            if parts[2:] == ["live"]:
                return self.state.studiolive.stream(self)      # Studio's control surface (studiolive.py, #5726)
            # the Studio view's songs, every computer's from the Hub's folder, and one to play (studioview.py, #5328)
            if len(parts) == 2:
                songs = studioview.demo(time.time()) if self.state.demo else studioview.songs()
                return self._send(200, dict(songs, control=self.state.studiolive.installed()))
            path = studioview.file(parts[2:])
            return media.send(self, path, "audio/mp4") if path else self._send(404, {"error": "No such song"})
        if parts[:2] == ["api", "forge"]:
            # the Forge page's camera still and the print's picture, through `nightforge` (forgeview.py, #5499)
            code, body, ctype = forgeview.get(self.state.forge, parts[2:])
            return self._send(code, body, ctype) if ctype else self._send(code, body)
        if parts[:2] == ["api", "recorder"]:
            # the Recorder view's recordings, a transcript, a recording's sound (recorderview.py, #5511)
            code, body = recorderview.get([unquote(p) for p in parts[2:]], self.state.demo, time.time())
            return media.send(self, *body) if isinstance(body, tuple) else self._send(code, body)
        if parts[:2] == ["api", "podcasts"]:
            # the Podcasts view's lists, a search, a podcast looked at, a cover (podcastsview.py, #5741)
            code, body = podcastsview.get(parts[2:], parse_qs(self.path.partition("?")[2]), self.state.podcasts)
            if isinstance(body, bytes):
                return self._send(code, body, "image/svg+xml")          # the demo's covers
            return media.send(self, *body) if isinstance(body, tuple) else self._send(code, body)
        if parts[:2] == ["api", "maps"]:
            # the Maps view's own places: Home, Work and Favourites (mapsview.py, #6020)
            return self._send(*self.state.maps.get(parts[2:], parse_qs(self.path.partition("?")[2])))
        if parts[:2] == ["api", "reader"]:
            # the Reader view's stories, an article's text, a picture from Reader's cache (readerview.py, #5420)
            code, body = readerview.get(parts[2:], parse_qs(self.path.partition("?")[2]), self.state.demo, time.time())
            return media.send(self, *body) if isinstance(body, tuple) else self._send(code, body)
        if parts == ["api", "tasks"] and self.state.taskview:
            # the Tasks view's (taskview.py); ?since=VERSION answers {same: true} when nothing changed
            since = (parse_qs(self.path.partition("?")[2]).get("since") or [None])[0]
            return self._send(200, self.state.taskview.read(since))
        if parts == ["api", "tasks", "live"] and self.state.tasklive:
            # what only this computer knows of them, for Needs you (tasklive.py, #4198)
            try:
                return self._send(200, self.state.tasklive.read())
            except (OSError, ValueError, subprocess.SubprocessError) as e:
                return self._send(500, {"error": f"Tasks didn't answer: {e}"})
        if len(parts) == 4 and parts[:2] == ["api", "tasks"] and parts[3] == "thread":
            # its session's conversation, for its page in the Tasks view (#4199)
            try:
                got = self.state.tasks.task_thread(parts[2])
                return self._send(200, dict(got, thread=self.state.named.lines("task:" + parts[2], got["thread"])))
            except (ValueError, OSError, subprocess.SubprocessError) as e:
                return self._send(404, {"error": str(e)})
        if len(parts) == 4 and parts[:2] == ["api", "pm"] and parts[3] == "thread":
            # a project manager's conversation, for its page in the Tasks view (#4982)
            try:
                ref = unquote(parts[2])
                got = self.state.tasks.pm_thread(ref)
                return self._send(200, dict(got, thread=self.state.named.lines("pm:" + ref, got["thread"])))
            except (ValueError, OSError, subprocess.SubprocessError) as e:
                return self._send(404, {"error": str(e)})
        if parts == ["api", "tasks", "done"] and self.state.taskview:
            # which of the numbers in a conversation are done, those the view's answer leaves out too (#6369)
            asked = (parse_qs(self.path.partition("?")[2]).get("n") or [""])[0]
            return self._send(200, {"done": self.state.taskview.done_of(asked.split(","))})
        if len(parts) == 3 and parts[:2] == ["api", "tasks"]:
            # a task's number and whether it is done, for its Done button (a run's view, an Inbox message's #N)
            try:
                got = self.state.tasks.task(parts[2])
                # row: it whole, for its page when the view's own answer leaves it out (done long ago, #6058)
                return self._send(200, dict(got, row=self.state.taskview.row(int(parts[2])) if self.state.taskview else None))
            except (ValueError, OSError, subprocess.SubprocessError) as e:
                return self._send(404, {"error": str(e)})
        if path == "/api/app/manifest":
            return self._send(200, WEBFILES.manifest())
        if path.startswith("/fonts/"):
            return self._font(path.split("/")[-1])
        self._static(path)

    def _inbox(self, parts):
        """GET /api/inbox (the list), /api/inbox/ID (a message whole), /api/inbox/ID/files/NAME (one of its files)."""
        box = self.state.inbox
        try:
            if not parts:
                # ?since=VERSION answers {same: true} while nothing changed: the page looks every few seconds;
                # ?archived=1 the archive, ?q=WORDS those with every word (the sidebar and the search, #4256)
                q = parse_qs(self.path.partition("?")[2])
                return self._send(200, box.list((q.get("since") or [None])[0], (q.get("archived") or [""])[0] == "1",
                                                (q.get("q") or [""])[0]))
            if len(parts) == 1:
                return self._send(200, box.show(parts[0]))
            if len(parts) == 3 and parts[1] == "files":
                path, ctype = box.file(parts[0], unquote(parts[2]))
                # ?as=m4a: audio Safari can't play (Ogg), converted; ranges either way, for <audio>/<video> (media.py)
                if parse_qs(self.path.partition("?")[2]).get("as") == ["m4a"]:
                    path, ctype = media.as_m4a(path, ctype), "audio/mp4"
                return media.send(self, path, ctype)
        except (inbox.InboxError, media.MediaError) as e:
            return self._send(404, {"error": str(e)})
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            return self._send(500, {"error": f"Inbox didn't answer: {e}"})
        return self._send(404, {"error": "Not found"})

    def _static(self, path):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        # The desktop's own code, shared as ES modules (sharedjs.py, #4198)
        if rel in sharedjs.FILES:
            data = sharedjs.served(rel)
            return self._send(200, data, webfiles.content_type(rel)) if data else self._send(404, {"error": "Not found"})
        # Maps' own map (mapsfiles.py, #6020)
        if rel in mapsfiles.FILES:
            data = mapsfiles.served(rel)
            return self._send(200, data, webfiles.content_type(rel)) if data else self._send(404, {"error": "Not found"})
        full = os.path.realpath(os.path.join(WEB, rel))
        if not full.startswith(WEB + os.sep) or not os.path.isfile(full):
            return self._send(404, {"error": "Not found"})
        with open(full, "rb") as f:
            self._send(200, f.read(), webfiles.content_type(full))

    def _cover(self, data, ctype):
        """A cover, or a picture Claude named, by its address, which changes with it: kept by the page's browser"""
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, max-age=86400")
        self.end_headers()
        self.wfile.write(data)

    def _font(self, name):
        path = WEBFILES.font(name)
        if not path:
            return self._send(404, {"error": "No such font"})
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", webfiles.FONT_TYPES[os.path.splitext(path)[1]])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=604800")
        self.end_headers()
        self.wfile.write(data)

    def _node(self):
        """The device's Tailscale node, "" when it can't be told (devices.py)"""
        d = self.state.devices
        return ((d and d.node(devices.client_addr(self.headers))) or {}).get("device", "")

    def _events(self, device=None):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        seen = 0        # version 0 is before the first look ("{}"): the page would take it for no sessions (#5954)
        came = time.time()
        self.state.watch(1)
        dev = self.state.devices and self.state.devices.opened(self.headers)
        m, fr = self.state.mic, dev and self.state.front
        asked = 0       # the last question of what is in front sent on this stream (front.py)
        token = m.open(device) if device else None
        try:
            with self.state.cond:        # the desktop as it is now, not as it was when the last page went
                self.state.cond.wait_for(lambda: self.state.built >= came, timeout=FRESH_WAIT)
            while True:
                with self.state.cond:
                    if self.state.version == seen and not m.pending(device, token) \
                            and not (fr and fr.pending(dev, asked)):
                        self.state.cond.wait(KEEPALIVE)
                    version, text = self.state.version, self.state.json
                    commands = m.take(device, token)
                    asks = fr.pending(dev, asked) if fr else []
                for q in asks:
                    asked = q["id"]
                    self.wfile.write(f"event: front\ndata: {json.dumps(q)}\n\n".encode())
                for c in commands:
                    self.wfile.write(f"event: mic\ndata: {json.dumps(c)}\n\n".encode())
                if version != seen:
                    seen = version
                    self.wfile.write(f"event: state\ndata: {text}\n\n".encode())
                elif not commands and not asks:
                    self.wfile.write(b"event: ping\ndata:\n\n")    # an event, not a comment: the page sees it
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            if device:
                m.close(device, token)
            if dev:
                self.state.devices.closed(dev)
            self.state.watch(-1)

    def do_POST(self):
        if not self._allowed():
            return self._send(403, {"error": "Only this computer's own Tailscale user"})
        if self.headers.get("X-Companion") != "1":
            return self._send(403, {"error": "Missing X-Companion header"})
        if self.state.devices:       # a device that only POSTs is seen (and warned about when new) too, as on GET
            self.state.devices.touched(self.headers)
        if self.path.split("?")[0] == "/api/recorder/upload":
            # a recording the app made, an m4a, taken in by Recorder when there is no Hub (recorderview.py, #5511)
            if self.state.demo:
                return self._send(409, {"error": "This is the demo"})
            q = parse_qs(self.path.partition("?")[2])
            size = self.headers.get("Content-Length") or ""
            return self._send(*recorderview.upload((q.get("device") or [""])[0], (q.get("name") or [""])[0],
                                                   int(size) if size.isdigit() else 0, self.rfile))
        try:
            n = int(self.headers.get("Content-Length") or 0)
            most = (NOTE_BODY if self.path.startswith(("/api/notes/", "/api/maps/")) else
                    ATTACH_BODY if self.path.split("?")[0] == "/api/tasks/attach" else
                    PICTURE_BODY if self.path.split("?")[0] == "/api/pictures" else
                    EDIT_BODY if self.path.split("?")[0] == "/api/tasks/edit" else MAX_BODY)
            if not 0 <= n <= most:
                return self._send(413, {"error": "Too long"})
            body = json.loads(self.rfile.read(n) or b"null") if n else None
        except ValueError:
            return self._send(400, {"error": "The body isn't JSON"})
        parts = self.path.split("?")[0].strip("/").split("/")[1:]   # after "api"
        if parts == ["studio", "live"]:
            # an iPad's fingers on the song open in Studio (studiolive.py, #5726)
            return self._send(*self.state.studiolive.post(body))
        if parts == ["studio", "open"]:
            return self._send(*self.state.studiolive.open_studio())
        if parts[:1] == ["forge"]:
            # the Forge page's Pause, Go on, Stop and Cancel: `nightforge`'s own commands (forgeview.py, #5499)
            return self._send(*forgeview.post(self.state.forge, parts[1:], body))
        if (len(parts) == 3 and parts[0] == "tasks" and parts[2] in ("say", "accept", "land", "later", "do")
                or parts == ["tasks", "undo"]):
            # a task page's message to its session and its buttons that are the computer's (#4199), an added card's
            # Do task and Undo (#4484): `tasks`'s answer
            try:
                if parts[1] == "undo":
                    return self._send(200, self.state.tasks.undo_added((body or {}).get("sids")
                                                                       if isinstance(body, dict) else None))
                if parts[2] == "do":
                    return self._send(200, self.state.tasks.task_do(parts[1]))
                if parts[2] != "say":
                    try:
                        return self._send(200, self.state.tasks.task_act(parts[1], parts[2]))
                    finally:
                        if self.state.tasklive:
                            self.state.tasklive.forget()
                return self._send(200, self.state.tasks.task_say(parts[1], (body or {}).get("text", "")
                                                                 if isinstance(body, dict) else ""))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except (OSError, subprocess.SubprocessError) as e:
                return self._send(500, {"error": f"It didn't work: {e}"})
        if len(parts) == 3 and parts[0] == "pm" and parts[2] == "say":
            # a message to a project's manager from its page in the Tasks view (#4982): `tasks pm say`'s answer
            try:
                return self._send(200, self.state.tasks.pm_say(unquote(parts[1]), (body or {}).get("text", "")
                                                               if isinstance(body, dict) else ""))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except (OSError, subprocess.SubprocessError) as e:
                return self._send(500, {"error": f"It didn't work: {e}"})
        if parts == ["pictures"]:
            # a picture sent with a message (#4793): kept where Claude reads it, its path for the message (pictures.py)
            try:
                return self._send(200, self.state.pictures.keep(body))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except (OSError, subprocess.SubprocessError) as e:
                return self._send(500, {"error": f"It didn't work: {e}"})
        if len(parts) == 4 and parts[:2] == ["tasks", "quick"] and parts[3] == "done" and self.state.tasklive:
            # a quick task's ✓ in the Tasks view (#4493): `tasks quick done`
            try:
                return self._send(200, self.state.tasklive.quick_done(parts[2]))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except (OSError, subprocess.SubprocessError) as e:
                return self._send(500, {"error": f"It didn't work: {e}"})
        if len(parts) == 2 and parts[0] == "reader":
            # a story's mark from the Reader view: read, Saved, Read later (readerview.py, #5420)
            return self._send(*readerview.post(parts[1], body, self.state.demo))
        if parts[:1] == ["maps"]:
            # a place saved, changed or removed in the Maps view (mapsview.py, #6020)
            return self._send(*self.state.maps.post(parts[1:], body))
        if parts[:1] == ["podcasts"]:
            # a subscription, Up Next, an episode heard, from the Podcasts view (podcastsview.py, #5741)
            return self._send(*podcastsview.post(parts[1:], body, self.state.podcasts))
        if len(parts) == 2 and parts[0] == "notes":
            return self._send(*noteview.post(self.state.noteview, parts[1], body))
        if parts == ["push", "subscribe"]:
            # its Tailscale node beside it: the one its page's stream has (front.py)
            return self._send(*push.api(self.state.push, self.command, body, self._node()))
        if parts == ["front"]:
            # what the page has in front, asked on its stream before a push (front.py, #6092)
            try:
                if self.state.front:
                    self.state.front.answer(self._node(), body)
                return self._send(200, {"ok": True})
            except ValueError as e:
                return self._send(400, {"error": str(e)})
        if parts[:1] in (["deck"], ["vnc"], ["ask"], ["cards"], ["remind"], ["places"]):
            # Deck's controls, the Deck view's play, queue, seek, speaker and volume (deckapi.py); vncshare.py's screen;
            # a request to Ask Claude, its Stop (ask.py); a confirmation card's Allow or Deny (cards.py); a reminder's
            # Done or Later from the phone's notification (remindapi.py); where the phone came or went (placesapi.py)
            code, answer = getattr(self.state, parts[0]).post(parts[1:], body)
            self.state.wake.set()
            return self._send(code, answer)
        if len(parts) == 3 and parts[0] == "inbox" and parts[2] == "press":
            return self._press(parts[1], body if isinstance(body, dict) else {})
        if parts in (["tasks", "add"], ["tasks", "edit"], ["tasks", "attach"], ["tasks", "step"]) and self.state.taskview:
            return self._taskview(parts[1], body if isinstance(body, dict) else {})
        try:
            answer = self._route(parts, body)
        except (ValueError, KeyError) as e:     # final: the message may have gone, and again can't tell (kittysend.Unsure)
            return self._send(400, {"error": str(e), **({"final": True} if getattr(e, "final", False) else {})})
        except (OSError, subprocess.SubprocessError) as e:
            return self._send(500, {"error": f"It didn't work: {e}"})
        self.state.wake.set()
        self._send(200, {"ok": True, **(answer if isinstance(answer, dict) else {})})

    def do_DELETE(self):
        # DELETE /api/push/subscribe {device}, the only one: POST's checks and body, and push.api tells them apart
        if self.path.split("?")[0] != "/api/push/subscribe":
            return self._send(404, {"error": "No such request"})
        self.do_POST()

    def _press(self, mid, body):
        """A message's button, as the window's (inbox.py › press): what it did, or 400 with why not (left elsewhere)"""
        try:
            return self._send(200, self.state.inbox.press(mid, body.get("which"), bool(body.get("yes")),
                                                          body.get("target") or "", body.get("seen")))
        except ValueError as e:     # InboxError too
            return self._send(400, {"error": str(e)})
        except (OSError, subprocess.SubprocessError) as e:
            return self._send(500, {"error": f"It didn't work: {e}"})

    def _taskview(self, what, body):
        """The Tasks view's add, edit, attach and step (taskview.py): the task as it is now, for the page to show at once"""
        try:
            return self._send(200, getattr(self.state.taskview, what)(body))
        except taskview.Conflict as e:
            return self._send(409, {"error": str(e), "conflict": True, "note": e.note, "merged": e.merged})
        except (ValueError, KeyError, LookupError, taskview.store.NotFound) as e:
            return self._send(400, {"error": str(e)})
        except (OSError, subprocess.SubprocessError) as e:
            return self._send(500, {"error": f"It didn't work: {e}"})

    def _route(self, parts, body):
        demo, ses = self.state.demo, self.state.sessions
        body = body if isinstance(body, dict) else {}
        match parts:
            case ["sessions", "new"]:
                demo or control.new_session(body.get("text", ""))
            case ["sessions", sid, ("allow" | "session" | "deny") as what]:
                perm = ses.permission(ses.window(sid))
                if not perm:
                    raise ValueError("It no longer asks")
                # the request the page showed: the state is up to POLL old, and a newer one may be waiting
                if perm["request"] != body.get("request"):
                    raise ValueError("It asks something else now: read it again")
                if what != "deny" and not perm["allow"]:
                    raise ValueError("This one is answered in its terminal: it doesn't show all it allows")
                # Allow for this session: only where the ask names the kind it lets through (a Tasks run's, #4980)
                if what == "session" and not perm.get("session"):
                    raise ValueError("This one can't be allowed for the session: allow it once, or deny it")
                ses.answer(sid, what, perm["request"])
                ses.seen(sid)
            case ["sessions", sid, "reply"]:
                # a question with choices: the answers for the request the page showed (sessions.check_answers)
                ses.reply(ses.window(sid), body.get("request"), body.get("answers"))
                ses.seen(sid)
            case ["sessions", sid, "send"]:
                ses.seen(ses.window(sid))
                if demo:
                    ses.typed(sid, body.get("text", ""))
                else:
                    return {"how": self.state.sends.message(ses, sid, body)}
            case ["sessions", sid, "stop"]:
                run = ses.run(ses.window(sid))
                demo or (taskruns.stop(run) if run else control.stop(sid, ses.pids.get(sid)))
            case ["sessions", sid, "close"]:
                if ses.run(ses.window(sid)):
                    raise ValueError("A Tasks run has no window to close: Stop ends its turn")
                demo or control.close_window(sid)
            case ["sessions", sid, "focus"]:
                ses.seen(ses.window(sid))
                run = ses.run(sid)
                demo or (taskruns.show(run) if run else control.focus(sid))
            case ["send"]:
                # "session": Enter only when the window that has the keyboard is a session's (the dictation button)
                submit = ses.active_is_session() if body.get("submit") == "session" else bool(body.get("submit"))
                demo or control.type_text(None, body.get("text", ""), submit)
            case ["mic"]:
                # the app's page is shown (ready: true, every few seconds) or went (false): mic.py
                device = mic.device_id(body.get("device"))
                if not device:
                    raise ValueError("No device")
                demo or self.state.mic.ready(device, body.get("name"), bool(body.get("ready")))
            case ["mic", "event"]:
                device = mic.device_id(body.get("device"))
                if not device or not isinstance(body.get("id"), int):
                    raise ValueError("No device")
                demo or self.state.mic.event(device, body["id"], body.get("type"), body.get("text", ""),
                                             body.get("error", ""))
            case ["inbox", mid, ("read" | "unread") as what]:
                self.state.inbox.read(mid, unread=what == "unread")
            case ["inbox", mid, ("archive" | "unarchive") as what]:
                self.state.inbox.archive(mid, undo=what == "unarchive")
            case ["tasks", n, ("done" | "undone") as what]:
                self.state.tasks.mark(n, what == "done", (body or {}).get("anyway") is True)
            case ["presence"]:
                self.state.presence.set(body.get("away"))
            case ["home", kind]:
                # the home's tiles as they were put and sized on a phone or an iPad (homeorder.py, #5945, #5960)
                self.state.home.set(kind, body.get("order"), body.get("sizes"))
            case ["actions", n, "run"]:
                demo or control.run_action(int(n), self.state.actions)
            case ["actions", n]:
                control.set_action(int(n), body or None, self.state.actions)
            case _:
                raise ValueError("No such request")


class TailnetServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    """HTTP on 127.0.0.1:access.PORT, for tailscaled alone (access.py)."""
    daemon_threads = True
    allow_reuse_address = True      # a restart binds again at once, past the last connections' time-wait
    # A page load dials once per file, all at once, and tailscaled doesn't wait on a full backlog: it answers 502. With
    # socketserver's 5, a module now and then failed, and one failed import stops the whole page (#3080)
    request_queue_size = socket.SOMAXCONN

    def verify_request(self, request, client_address):
        return access.tcp_peer_uid(request) == access.TAILSCALED_UID


class OldSocketServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """The Unix socket tailscale serve pointed to until 12.2026, answered only while it still does (tailserve.migrate:
    Tailscale wanted root to move it), so an update doesn't leave the phone without Companion."""
    daemon_threads = True
    request_queue_size = socket.SOMAXCONN

    def verify_request(self, request, client_address):
        return access.peer_uid(request) == access.TAILSCALED_UID


def serve_old_socket():
    access.make_socket_dir()
    old = os.umask(0o177)       # the socket rw for its user alone; root (tailscaled) gets in regardless
    try:
        srv = OldSocketServer(access.SOCKET, Handler)
    finally:
        os.umask(old)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"companion: also on {access.SOCKET}, until tailscale serve moves to the port", flush=True)


def stopper(state):
    """The SIGTERM handler: logout, shutdown, `nightdrive companion off`."""
    def stopping(*_):
        # stopped (logout, shutdown, nightdrive companion off): a shared screen stops, Extend's virtual one removed
        # with it (wayvnc dies with the service, but the output and its windows stayed until the next start, #4779),
        # and the last look goes to the Hub, as it was
        state.vnc.stop("the server stopped")
        if state.snapshot:
            state.snapshot.flush()
            state.calendarcopy.flush(fresh=False)
        raise SystemExit(0)
    return stopping


def serve(port, demo):
    state = State(demo)
    Handler.state = state
    threading.Thread(target=state.loop, daemon=True).start()
    if state.snapshot:
        state.watch_sleep()
    signal.signal(signal.SIGTERM, stopper(state))
    if demo:
        Handler.port = port
        httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        httpd.daemon_threads = True
        print(f"companion: http://127.0.0.1:{port} (demo)", flush=True)
    else:
        Handler.owner = access.Owner()
        os.makedirs(os.path.dirname(access.SOCKET), mode=0o700, exist_ok=True)     # the card and mic sockets' folder
        if push.webpush.available():   # Nightdrive's own notifications to the subscribed phones (pushwatch.py)
            watch = pushwatch.Watch(push.Pusher(state.push, shown=state.front.shown))
            state.cards.notify = watch.pusher.push      # a card waiting for the phone, with the bus's Do not disturb
            threading.Thread(target=watch.run, daemon=True).start()
        mic_socket.serve(state.mic)     # the dictation key's way to the app's microphone
        cards.serve(state.cards)        # confirm.py's way to the phone's Allow or Deny (no request there allows)
        try:
            httpd = TailnetServer((access.HOST, access.PORT), Handler)
        except OSError as e:
            # Taken: by an old server still running, or by another program (then it, not Companion, would get the
            # tailnet's requests: say whose port it is)
            sys.exit(f"companion: {access.HOST}:{access.PORT} is taken ({e.strerror}): see `ss -ltnp sport = {access.PORT}`")
        # Only with the port: a second server, which ends above, would leave the running one without its socket
        sleepsave.serve(state.save)
        print(f"companion: http://{access.HOST}:{access.PORT}, for tailscale serve", flush=True)
        if tailserve.migrate():
            serve_old_socket()
        else:
            try:
                os.unlink(access.SOCKET)    # an older server's, left behind
            except OSError:
                pass
    httpd.serve_forever()
