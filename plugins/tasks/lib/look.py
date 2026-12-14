#!/usr/bin/env python3
"""A project's (list's) own icon and colour (#3882), so Nightdrive, Deck and Ferry tell apart in the sidebar, the rows
and a task's page:

    tasks list-look LIST [--icon NAME|""] [--color NAME|#RRGGBB|""]    set them ("" goes back to the plain folder)
    tasks list-look LIST --pinned yes|no                              pin it to the sidebar or not (pin.py, #3908)
    tasks list-look LIST --archived yes|no                            archive it or not (archive.py, #3945)
    tasks list-look --palette                                         the colours and icons offered

Both are files in the list's folder beside `displayname`, so the Hub syncs them with the tasks (its tasks_rule takes
every file of a list's folder): `color` is the one vdirsyncer's metasync keeps a CalDAV calendar's colour in
(#RRGGBB), so a sync to a server later carries it as the calendar's colour; `icon` is Nightdrive's own, a lucide name
from Icons.qml. A change is a snapshot like a rename's, so ⌘Z and `tasks restore` take it back.
"""

import json
import re
from pathlib import Path

import archive
import pin
import store

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
ICON_RE = re.compile(r"^[a-z0-9-]{1,40}$")

# The theme's colours, as Calendar offers them (plugins/calendar/lib/colors.py): fixed values, not the current theme's,
# so a project keeps its colour when the theme changes. The kit's, which Home's groups have too (#5127)
PALETTE = [(p["name"], p["color"]) for p in json.loads(
    (Path(__file__).resolve().parents[3] / "config/quickshell/kit/palette.json").read_text())]

# The icons the window's picker offers first: things projects are about. Any other of the font's is a search away
# there (IconPicker.qml, #4814), and any lucide name works from the command
ICONS = [
    "folder", "moon-star", "rocket", "code", "terminal", "bot", "puzzle", "sparkles",
    "disc-3", "music", "film", "camera", "palette", "gamepad-2", "trophy", "book",
    "ship", "sailboat", "anchor", "car", "plane", "tent", "mountain", "globe",
    "house", "wrench", "hammer", "leaf", "flame", "zap", "heart", "star",
    "briefcase", "mail", "calendar", "shopping-cart", "utensils", "dumbbell", "gift", "graduation-cap",
]


def read(lst, name):
    f = lst["path"] / name
    try:
        return f.read_text(encoding="utf-8").strip() if f.is_file() else ""
    except (OSError, UnicodeDecodeError):
        return ""


def of(lst):
    """{icon, color} of a list: "" for what it hasn't set (the window draws the plain folder in the text's colour)"""
    icon, color = read(lst, "icon"), read(lst, "color")
    # metasync may write a CalDAV colour with its alpha (#RRGGBBAA): the colour is its first six
    if re.match(r"^#[0-9a-fA-F]{8}$", color):
        color = color[:7]
    return {"icon": icon if ICON_RE.match(icon) else "", "color": color.lower() if HEX_RE.match(color) else ""}


def parse_color(text):
    """A palette name or #RRGGBB as "#rrggbb", "" for none; else ValueError"""
    text = (text or "").strip().lower()
    if not text:
        return ""
    named = dict(PALETTE).get(text)
    if named:
        return named
    if HEX_RE.match(text):
        return text
    raise ValueError(f"No colour {text!r}: one of {', '.join(n for n, _ in PALETTE)}, or #RRGGBB.")


def parse_icon(text):
    text = (text or "").strip().lower()
    if text and not ICON_RE.match(text):
        raise ValueError(f"No icon {text!r}: a lucide icon's name, such as {', '.join(ICONS[:4])}.")
    return text


@store.locked()
def cmd_look(a):
    if a.palette:
        out = {"colors": [{"name": n, "color": c} for n, c in PALETTE], "icons": ICONS}
        return out if a.json else "\n".join(f"{n:<10} {c}" for n, c in PALETTE) + "\n\n" + " ".join(ICONS)
    if not a.list:
        raise ValueError("Which list? tasks list-look LIST --icon NAME --color NAME")
    lst = store.find_list(a.list)
    if a.icon is None and a.color is None and a.pinned is None and a.archived is None:
        return said(lst, a, None)
    files = {}
    if a.icon is not None:
        files[lst["path"] / "icon"] = parse_icon(a.icon)
    if a.color is not None:
        files[lst["path"] / "color"] = parse_color(a.color)
    pins = {}
    keep = archive.of(lst) if a.archived is None else yes(a.archived, "--archived")
    if a.pinned is not None:
        if yes(a.pinned, "--pinned") and keep:
            raise ValueError(f"{lst['name']} is archived: unarchive it first.")
        pins = pin.plan(lst, on=yes(a.pinned, "--pinned"), unarchiving=True)
    if a.archived is not None:
        # Archiving unpins: archive.plan's pin files after those of --pinned, which then can only say no
        pins = {**pins, **archive.plan(lst, keep)}
    sid = store.snapshot(list(files) + list(pins))     # a file not there yet is None in it, so the undo takes it away
    for p, value in files.items():
        if value:
            store.write(p, value + "\n")
        elif p.is_file():
            p.unlink()
    pin.apply(pins)
    store.settle(sid, names=True)
    return said(lst, a, sid)


def yes(value, flag):
    v = value.strip().lower()
    if v not in ("true", "false", "yes", "no", "on", "off"):
        raise ValueError(f"{flag} is yes or no.")
    return v in ("true", "yes", "on")


def said(lst, a, sid):
    now = dict(of(lst), pinned=pin.of(lst), archived=archive.of(lst))
    if a.json:
        return dict(now, id=lst["id"], name=lst["name"], **({"undo": sid} if sid else {}))
    return (f"{lst['name']}: {now['icon'] or 'folder'}, {now['color'] or 'no colour'}"
            + (", archived." if now["archived"] else f", pinned {now['pinned']}." if now["pinned"] else ", not pinned."))


def add_commands(command):
    """The command in cli.py's parser: command(name, fn) gives a subparser with --json"""
    c = command("list-look", cmd_look)
    c.add_argument("--icon")
    c.add_argument("--color")
    c.add_argument("--pinned")
    c.add_argument("--archived")
    c.add_argument("--palette", action="store_true")
    c.add_argument("list", nargs="?")
