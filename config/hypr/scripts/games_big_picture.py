"""Steam's Big Picture inside the desktop (#5946): `games big-picture`, the Launcher, Games' button and the controller's
Xbox button (gamepad-home) all open and close it here. Steam does both by itself, started first when it doesn't run; which
workspace its window has, and the way back from it, are plugins/games/full-screen.lua's.

What is in front is read from Hyprland's windows. Steam titles the window in the user's language, but the name stays in it."""
import json
import os
import platform
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path += [os.path.join(HERE, "../../signals")]
import games_check_steam as steamlog  # noqa: E402
import games_library  # noqa: E402
import games_running  # noqa: E402
from actions import own_scope  # noqa: E402

NAME = re.compile(r"big.picture", re.I)
NEEDS_STEAM = "Big Picture needs Steam, which isn't installed"
WINDOWS = os.path.join(HERE, "windows")
# full-screen.lua's functions, while Games' Hyprland settings are loaded; else only the workspace before
LEAVE = ('local g = package.loaded["games-full-screen"]; '
         'if g then g.leave() else hl.dispatch(hl.dsp.focus({ workspace = "previous" })) end')
AWAY = "special:steam-away"      # where full-screen.lua keeps one nobody asked for
ALLOW = 'local g = package.loaded["games-full-screen"]; if g then g.allow() end'
REFUSE = 'local g = package.loaded["games-full-screen"]; if g then g.refuse(%d) end'


def quiet(argv, timeout=10):
    try:
        return subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def is_big(c):
    return (c.get("class") or "").lower() == "steam" and bool(NAME.search(c.get("title") or ""))


def window(clients=None):
    """Big Picture's window, or None"""
    return next((c for c in (games_running.hypr_clients() if clients is None else clients) if is_big(c)), None)


def active():
    """The address of the window that has the keyboard, "" on an empty workspace: the last one focused is still first in the
    windows' focus history there"""
    try:
        return json.loads(quiet(["hyprctl", "-j", "activewindow"]) or "{}").get("address", "")
    except (ValueError, AttributeError):
        return ""


def game_window(clients):
    """The window of the Steam game that runs, or None. In Steam's virtual machine (an ARM Mac) its process isn't seen: there it
    is known by its class, or a native one by its title, as Controllers' games.py knows it"""
    appid = games_library.steam_game_running()
    found = games_running.window_of({"id": f"steam:{appid}", "source": "steam"}, clients) if appid else None
    vm = platform.machine() == "aarch64"
    if found or not any((c.get("class") or "").lower().startswith("steam_app_") or vm and c.get("xwayland") for c in clients):
        return found
    games = games_library.steam_games()         # not Steam's other software, which has such a class too
    classes, names = {k for g in games for k in games_running.classes(g)}, {g["name"].casefold() for g in games}
    return next((c for c in sorted(clients, key=lambda c: c.get("focusHistoryID", 99)) if (c.get("class") or "").lower() in classes
                 or vm and c.get("xwayland") and (c.get("title") or "").casefold() in names), None)


def front(clients=None, at=None):
    """What has the screen: "big-picture", "game" (one of Steam's), or "" for the desktop. A game that floats is on the desktop"""
    clients = games_running.hypr_clients() if clients is None else clients
    at = active() if at is None else at
    c = next((c for c in clients if at and c["address"] == at), None)
    if not c:
        return ""
    if is_big(c):
        return "big-picture"
    full = (c.get("fullscreen") or 0) >= 2
    if full and games_library.steam_game_running():
        return "game"
    if not full and c.get("floating"):
        return ""
    game = game_window(clients)
    return "game" if game and game["address"] == at else ""


def steam(address):
    """Gives Steam an address, in a scope of its own: Steam started from the controller's service would end with it"""
    argv = shutil.which("steam")
    if not argv:
        raise RuntimeError(NEEDS_STEAM)
    subprocess.Popen(own_scope([argv, address]), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def on(clients=None):
    """Opens it, or brings it forward; with a game running the game, over which it only says "Abort game". True when Steam
    has to start first"""
    clients = games_running.hypr_clients() if clients is None else clients
    there, cold = game_window(clients) or window(clients), False
    allow()         # asked for: also right after a press that refused Steam's own
    if there:
        quiet([WINDOWS, "focus", there["address"]], 15)
    else:
        cold = not steamlog.steam_runs()
        steam("steam://open/bigpicture")
        if cold and shutil.which("notify-send"):
            quiet(["notify-send", "-a", "Games", "-i", "gamepad-2", "-t", "8000", "Starting Big Picture", "Steam starts first; it may take a moment"])
    if any(c.get("class") == "org.quickshell" and c.get("title") == "Games" for c in clients):
        quiet([os.path.expanduser("~/.local/bin/games"), "quit"])       # as when a game starts from it
    return cold


def off(clients=None):
    """Back to Steam as a window. False when it wasn't open"""
    if not window(clients):
        return False
    steam("steam://close/bigpicture")
    return True


def leave():
    """From a game to the desktop, the game left running"""
    quiet(["hyprctl", "eval", LEAVE])


def refuse(seconds):
    """A Big Picture that opens within that time stays out of sight: Steam opens it by itself at the Xbox button"""
    quiet(["hyprctl", "eval", REFUSE % round(seconds * 1000)])


def hidden(clients=None):
    """The Big Picture nobody asked for, out of sight until it is closed, or None"""
    big = window(clients)
    return big if big and (big.get("workspace") or {}).get("name") == AWAY else None


def allow():
    quiet(["hyprctl", "eval", ALLOW])


def status(clients=None):
    clients = games_running.hypr_clients() if clients is None else clients
    return {"available": bool(shutil.which("steam")), "open": bool(window(clients)), "front": front(clients) == "big-picture"}


def main(args, as_json):
    """games big-picture [on|off|toggle|status]: the exit code, 2 for a wrong word"""
    what = args[0] if args else "on"
    if len(args) > 1 or what not in ("on", "off", "toggle", "status"):
        return 2
    now, cold = status(), False
    if what == "toggle":
        what = "off" if now["front"] else "on"      # one left open behind the desktop comes forward
    try:
        if what == "on":
            cold = on()
        elif what == "off":
            off()
    except (OSError, RuntimeError) as e:
        print(e, file=sys.stderr)
        return 1
    if what != "status":
        now = {**now, "open": what == "on", "front": what == "on"}
    if as_json:
        print(json.dumps({**now, **({"steam_starts": True} if cold else {})}))
    elif what == "status":
        print("in front" if now["front"] else "open" if now["open"] else "closed" if now["available"] else NEEDS_STEAM)
    return 0
