"""Whether a game runs, and so has the game controller. Followed only while a controller is there: Hyprland says as a window
opens or closes (its event socket), and then the windows are read once. Not the signal bus's game.running: that is told only
while the Games app is on.

A game is a window of one in the Games library (hypr/scripts/games_running.py), any of Steam's, Gamescope's, and Steam's own
Big Picture, which is made for the controller. Steam's process of a game counts too, before it has a window."""
import json
import os
import socket
import subprocess
import sys
import time

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/hypr/scripts"))
import games_library  # noqa: E402
from games_big_picture import NAME  # noqa: E402
import games_running  # noqa: E402

LOOKS = (0.1, 1.0)      # s after a window opened or closed: one gets its name a moment after, and a closed one may linger
LIBRARY = 60.0          # s a read of the library is used for
STEAMS = 3.0            # s between looks while Steam's process of a game runs: its end is told by nothing
RETRY = 5.0             # s between tries to reach Hyprland's socket
EVENTS = (b"openwindow", b"closewindow")
TITLE = b"windowtitlev2"        # its title came later: only one that names a game is looked at, as terminals change theirs all the time


def windows():
    """None when Hyprland didn't answer, which isn't the same as none"""
    try:
        got = json.loads(subprocess.run(["hyprctl", "-j", "clients"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                        timeout=3).stdout)
        return [w for w in got if w.get("mapped", True)] if isinstance(got, list) else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def path():
    base, sig = os.environ.get("XDG_RUNTIME_DIR"), os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    return os.path.join(base, "hypr", sig, ".socket2.sock") if base and sig else None


def game_of(windows, library):
    """The name of the game that has a window, "" with none"""
    for w in windows:
        cls = (w.get("class") or w.get("initialClass") or "").lower()
        title = w.get("title") or ""
        if cls.startswith("steam_app_") or cls == "gamescope" or cls == "steam" and NAME.search(title):
            return next((g["name"] for g in library if cls in games_running.classes(g)), title or "Steam")
        # A native game in Steam's virtual machine (an ARM Mac): its process says nothing here, its title does
        if w.get("xwayland") and any(g["source"] == "steam" and g["name"].casefold() == title.casefold() for g in library):
            return title
    cache = {}
    return next((g["name"] for g in library if games_running.window_of(g, windows, cache=cache)), "")


class Games:
    def __init__(self, windows=windows, library=games_library.all_games, steam=games_library.steam_game_running, where=path):
        self.windows, self.library, self.steam, self.where = windows, library, steam, where
        self.sock, self.buf, self.on, self.tried = None, b"", False, 0.0
        self.looks, self.name = [], ""
        self.games, self.games_at = [], None

    def open(self, now):
        """Followed from here on; what runs is known when this returns"""
        if not self.on:
            self.on, self.looks, self.name = True, [], ""
            self.connect(now)
            self.look(now)

    def connect(self, now):
        self.tried, p = now, self.where()
        if not p:
            return
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.settimeout(1)
            s.connect(p)
            s.setblocking(False)
        except OSError:
            s.close()
            return
        self.sock, self.buf = s, b""
        self.looks = [now + s for s in LOOKS]      # what opened while no one listened

    def read(self, now):
        try:
            got = self.sock.recv(65536)
        except BlockingIOError:
            return
        except OSError:
            got = b""
        if not got:
            self.sock.close()
            self.sock, self.tried = None, now
            return
        *lines, self.buf = (self.buf + got).split(b"\n")
        if any(self.tells(*line.partition(b">>")[::2]) for line in lines):
            self.looks = [now + s for s in LOOKS]

    def tells(self, event, data):
        """Whether an event may be a game's coming or going"""
        if event != TITLE:
            return event in EVENTS
        title = data.partition(b",")[2].decode(errors="replace").casefold()
        return bool(NAME.search(title)) or any(title == g["name"].casefold() for g in self.games)

    def look(self, now):
        got = self.windows()
        if self.games_at is None or now - self.games_at >= LIBRARY:
            self.games_at = now
            try:
                self.games = self.library()
            except (OSError, ValueError) as e:
                print(f"controllers: the games' library: {e}", file=sys.stderr, flush=True)
        steam = self.steam()
        if got is None and not steam:
            if not self.looks:
                self.looks = [now + LOOKS[-1]]     # asked again: what was known goes on until then
            return
        self.name = game_of(got or [], self.games) or (steam and "Steam's game")
        if steam and not self.looks:
            self.looks = [now + STEAMS]

    def tick(self, now):
        if not self.on:
            return
        if not self.sock and now - self.tried >= RETRY:
            self.connect(now)
        if any(at <= now for at in self.looks):
            self.looks = [at for at in self.looks if at > now]
            self.look(now)

    def wait(self, now):
        """Seconds until something is due, None for never"""
        if not self.on:
            return None
        due = [at - now for at in self.looks]
        if not self.sock and self.where():
            due.append(self.tried + RETRY - now)
        return max(0.0, min(due)) if due else None

    def close(self):
        if self.sock:
            self.sock.close()
        self.sock, self.on, self.name, self.looks = None, False, "", []
