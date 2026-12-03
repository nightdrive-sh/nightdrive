"""The companion's server: the web app's files and its API (protocol.md), on a Unix socket that only tailscaled may use;
`tailscale serve` puts it on the tailnet over HTTPS (who gets in: access.py). One thread looks at the desktop every POLL seconds and keeps the state; each page open holds a
Server-Sent Events stream that gets the whole state when it changes.
"""
import json
import os
import signal
import socket
import socketserver
import subprocess
import threading
import time
from urllib.parse import parse_qs, unquote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import access
import ask
import ask_demo
import control
import devices
import inbox
import media
import mic
import mic_socket
import presence
import push
import pushwatch
import regional
import sessions
import sleepwatch
import snapshot
import taskruns
import vncshare
try:
    import taskview
    import taskview_demo
    import tasklive
except ImportError:     # a copy of Companion without the repo's Tasks beside it (the app's simulator tests)
    taskview = taskview_demo = tasklive = None
import calendarview
import calendarcopy
import calendarview_demo
import deckapi
import noteview
import noteview_demo
import sharedjs
import webfiles

POLL = 1.5          # seconds between looks at the desktop
USAGE_EVERY = 60    # seconds between asks for the plan's usage (claude-usage caches it for two minutes itself)
KEEPALIVE = 15      # seconds between pings on a quiet event stream: the page reconnects when they stop
FRESH_WAIT = 5      # seconds a page opening the stream waits for a look made after it came, before the last one
SLEEP_LOOK = 2      # seconds the snapshot before sleep waits for a fresh look, before it writes the last one
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "web")
THEME = os.path.expanduser("~/.cache/nightdrive/theme.json")
USAGE = os.path.expanduser("~/.config/topbar/scripts/claude-usage")
# The installed plugins that are on, a line each (`nightdrive plugins installed` writes it): the home draws a tile only
# for an app the computer has (web/home.js, #4282). Only these are told, not the whole list.
PLUGINS = os.path.expanduser("~/.cache/nightdrive/plugins")
TILE_PLUGINS = ("calendar", "deck")
MAX_BODY = 64 * 1024  # bytes a request's body may have: a send is at most control.MAX_TEXT characters
NOTE_BODY = 4 * 1024 * 1024     # a note's save: its whole text (noteview.TEXT_MAX characters)
# The page's own files and nothing else: a text that got into the page as markup can't load or send anywhere, and no
# other page can frame it to catch a tap
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                               "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
# The page's files, hashed for the app's copy (webfiles.py); its version is the state's `web`
WEBFILES = webfiles.WebFiles(WEB, SECURITY_HEADERS)
DEMO_USAGE = [{"account": "default", "windows": [{"key": "session", "percent": 62}, {"key": "weekly", "percent": 31}]},
              {"account": "work", "windows": [{"key": "session", "percent": 8}, {"key": "weekly", "percent": 74}]}]


class State:
    def __init__(self, demo):
        self.demo = demo
        self.sessions = sessions.Demo() if demo else sessions.Sessions()
        self.presence = presence.Demo() if demo else presence.Presence()
        self.presence_file = None if demo else presence.StateFile()   # for claude-notify (#3065); not the demo's
        self.inbox = inbox.Demo() if demo else inbox.Inbox()
        self.tasks = taskruns.Demo() if demo else taskruns     # task(n), mark(n, done): a task's Done from the page
        # The Tasks view's (web/tasks.js), from Tasks' files or the demo's own
        self.taskview = None if taskview is None else taskview_demo.Demo() if demo else taskview.Computer()
        # and what only this computer knows of them: sessions, runs, branches to land (tasklive.py, #4198)
        self.tasklive = None if taskview is None else (tasklive.Demo if demo else tasklive.Live)(self.taskview)
        # The Notes view's (web/notes.js, #4074), from ~/Notes or the demo's own, through the `notes` command
        self.noteview = noteview_demo.Demo() if demo else noteview.Computer()
        # Today's events for the home's Today tile (#4284), through the `calendar` command or the demo's own
        self.calendarview = calendarview_demo.Demo() if demo else calendarview.Computer(PLUGINS)
        self.wake = threading.Event()
        # Settings › Region's clock, so the page writes 13:00 or 1:00 PM as the desktop does (#4340)
        self.region = regional.Region()
        # Deck: what it plays for the Now playing tile (#4287), and the Deck view's library, search, queue and speaker
        # (#3186), each asked again when Deck says it changed (deckapi.py)
        self.deck = deckapi.Deck(demo, PLUGINS, self.wake.set)
        self.cond = threading.Condition()
        self.mic = mic.Mic(self.cond)     # the app as the computer's microphone (mic.py)
        self.devices = None if demo else devices.Devices()  # which devices have it open, on the signal bus (devices.py)
        self.snapshot = None if demo else snapshot.Writer()  # the sessions on the Hub, for the app (snapshot.py)
        # and today's events, for the app's Today tile with the computer off (calendarcopy.py, #4285)
        self.calendarcopy = None if demo else calendarcopy.Copy(self.calendarview)
        self.push = None if demo else push.Store()     # the phone's push subscriptions (push.py, #4361)
        self.vnc = vncshare.Demo() if demo else vncshare.Share()    # the screen for the app's Desktop view (#4362)
        self.ask = ask_demo.Demo() if demo else ask.Ask()     # Ask Claude, the desktop's conversation (ask.py, #4397)
        self.actions = control.DEMO_CONFIG if demo else control.CONFIG
        self.json = "{}"
        self.version = 0
        self.usage = DEMO_USAGE if demo else []
        self.usage_at = 0
        self.watchers = 0          # pages with the event stream open: with none, no looks at all
        self.built = 0.0           # when the last look finished

    def _theme(self):
        try:
            with open(THEME) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _usage(self):
        if self.demo or time.time() - self.usage_at < USAGE_EVERY:
            return self.usage
        self.usage_at = time.time()
        try:
            # every account's, as the Claude menu shows them: [{account, windows: [{key, percent, resetsAt}]}]
            got = json.loads(subprocess.run([USAGE, "--all"], capture_output=True, timeout=20).stdout or "[]")
            self.usage = got if isinstance(got, list) else [got]
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
        return self.usage

    def _plugins(self):
        if self.demo:
            return list(TILE_PLUGINS)
        try:
            with open(PLUGINS) as f:
                on = {line.strip() for line in f}
        except OSError:
            return []
        return [p for p in TILE_PLUGINS if p in on]

    def build(self):
        built = {"host": socket.gethostname().split(".")[0], "demo": self.demo, "theme": self._theme(),
                "usage": self._usage(), "sessions": self.sessions.look(), "active": self.sessions.active,
                # away from the computer (locked, idle, or as set on the page): a tile's tap opens its view there
                "presence": self.presence.look(),
                # Nightdrive Inbox's unread count, and a stamp: the page reads the list again when it changes (inbox.py)
                "inbox": self.inbox.state(),
                # which of the home's tiles' apps the computer has (calendar, deck)
                "plugins": self._plugins(),
                # Settings › Region: {name, time}, the clock's pattern the page writes times with (web/region.js)
                "region": self.region.state(),
                # the lid is closed: the dictation key wants the app's microphone (mic.py), and the app keeps awake
                "mic": {"wanted": not self.demo and mic.lid_closed()},
                # Ask Claude's latest conversation: its tile, and the view reads its events again as `size` grows
                "ask": self.ask.state(),
                "actions": control.public_actions(self.actions), "web": WEBFILES.version()}
        deck = self.deck.view.state()    # none without the Deck plugin
        if deck is not None:
            built["deck"] = deck
        return built

    def loop(self):
        while True:
            if self.watchers:
                try:
                    built = self.build()
                    text = json.dumps(built, ensure_ascii=False)
                    if self.presence_file:
                        self.presence_file.write(built["presence"])
                    self._offer(built["sessions"])
                except Exception as e:   # a look that failed keeps the last state; the next one tries again
                    print("companion: look failed:", e, flush=True)
                    text = self.json
                with self.cond:
                    if text != self.json:
                        self.json, self.version = text, self.version + 1
                    self.built = time.time()
                    self.cond.notify_all()
            else:
                if self.presence_file:
                    self.presence_file.remove()     # nobody looks now: the hook goes by the window, as without Companion
                if self._snapshots():
                    try:
                        self._offer(self.sessions.look())
                    except Exception as e:
                        print("companion: look failed:", e, flush=True)
                    with self.cond:
                        self.built = time.time()
                        self.cond.notify_all()
            # Nobody watching: no looks until a page opens the stream, but for the Hub's snapshot once a minute. A look
            # runs claude-sessions, ~0.3 s of CPU: every POLL seconds all day, a fifth of a core on a laptop's battery
            # for a page nobody had open.
            self.wake.wait(POLL if self.watchers else snapshot.MIN_GAP if self._snapshots() else None)
            self.wake.clear()

    def _snapshots(self):
        """A Hub is joined: the sessions go there (snapshot.py)"""
        return bool(self.snapshot) and self.snapshot.joined()

    def _offer(self, found):
        # a look without Hyprland's answer (it went first at logout) would write every window's session as ended
        if self.snapshot and not self.sessions.blind:
            self.snapshot.offer(found)

    def before_sleep(self):
        """sleepwatch.py: a look now, and the snapshot written with it, while logind waits"""
        came = time.time()
        # the calendar's at once beside it: both within logind's few seconds
        cal = threading.Thread(target=self.calendarcopy.flush, daemon=True) if self.calendarcopy else None
        if cal:
            cal.start()
        self.wake.set()
        with self.cond:
            self.cond.wait_for(lambda: self.built >= came, timeout=SLEEP_LOOK)
        self.snapshot.flush()
        if cal:
            cal.join(snapshot.TIMEOUT)

    def watch(self, delta):
        """A page opened (1) or closed (-1) the event stream; the loop wakes either way, a new page gets a look at once."""
        with self.cond:
            self.watchers += delta
        self.wake.set()


class Handler(BaseHTTPRequestHandler):
    server_version = "NightdriveCompanion"
    state: State = None
    owner: access.Owner = None
    port = 0                # the demo's, for its Host check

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
        for k, v in SECURITY_HEADERS.items():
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
        if path == "/api/state":
            return self._send(200, self.state.json.encode())
        if path == "/api/push":
            # the VAPID key the app registers with its relay; 404 without push (push.py, #4361)
            return self._send(*push.api(self.state.push, "GET", None))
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
                return self._send(200, ses.log(parts[2]) if parts[3] == "log" else ses.request(ses.window(parts[2])))
            except ValueError as e:
                return self._send(404, {"error": str(e)})
        if parts[:2] == ["api", "inbox"]:
            return self._inbox(parts[2:])
        if parts[:2] == ["api", "notes"]:
            # the Notes view's (noteview.py): the list, a search, a note, a picture in one
            code, body, ctype = noteview.get(self.state.noteview, parts[2:], parse_qs(self.path.partition("?")[2]))
            return self._send(code, body, ctype or "application/json")
        if parts[:2] == ["api", "calendar"]:
            # today's and tomorrow's events (calendarview.py); {installed: false} without the Calendar plugin
            return self._send(*calendarview.get(self.state.calendarview, parts[2:]))
        if parts[:2] == ["api", "ask"]:
            # Ask Claude's conversation, its result cards and a card's file (ask.py)
            code, body = self.state.ask.get(parts[2:], parse_qs(self.path.partition("?")[2]))
            if code == 200 and isinstance(body, tuple):
                return media.send(self, *body)
            return self._send(code, body)
        if parts[:2] == ["api", "deck"]:
            # what Deck plays, the Deck view's library, search, queue and speakers, covers (deckapi.py)
            code, body, ctype = self.state.deck.get(parts[2:], parse_qs(self.path.partition("?")[2]))
            return self._cover(body, ctype) if ctype else self._send(code, body)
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
                return self._send(200, self.state.tasks.task_thread(parts[2]))
            except (ValueError, OSError, subprocess.SubprocessError) as e:
                return self._send(404, {"error": str(e)})
        if len(parts) == 3 and parts[:2] == ["api", "tasks"]:
            # a task's number and whether it is done, for its Done button (a run's view, an Inbox message's #N)
            try:
                return self._send(200, self.state.tasks.task(parts[2]))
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
        full = os.path.realpath(os.path.join(WEB, rel))
        if not full.startswith(WEB + os.sep) or not os.path.isfile(full):
            return self._send(404, {"error": "Not found"})
        with open(full, "rb") as f:
            self._send(200, f.read(), webfiles.content_type(full))

    def _cover(self, data, ctype):
        """A cover by its id, which changes with it: kept by the page's browser"""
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

    def _events(self, device=None):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        seen = -1
        came = time.time()
        self.state.watch(1)
        dev = self.state.devices and self.state.devices.opened(self.headers)
        m = self.state.mic
        token = m.open(device) if device else None
        try:
            with self.state.cond:        # the desktop as it is now, not as it was when the last page went
                self.state.cond.wait_for(lambda: self.state.built >= came, timeout=FRESH_WAIT)
            while True:
                with self.state.cond:
                    if self.state.version == seen and not m.pending(device, token):
                        self.state.cond.wait(KEEPALIVE)
                    version, text = self.state.version, self.state.json
                    commands = m.take(device, token)
                for c in commands:
                    self.wfile.write(f"event: mic\ndata: {json.dumps(c)}\n\n".encode())
                if version != seen:
                    seen = version
                    self.wfile.write(f"event: state\ndata: {text}\n\n".encode())
                elif not commands:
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
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 <= n <= (NOTE_BODY if self.path.startswith("/api/notes/") else MAX_BODY):
                return self._send(413, {"error": "Too long"})
            body = json.loads(self.rfile.read(n) or b"null") if n else None
        except ValueError:
            return self._send(400, {"error": "The body isn't JSON"})
        parts = self.path.split("?")[0].strip("/").split("/")[1:]   # after "api"
        if len(parts) == 3 and parts[0] == "tasks" and parts[2] in ("say", "accept", "land", "later"):
            # a task page's message to its session and its buttons that are the computer's (#4199): `tasks`'s answer
            try:
                if parts[2] != "say":
                    return self._send(200, self.state.tasks.task_act(parts[1], parts[2]))
                return self._send(200, self.state.tasks.task_say(parts[1], (body or {}).get("text", "")
                                                                 if isinstance(body, dict) else ""))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            except (OSError, subprocess.SubprocessError) as e:
                return self._send(500, {"error": f"It didn't work: {e}"})
        if len(parts) == 2 and parts[0] == "notes":
            return self._send(*noteview.post(self.state.noteview, parts[1], body))
        if parts == ["push", "subscribe"]:
            return self._send(*push.api(self.state.push, self.command, body))
        if parts[:1] in (["deck"], ["vnc"], ["ask"]):
            # Deck's controls, the Deck view's play, queue, seek, speaker and volume (deckapi.py); vncshare.py's screen;
            # a request to Ask Claude, its Stop (ask.py)
            code, answer = getattr(self.state, parts[0]).post(parts[1:], body)
            self.state.wake.set()
            return self._send(code, answer)
        if len(parts) == 3 and parts[0] == "inbox" and parts[2] == "press":
            return self._press(parts[1], body if isinstance(body, dict) else {})
        if parts in (["tasks", "add"], ["tasks", "edit"]) and self.state.taskview:
            return self._taskview(parts[1], body if isinstance(body, dict) else {})
        try:
            self._route(parts, body)
        except (ValueError, KeyError) as e:
            return self._send(400, {"error": str(e)})
        except (OSError, subprocess.SubprocessError) as e:
            return self._send(500, {"error": f"It didn't work: {e}"})
        self.state.wake.set()
        self._send(200, {"ok": True})

    def do_DELETE(self):
        # DELETE /api/push/subscribe {device}, the only one: POST's checks and body, and push.api tells them apart
        if self.path.split("?")[0] != "/api/push/subscribe":
            return self._send(404, {"error": "No such request"})
        self.do_POST()

    def _press(self, mid, body):
        """A message's button, as the window's (inbox.py › press): what it did, or 400 with why not (left elsewhere)"""
        try:
            return self._send(200, self.state.inbox.press(mid, body.get("which"), bool(body.get("yes")),
                                                          body.get("target") or ""))
        except ValueError as e:     # InboxError too
            return self._send(400, {"error": str(e)})
        except (OSError, subprocess.SubprocessError) as e:
            return self._send(500, {"error": f"It didn't work: {e}"})

    def _taskview(self, what, body):
        """The Tasks view's add and edit (taskview.py): the task as it is now, for the page to show at once"""
        try:
            return self._send(200, getattr(self.state.taskview, what)(body))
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
            case ["sessions", sid, ("allow" | "deny") as what]:
                perm = ses.permission(ses.window(sid))
                if not perm:
                    raise ValueError("It no longer asks")
                # the request the page showed: the state is up to POLL old, and a newer one may be waiting
                if perm["request"] != body.get("request"):
                    raise ValueError("It asks something else now: read it again")
                if what == "allow" and not perm["allow"]:
                    raise ValueError("This one is answered in its terminal: it doesn't show all it allows")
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
                elif ses.run(sid):
                    # a Tasks run has no window to type in: the words are its next turn, or the running one's next step (#4308)
                    taskruns.say(ses.run(sid), control.clean(str(body.get("text", ""))))
                else:
                    control.type_text(sid, body.get("text", ""), bool(body.get("submit")))
            case ["sessions", sid, "stop"]:
                run = ses.run(ses.window(sid))
                demo or (taskruns.stop(run) if run else control.stop(sid))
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
            case ["actions", n, "run"]:
                demo or control.run_action(int(n), self.state.actions)
            case ["actions", n]:
                control.set_action(int(n), body or None, self.state.actions)
            case _:
                raise ValueError("No such request")


class TailscaleServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """HTTP on a Unix socket, for tailscaled alone (access.py)."""
    daemon_threads = True
    # A page load dials once per file, all at once, and tailscaled doesn't wait on a full backlog: it answers 502. With
    # socketserver's 5, a module now and then failed, and one failed import stops the whole page (#3080)
    request_queue_size = socket.SOMAXCONN

    def verify_request(self, request, client_address):
        return access.peer_uid(request) == access.TAILSCALED_UID


def serve(port, demo):
    state = State(demo)
    Handler.state = state
    threading.Thread(target=state.loop, daemon=True).start()
    if state.snapshot:
        state.calendarcopy.start()
        sleepwatch.start(state.before_sleep, state._snapshots)

        def stopping(*_):
            # stopped (logout, shutdown, nightdrive companion off): the last look goes to the Hub, as it was
            state.snapshot.flush()
            state.calendarcopy.flush(fresh=False)
            raise SystemExit(0)
        signal.signal(signal.SIGTERM, stopping)
    if demo:
        Handler.port = port
        httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        httpd.daemon_threads = True
        print(f"companion: http://127.0.0.1:{port} (demo)", flush=True)
    else:
        Handler.owner = access.Owner()
        access.make_socket_dir()
        if push.webpush.available():   # Nightdrive's own notifications to the subscribed phones (pushwatch.py)
            threading.Thread(target=pushwatch.Watch(push.Pusher(state.push)).run, daemon=True).start()
        mic_socket.serve(state.mic)     # the dictation key's way to the app's microphone
        old = os.umask(0o177)       # the socket rw for its user alone; root (tailscaled) gets in regardless
        try:
            httpd = TailscaleServer(access.SOCKET, Handler)
        finally:
            os.umask(old)
        print(f"companion: {access.SOCKET}, for tailscale serve", flush=True)
    httpd.serve_forever()
