"""Which action each control does: the device's own to start with (devices/*.json's start), and what the user picked over
them, in the shared settings (controllers.json, docs/sync.md), so it is the same on every computer.

A key per control, "launchkey-mk3.knob1": "volume.system" ("" for none), and not an object per device: a sync then merges
two computers' changes control by control, and a computer may have its own for one of them (`nightdrive sync`'s machines/).
"""
import os
import re
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../../config/hypr/scripts"))
import ndsettings  # noqa: E402

AREA = "controllers"
# What an action needs: a turn (a knob, a wheel), a press (a pad, a button) or a move (a stick); target: the Home Assistant domains it takes.
# Locks and covers aren't among them on purpose: a pad bumped mustn't open a door. icon and short (its name where there is
# little room): for the window; lit: it shows as a pad's light, so the window offers it on pads only.
ACTIONS = {
    "volume.system": {"for": "turn", "group": "Volume", "name": "System volume", "icon": "volume-2", "short": "System"},
    "volume.deck": {"for": "turn", "group": "Volume", "name": "Deck's volume", "icon": "music", "short": "Deck"},
    "volume.call": {"for": "turn", "group": "Volume", "name": "A call's volume", "icon": "phone", "short": "Call"},
    "volume.up": {"for": "press", "group": "Volume", "name": "Volume up", "icon": "volume-2"},
    "volume.down": {"for": "press", "group": "Volume", "name": "Volume down", "icon": "volume-1"},
    "brightness.builtin": {"for": "turn", "group": "Brightness", "name": "Built-in display", "icon": "sun", "short": "Built-in"},
    "ha.dim": {"for": "turn", "group": "Home Assistant", "name": "Dim a light", "icon": "lightbulb", "target": ("light",)},
    "ha.toggle": {"for": "press", "group": "Home Assistant", "name": "On and off", "icon": "lightbulb",
                  "target": ("light", "switch", "fan", "input_boolean")},
    "ha.run": {"for": "press", "group": "Home Assistant", "name": "Run a scene or a script", "icon": "clapperboard", "target": ("scene", "script")},
    "claude.run": {"for": "press", "group": "Claude", "name": "Claude run", "icon": "bot", "lit": True},
    "deck.play": {"for": "press", "group": "Deck", "name": "Play, pause", "icon": "play", "short": "Play"},
    "deck.next": {"for": "press", "group": "Deck", "name": "Next song", "icon": "skip-forward", "short": "Next"},
    "deck.previous": {"for": "press", "group": "Deck", "name": "Previous song", "icon": "skip-back", "short": "Previous"},
    "deck.like": {"for": "press", "group": "Deck", "name": "Like the song", "icon": "heart", "short": "Like"},
    "desktop.launcher": {"for": "press", "group": "Desktop", "name": "Launcher", "icon": "rocket"},
    "desktop.games": {"for": "press", "group": "Desktop", "name": "Games", "icon": "gamepad-2"},
    "desktop.bigpicture": {"for": "press", "group": "Desktop", "name": "Big Picture", "icon": "tv"},
    "window.next": {"for": "press", "group": "Desktop", "name": "Next window", "icon": "arrow-right"},
    "window.previous": {"for": "press", "group": "Desktop", "name": "Previous window", "icon": "arrow-left"},
    "workspace.next": {"for": "press", "group": "Desktop", "name": "Next workspace", "icon": "chevron-right"},
    "workspace.previous": {"for": "press", "group": "Desktop", "name": "Previous workspace", "icon": "chevron-left"},
    "key.enter": {"for": "press", "group": "Desktop", "name": "Open what is picked", "icon": "corner-down-left", "short": "Open"},
    "key.back": {"for": "press", "group": "Desktop", "name": "Back", "icon": "undo-2"},
    "key.up": {"for": "press", "group": "Desktop", "name": "Move up", "icon": "arrow-up"},
    "key.down": {"for": "press", "group": "Desktop", "name": "Move down", "icon": "arrow-down"},
    "key.left": {"for": "press", "group": "Desktop", "name": "Move left", "icon": "move-left"},
    "key.right": {"for": "press", "group": "Desktop", "name": "Move right", "icon": "move-right"},
    "key.move": {"for": "move", "group": "Desktop", "name": "Move in lists", "icon": "move", "short": "Move"},
    "key.scroll": {"for": "move", "group": "Desktop", "name": "Scroll", "icon": "scroll-text"},
}
USED = {"turn": "turned", "press": "pressed", "move": "moved"}
ENTITY = re.compile(r"[a-z_]+\.[a-z0-9_]+")


def split(action):
    """"ha.dim:light.study" -> ("ha.dim", "light.study")"""
    kind, _, target = action.partition(":")
    return kind, target


def problem(control, action):
    """Why a control can't have an action, in words; None when it can"""
    kind, target = split(action)
    a = ACTIONS.get(kind)
    if not a:
        return f"no action {kind!r} (controllers actions lists them)"
    if a["for"] != control["for"]:
        return f"{control['name']} is {USED[control['for']]}, and {kind} isn't for that"
    if a.get("lit") and not control.get("light"):
        return f"{control['name']} has no light, and {kind} shows as one"
    if control.get("springs"):
        return f"{control['name']} springs back to its middle, so it can't set a level: only its signal is of use"
    want = a.get("target")
    if not want:
        return f"{kind} takes no target" if target else None
    if not ENTITY.fullmatch(target) or target.split(".")[0] not in want:
        return f"{kind} needs an entity: {kind}:{want[0]}.something ({', '.join(want)})"
    return None


def actions(device, values=None):
    """{control: action} of a device now; a value that can't be (a newer Nightdrive's, a typo) is as none"""
    values = ndsettings.read(AREA) if values is None else values
    out = {}
    for cid, c in device.controls.items():
        a = values.get(f"{device.id}.{cid}", device.start.get(cid, ""))
        if isinstance(a, str) and a and not problem(c, a):
            out[cid] = a
    return out


def put(device, control, action):
    """action: "" for none, None for the device's own again"""
    ndsettings.update(AREA, {f"{device.id}.{control}": action})
