"""What a pad or a button does: a command of the desktop's, started and left to itself, so a slow one holds nothing up."""
import json
import os
import subprocess
import sys

from mapping import split

CONFIG = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config")
sys.path += [os.path.join(CONFIG, "hypr/scripts"), os.path.join(CONFIG, "signals")]
from actions import own_scope  # noqa: E402
from spawn import spawn  # noqa: E402

BIN = os.path.expanduser("~/.local/bin")
VOLUME = os.path.join(CONFIG, "hypr/scripts/volume")     # the volume keys' own
# Deck's player started first when none runs, as deck-ctl does; with none, next and the like have nothing to act on
PLAY = f'"{BIN}/deck-window" player && exec "{BIN}/deck" ctl toggle'

DESK = os.path.join(os.path.dirname(os.path.realpath(__file__)), "desk.lua")
# The Games app while it is among the apps, else the Launcher's page of them, as the Xbox button has it without Controllers
# (hypr/scripts/gamepad-home)
GAMES = (f'[[ -x "{BIN}/games" && -f "${{XDG_DATA_HOME:-$HOME/.local/share}}/applications/nightdrive-games.desktop" ]] '
         f'&& exec "{BIN}/games" home; exec qs ipc call games home')
# A button Games has a use of its own for (its views, Game Mode) while its window is in front, else what the button does
IN_GAMES = f'if [[ $("{BIN}/games" state 2>/dev/null) == open ]]; then exec "{BIN}/games" pad "$1"; fi; shift; exec "$@"'
KEYS = {"enter": "enter", "back": "escape", "up": "up", "down": "down", "left": "left", "right": "right"}
DESKTOP = ("desktop", "window", "workspace", "key")     # not over a locked screen; the music and the volume do go there


def lua(call):
    """desk.lua's, in Hyprland"""
    return ["hyprctl", "eval", f"dofile({json.dumps(DESK)}).{call}"]


def press(action, desk, start, games=""):
    """Does a press's action: a key of ours (wl.py's Desk), or a command started. games: the button Games may want instead"""
    kind, target = split(action)
    group, _, what = kind.partition(".")
    if not kind or group in DESKTOP and desk.open() and desk.locked:
        return
    if group == "key":
        desk.key(KEYS[what])
    else:
        argv = command(kind, target)
        if argv:
            start(["bash", "-c", IN_GAMES, "bash", games, *argv] if games else argv)


def command(kind, target=""):
    """The argv of an action, None for one that has none; claude.run's is runs.py's"""
    return {
        "desktop.launcher": ["qs", "ipc", "call", "launcher", "toggle"], "desktop.games": ["bash", "-c", GAMES],
        "desktop.bigpicture": [f"{BIN}/nightdrive", "games", "big-picture"],
        "window.next": lua("window(1)"), "window.previous": lua("window(-1)"),
        "workspace.next": ["hyprctl", "eval", 'require("workspace-cycle").go(1)'],
        "workspace.previous": ["hyprctl", "eval", 'require("workspace-cycle").go(-1)'],
        "volume.up": [VOLUME, "up"], "volume.down": [VOLUME, "down"],
        "ha.toggle": [f"{BIN}/home-assistant", "toggle", target],
        "ha.run": [f"{BIN}/home-assistant", "set", target, "run"],
        "deck.play": ["bash", "-c", PLAY], "deck.next": [f"{BIN}/deck", "ctl", "next"],
        "deck.previous": [f"{BIN}/deck", "ctl", "previous"], "deck.like": [f"{BIN}/deck", "ctl", "like"],
    }.get(kind)


# What may open a window or start a player that lives on. In a scope of its own, or it would be in this service's cgroup and
# end with it (#4456)
LIVES_ON = ("tasks", "bash")


def start(argv):
    """The process, reaped by itself when it ends; None when it didn't start"""
    lives_on = argv[0] in LIVES_ON
    if argv[0] == "tasks":
        argv = [f"{BIN}/tasks", *argv[1:]]
    try:
        return spawn(own_scope(argv) if lives_on else argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     start_new_session=True)
    except OSError as e:
        print(f"controllers: {argv[0]}: {e}", file=sys.stderr, flush=True)
        return None
