"""How large nightdrive connect's window shows the other computer's screen (#5065), and the choice remembered per
computer.

A choice is "auto", "fit" or a number, read as a display scale here: the other computer's apps look as they would on a
screen here at that scale. "auto" is this screen's own scale, so its apps look the same size as this computer's (a PC
at 1.25 seen from a laptop at 2: each of its pixels takes 2 / 1.25 = 1.6 of the laptop's). "fit" scales the whole
screen into the window, as before. Only this window changes: the other computer's screen keeps its scale.

With a screen made there for the window (#5071, farscreen.py) the choice is that screen's own scale instead, and its
size the window's (screen()): its apps lay themselves out anew, and nothing is scaled or panned here.

The choices are kept in ~/.local/state/nightdrive/connect/scale.json ({NAME: choice}): which one suits depends on the
screens of both computers, so it isn't a shared setting.
"""
import json
import math
import os

import known

STEPS = [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3]   # what − and + in the window go through
LOW, HIGH = 0.25, 4
UNIT = 120                # Hyprland's scales are whole 120ths (Wayland's fractional-scale)
LEAST = (480, 300)        # logical px of a screen made for the window, however small the window is
MOST = 8192               # its own px on a side


def parse(text):
    """A choice from the user's words: "auto", "fit" or a number LOW…HIGH; ValueError says why not."""
    t = (text or "").strip().lower()
    if t in ("auto", "fit"):
        return t
    try:
        n = float(t)
    except ValueError:
        raise ValueError(f"a scale is auto, fit or a number such as 1.5 ({text!r} isn't)") from None
    if not LOW <= n <= HIGH:
        raise ValueError(f"a scale is between {LOW:g} and {HIGH:g} ({text} isn't)")
    return f"{n:g}"


def zoom(choice, far, here):
    """The window's (GTK's logical) pixels per pixel of the other screen, or None to fit. far: the other screen's
    scale; here: this screen's. A logical pixel here is `here` real ones, so auto (here / far real ones) is 1 / far."""
    if choice == "fit":
        return None
    far = far if far and far > 0 else 1
    here = here if here and here > 0 else 1
    s = here if choice == "auto" else float(choice)
    return s / (far * here)


def screen(width, height, here, choice):
    """The screen to make on the other computer for a window of this size (GTK's logical px) on a screen here at scale
    here: "WxH@SCALE" in its own pixels, one for each real one of the window's. Hyprland takes only a scale that
    divides the size into whole logical px, so the size gives way by the few that takes."""
    here = here if here and here > 0 else 1
    s = here if choice in ("auto", "fit") else float(choice)
    k = round(min(max(s, 0.5), HIGH) * UNIT)
    whole = UNIT // math.gcd(k, UNIT)   # logical px: each multiple of this is whole real ones
    px = []
    for side, least in zip((width, height), LEAST):
        n = max(math.ceil(least / whole), math.floor(min(side * here, MOST) * UNIT / k / whole + 1e-6))
        px.append(n * whole * k // UNIT)
    return f"{px[0]}x{px[1]}@{round(k / UNIT, 6):g}"


def pixels(size):
    """(width, height) of a "WxH@SCALE"."""
    w, h = size.split("@")[0].split("x")
    return int(w), int(h)


def step(choice, here, up):
    """The next of STEPS above (up) or below the scale choice stands for (fit and auto count as this screen's)."""
    s = here if choice in ("auto", "fit") else float(choice)
    if up:
        nxt = [x for x in STEPS if x > s + 1e-6]
        return f"{nxt[0]:g}" if nxt else f"{STEPS[-1]:g}"
    nxt = [x for x in STEPS if x < s - 1e-6]
    return f"{nxt[-1]:g}" if nxt else f"{STEPS[0]:g}"


def path():
    return os.path.join(known.state_dir(), "connect", "scale.json")


def _read():
    try:
        with open(path()) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def remembered(name):
    """The choice last made for computer name: "auto" without one (or a broken file)."""
    try:
        return parse(str(_read().get(name, "auto")))
    except ValueError:
        return "auto"


def remember(name, choice):
    """Keeps choice for name, written whole (a temp file, then a rename). "auto" is the default: removed, not kept."""
    if not known.NAME_RE.match(name or ""):
        return
    data = _read()
    if choice == "auto":
        if name not in data:
            return
        data.pop(name)
    else:
        data[name] = parse(choice)
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    tmp = path() + f".{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path())
