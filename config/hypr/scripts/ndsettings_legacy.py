"""Where the shared settings were before they moved into ~/.config/nightdrive/settings/ (#3358, #3360), and how each
old file reads as the area's keys: the table ndsettings.py's migration works from. Pure: paths are relative to HOME,
each convert(text) returns {key: value} ({} or ValueError: nothing to take, as the old file's readers took it).

- LEGACY: area -> [(old file, convert)], the old file removed once its keys are in the area's file.
- MOVES: a file or folder that isn't JSON keys (your themes, Claude's write instructions) moved whole into the folder.
- PLUGINS_OFF: the marker folder `nightdrive plugins off` keeps. It stays (the desktop's units and scripts read it,
  written from the setting now); it only seeds the setting once, as this machine's own value, as off was per machine.
"""
import json
import re

STATE = ".local/state"
ND = ".local/state/nightdrive"


def _text(key):
    def convert(text):
        return {key: text.strip()} if text.strip() else {}
    return convert


def _int(key):
    return lambda text: {key: int(text.strip())}


def _json(key):
    def convert(text):
        v = json.loads(text)
        return {key: v} if isinstance(v, dict) else {}
    return convert


def _keys(*keys):
    """A JSON object whose keys are the area's: bar-items.json's hidden and order, notifications.json's seconds."""
    def convert(text):
        v = json.loads(text)
        return {k: v[k] for k in keys if k in v} if isinstance(v, dict) else {}
    return convert


def _lines(key):
    def convert(text):
        items = [x.strip() for x in text.splitlines() if x.strip()]
        return {key: items} if items else {}
    return convert


def app_keys(text):
    """KEY<TAB>APP.desktop (or -) a line -> {KEY: APP}: a key each, so two machines' keys merge one by one."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z0-9])\t(\S+)$", line)
        if m:
            out[m.group(1).upper()] = m.group(2)
    return out


def apps(text):
    """{"shown": [ids], "hidden": [ids]} -> {id: "shown"|"hidden"}: an app each, so pins on two machines merge."""
    v = json.loads(text)
    out = {}
    if isinstance(v, dict):
        for state in ("shown", "hidden"):
            for i in v.get(state) or []:
                if isinstance(i, str):
                    out[i] = state
    return out


def sounds(text):
    """"<kind> <name>" lines (regular plip, system off, level 60) -> sound_<kind>; the last line of a kind wins, as
    the script read it."""
    out = {}
    for line in text.splitlines():
        k, _, v = line.strip().partition(" ")
        if k and v.strip():
            v = v.strip()
            out["sound_" + k] = int(v) if k == "level" and v.isdigit() else v
    return out


def launcher(text):
    """{"fuzzy": true, "comma": false, …}: the switches as they are."""
    v = json.loads(text)
    return {k: x for k, x in v.items() if isinstance(x, bool)} if isinstance(v, dict) else {}


def clock_mode(text):
    """The clock's format, 0-3 (topbar/scripts/clock); anything else read as unset."""
    v = text.strip()
    return {"mode": int(v)} if v in ("0", "1", "2", "3") else {}


def autostart(text):
    """A .desktop id a line -> {id: "on"}: an app each, so what two machines add or remove merges."""
    return {x.strip(): "on" for x in text.splitlines() if x.strip()}


def idle(text):
    """"saver 10", "off 30", "style rain" lines -> their keys (minutes as numbers)."""
    out = {}
    for line in text.splitlines():
        k, _, v = line.strip().partition(" ")
        v = v.strip()
        if k in ("saver", "off") and v.isdigit():
            out[k] = int(v)
        elif k == "style" and v:
            out[k] = v
    return out


LEGACY = {
    "theme": [
        (f"{STATE}/theme-color", _text("color")),
        (f"{ND}/theme-look.json", _json("look")),
        (f"{ND}/theme-name", _text("name")),
    ],
    "bar": [
        (f"{STATE}/bar-opacity", _int("opacity")),
        (f"{STATE}/bar-icons", _text("icons")),
        (f"{STATE}/bar-highlight", _text("highlight")),
        (f"{STATE}/bar-icon-opacity", _int("icon_opacity")),
        (f"{ND}/bar-items.json", _keys("hidden", "order")),
    ],
    "app-keys": [(f"{ND}/app-keys", app_keys)],
    "apps": [(f"{ND}/apps.json", apps)],
    "notifications": [
        (f"{ND}/notifications.json", _keys("seconds")),
        (f"{ND}/sounds", sounds),
    ],
    "idle": [(f"{ND}/idle", idle)],
    "home": [(f"{ND}/home-favorites", _lines("favorites"))],
    "clock": [
        (f"{ND}/clock-mode", clock_mode),
        (f"{ND}/date-style", _text("style")),
    ],
    "launcher": [(f"{ND}/launcher.json", launcher)],
    "autostart": [(f"{ND}/autostart", autostart)],
}

# (old path under HOME, its path in the folder): a file whose own text is the setting, or a folder of them
MOVES = [
    (".config/nightdrive/themes", "themes"),
    (".config/nightdrive/claude-write.txt", "claude/write.txt"),
]

# What the code before writes in an area's old file by itself when it finds none (scripts/autostart's first run)
SEEDED = {"autostart": {"com.onepassword.OnePassword.desktop": "on"}}

PLUGINS_OFF = f"{ND}/plugins-off"
