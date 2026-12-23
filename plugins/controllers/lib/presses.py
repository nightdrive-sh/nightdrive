"""What a pad or a button does: a command of the desktop's, started and left to itself, so a slow one holds nothing up."""
import os
import subprocess
import sys

CONFIG = os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config")
sys.path += [os.path.join(CONFIG, "hypr/scripts"), os.path.join(CONFIG, "signals")]
from actions import own_scope  # noqa: E402
from spawn import spawn  # noqa: E402

BIN = os.path.expanduser("~/.local/bin")
SINK = "@DEFAULT_AUDIO_SINK@"
OSD = "qs ipc call osd volume"
# The volume keys' own lines (config/hypr/bindings.lua)
UP = f"wpctl set-mute {SINK} 0; wpctl set-volume -l 1 {SINK} 5%+; {OSD}"
DOWN = f"wpctl set-volume {SINK} 5%-; {OSD}"
# Deck's player started first when none runs, as deck-ctl does; with none, next and the like have nothing to act on
PLAY = f'"{BIN}/deck-window" player && exec "{BIN}/deck" ctl toggle'


def command(kind, target=""):
    """The argv of an action; claude.run's is runs.py's"""
    return {
        "volume.up": ["bash", "-c", UP], "volume.down": ["bash", "-c", DOWN],
        "ha.toggle": [f"{BIN}/home-assistant", "toggle", target],
        "ha.run": [f"{BIN}/home-assistant", "set", target, "run"],
        "deck.play": ["bash", "-c", PLAY], "deck.next": [f"{BIN}/deck", "ctl", "next"],
        "deck.previous": [f"{BIN}/deck", "ctl", "previous"], "deck.like": [f"{BIN}/deck", "ctl", "like"],
    }[kind]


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
