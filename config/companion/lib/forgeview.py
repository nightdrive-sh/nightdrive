"""Forge's print on the phone (#5499, protocol.md › Forge): the home's Forge card and its status page, the phone's
PrintingView. Everything goes through `nightforge` on the computer, as the desktop's window and top bar do, never to
OctoPrint from the phone: the state's `forge` is `nightforge status --json` cut to what the page shows, the camera is
`nightforge camera FILE`, and Pause, Go on, Stop and Cancel are its own commands.

    state's forge                 {state, name, progress, left, layer, layers, nozzle, bed, material, copies, models,
                                   picture, waiting: {name, copies, start, ready, by} | null}; absent with nothing to show
    GET  /api/forge/camera        the camera's still (JPEG), 404 without one
    GET  /api/forge/picture       the print's own picture (the library's), for a printer without a camera
    POST /api/forge/pause|resume|stop|cancel     {ok, name} or {error}

The card shows only while there is a print (shown()): one printing or paused, one done and still on the bed (OctoPrint's
last job at 100 % with the printer idle: Forge's `done`, until the printer goes off or prints again), or one waiting for
its time. Otherwise the state has no `forge` and the home no card.
"""
import json
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
NIGHTFORGE = REPO / "plugins/forge/bin/nightforge"
KEYRING = REPO / "config/quickshell/kit/keyring.py"
PLUGINS = Path(os.path.expanduser("~/.cache/nightdrive/plugins"))
SETTINGS = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nightdrive/forge.json"
BUSY_EVERY = 3          # seconds between looks while it prints, as the desktop's window (Store.qml)
IDLE_EVERY = 30         # … and otherwise: each look starts Python, reads the keyring and takes 3 s with OctoPrint off
TIMEOUT = 20            # a look or a command that takes longer is given up
# An answer older than this isn't shown: a page opening after hours sees no print that ended meanwhile, and a printer
# that stops answering mid-print isn't shown as live for long (the top bar keeps one SILENT, 30 s: plugins/forge/status)
BUSY_STALE = 30
IDLE_STALE = 3 * IDLE_EVERY
CAMERA_KEEP = 1.5       # seconds a still is given again to the next asker: two pages open don't take two
ACTIONS = ("pause", "resume", "stop", "cancel")


def shown(s):
    """Whether the home has the Forge card: a print printing or paused, done and on the bed, or waiting for its time"""
    return isinstance(s, dict) and bool(s.get("busy") or s.get("done") or s.get("waiting"))


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _heat(t):
    return {"actual": _num(t.get("actual")), "target": _num(t.get("target"))} if isinstance(t, dict) else None


def cut(s):
    """`nightforge status --json` as the page reads it; None when there is nothing to show (shown())"""
    if not shown(s):
        return None
    w = s.get("waiting") if isinstance(s.get("waiting"), dict) else None
    state = s.get("state") if s.get("busy") else "done" if s.get("done") else "waiting"
    return {"state": state, "name": str(s.get("name") or ""), "progress": _num(s.get("progress")),
            "left": _num(s.get("left")), "layer": _num(s.get("layer")), "layers": _num(s.get("layers")),
            "nozzle": _heat(s.get("nozzle")), "bed": _heat(s.get("bed")), "material": str(s.get("material") or ""),
            "copies": _num(s.get("copies")), "models": _num(s.get("models")), "picture": bool(s.get("picture")),
            "waiting": {"name": str(w.get("name") or ""), "copies": _num(w.get("copies")), "start": _num(w.get("start")),
                        "ready": _num(w.get("ready")), "by": str(w.get("by") or "")} if w else None}


class Computer:
    """The computer's Forge, looked at in a thread of its own: the state's loop never waits for the printer"""

    def __init__(self, plugins=PLUGINS, command=NIGHTFORGE, settings=SETTINGS, env=None):
        self.plugins, self.command, self.settings = Path(plugins), str(command), Path(settings)
        self.env = env
        self.lock = threading.Lock()
        self.status = None      # the last `status --json`
        self.at = 0.0           # when it was asked
        self.ok_at = 0.0        # when it last answered
        self.looking = False
        self.changed = None     # called when a look found something new (the state's wake)
        self.camera_lock = threading.Lock()
        self.still = (0.0, None)

    def installed(self):
        try:
            on = "forge" in {line.strip() for line in self.plugins.read_text().splitlines()}
        except OSError:
            return False
        # no printer set up: nothing to ask (as the top bar's module, plugins/forge/status)
        return on and (bool((self.env or os.environ).get("FORGE_OCTOPRINT_URL")) or '"octoprint"' in self._settings())

    def _settings(self):
        try:
            return self.settings.read_text()
        except OSError:
            return ""

    def _run(self, *words, timeout=TIMEOUT):
        return subprocess.run([self.command, *words], capture_output=True, text=True, timeout=timeout,
                              env=self.env, stdin=subprocess.DEVNULL)

    def _locked_keyring(self):
        """At an autologin start the keyring is still locked: a look would open its password prompt (#4590)"""
        if (self.env or os.environ).get("FORGE_OCTOPRINT_KEY"):
            return False
        try:
            return subprocess.run(["python3", "-I", str(KEYRING), "--early"], capture_output=True, timeout=10,
                                  env=self.env).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def _look(self):
        found = None
        try:
            if not self._locked_keyring():
                found = json.loads(self._run("status", "--json").stdout or "null")
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        with self.lock:
            new = found is not None and found != self.status
            if found is not None:
                self.status, self.ok_at = found, time.time()
            self.at, self.looking = time.time(), False
        if new and self.changed:
            self.changed()

    def state(self):
        """The page's forge from the last look, a new look started when it is old: None with nothing to show"""
        if not self.installed():
            return None
        with self.lock:
            every = BUSY_EVERY if (self.status or {}).get("busy") else IDLE_EVERY
            if not self.looking and time.time() - self.at >= every:
                self.looking = True
                threading.Thread(target=self._look, daemon=True).start()
            stale = BUSY_STALE if (self.status or {}).get("busy") else IDLE_STALE
            return cut(self.status) if time.time() - self.ok_at < stale else None

    def again(self):
        """Look at once on the next state (after a command)"""
        with self.lock:
            self.at = 0.0

    def act(self, what, name=None):
        if what not in ACTIONS:
            raise ValueError("No such command")
        if name is not None and name != asked_about(what, self.status):
            raise Changed()
        r = self._run(what, "--json")
        self.again()
        if r.returncode:
            raise ValueError((r.stderr.strip() or "It didn't work").removeprefix("nightforge: "))
        try:
            got = json.loads(r.stdout or "{}")
        except ValueError:
            got = {}
        return {"ok": True, "name": got.get("name") if isinstance(got, dict) else None}

    def camera(self):
        """The camera's still as bytes, None without one; a still taken a moment ago is given again"""
        with self.camera_lock:
            at, data = self.still
            if data and time.time() - at < CAMERA_KEEP:
                return data
            fd, path = tempfile.mkstemp(prefix="companion-forge-", suffix=".jpg")
            os.close(fd)
            try:
                r = self._run("camera", path, timeout=15)
                data = Path(path).read_bytes() if r.returncode == 0 else None
            except (OSError, subprocess.SubprocessError):
                data = None
            finally:
                os.unlink(path)
            self.still = (time.time(), data)
            return data

    def picture(self):
        """The print's own picture: only the path the last status named, inside Forge's library"""
        p = (self.status or {}).get("picture") if shown(self.status) else None
        if not isinstance(p, str) or not p.endswith((".png", ".jpg")):
            return None
        try:
            return Path(p).read_bytes()
        except OSError:
            return None


class Demo:
    """A made-up print for `companion serve --demo` with COMPANION_DEMO_FORGE=1 (its pictures, the tests): two hours, begun
    25 minutes ago. Without it the demo has none, as most of the time: the home's other cards keep their places"""
    LENGTH = 2 * 3600

    def __init__(self, now=time.time, on=None):
        self.on = os.environ.get("COMPANION_DEMO_FORGE") == "1" if on is None else on
        self.now = now
        self.began = now() - 25 * 60
        self.paused = None
        self.stopped = False
        self.changed = None

    def status(self):
        if self.stopped or not self.on:
            return {"state": "idle", "busy": False, "done": False, "waiting": None}
        ran = (self.paused or self.now()) - self.began
        p = min(99.0, ran / self.LENGTH * 100)
        return {"state": "paused" if self.paused else "printing", "busy": True, "done": False, "name": "Pipe hook",
                "progress": round(p, 1), "left": int(self.LENGTH - ran), "layer": max(1, int(p * 0.9)), "layers": 90,
                "nozzle": {"actual": 205, "target": 205}, "bed": {"actual": 60, "target": 60}, "material": "pla",
                "copies": 1, "models": None, "picture": None, "waiting": None}

    def installed(self):
        return True

    def state(self):
        return cut(self.status())

    def again(self):
        pass

    def act(self, what, name=None):
        if name is not None and name != asked_about(what, self.status()):
            raise Changed()
        if what == "pause" and not self.paused:
            self.paused = self.now()
        elif what == "resume" and self.paused:
            self.began += self.now() - self.paused
            self.paused = None
        elif what == "stop":
            self.stopped = True
        elif what not in ACTIONS:
            raise ValueError("No such command")
        return {"ok": True, "name": "Pipe hook"}

    def camera(self):
        return None

    def picture(self):
        return None


class Changed(Exception):
    """The print the page asked about is no longer the one there (another began, or the waiting one was replaced)"""


def asked_about(what, s):
    """The print a command would act on, by the last status: the page's Stop or Cancel names the one it asked about"""
    c = cut(s) or {}
    return (c.get("waiting") or {}).get("name") if what == "cancel" else c.get("name") if c.get("state") in (
        "printing", "paused") else None


def get(view, parts):
    """GET /api/forge/…: (code, body, ctype)"""
    if parts in (["camera"], ["picture"]):
        data = view.camera() if parts == ["camera"] else view.picture()
        if not data:
            return 404, {"error": "No picture"}, None
        return 200, data, "image/png" if data.startswith(b"\x89PNG") else "image/jpeg"
    return 404, {"error": "Not found"}, None


def post(view, parts, body=None):
    """POST /api/forge/ACTION {name?}: (code, body). name: the print the page asked about, which must still be the one"""
    if len(parts) != 1 or parts[0] not in ACTIONS:
        return 404, {"error": "Not found"}
    name = body.get("name") if isinstance(body, dict) and isinstance(body.get("name"), str) else None
    try:
        return 200, view.act(parts[0], name)
    except Changed:
        view.again()
        return 409, {"error": "That print isn't on the printer any more"}
    except ValueError as e:
        return 400, {"error": str(e)}
    except (OSError, subprocess.SubprocessError) as e:
        return 500, {"error": f"Forge didn't answer: {e}"}
