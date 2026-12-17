"""testwin's guards on a picture (#4241): the session's lock, under which no window is drawn, and a picture of one
colour, which a window that hasn't drawn (or something over it) gives.

A run of #3513 got black pictures of Tasks and Inbox, and "a launcher or menu kept the keyboard" from testwin check:
the machine had just started and the login screen (greeter/lock.qml, a session lock) was still up. Hyprland draws only
the lock's surfaces while locked, on the test screen too, so grim got black, and the lock's own surfaces held the
keyboard. Nothing said why; now testwin does.
"""
import os
import subprocess

# The lock's processes, as config/companion/lib/presence.py knows them: Nightdrive's own lock (the login screen at an
# autologin start too) and hyprlock, which takes over when it keeps dying
LOCKS = (["-f", "[q]s -p .*/greeter/lock\\.qml"], ["-x", "hyprlock"])


def locked():
    """The session is locked: only this session's processes (a sandbox container's runs as the same user)."""
    mine = ["pgrep", "--ns", str(os.getpid()), "--nslist", "pid", "-u", str(os.getuid())]
    for match in LOCKS:
        try:
            if subprocess.run(mine + match, capture_output=True, text=True, timeout=5).stdout.strip():
                return True
        except (OSError, subprocess.TimeoutExpired):
            pass
    return False


LOCKED = ("the session is locked (the login screen after a start, or the lock): Hyprland draws no window under it, "
          "so the picture would be black and keys go nowhere. Try again once it is unlocked")


def one_colour(ppm):
    """A binary PPM (P6, 8 bits, as grim -t ppm writes it): its one colour as "#rrggbb", or None when it has more."""
    fields, i = [], 0
    while len(fields) < 4:          # magic, width, height, maxval, separated by whitespace (no comments from grim)
        while i < len(ppm) and ppm[i:i + 1].isspace():
            i += 1
        j = i
        while j < len(ppm) and not ppm[j:j + 1].isspace():
            j += 1
        if j == i:
            raise ValueError("not a PPM")
        fields.append(ppm[i:j])
        i = j
    if fields[0] != b"P6" or fields[3] != b"255":
        raise ValueError("not an 8-bit P6 PPM")
    data = ppm[i + 1:]
    n = int(fields[1]) * int(fields[2])
    if n == 0 or len(data) < 3 * n:
        raise ValueError("a short PPM")
    first = data[:3]
    return "#" + first.hex() if data[:3 * n] == first * n else None


def blank(region):
    """The colour of region ("X,Y WxH" in the layout) when it is all one, by another grab as PPM; None otherwise, or
    when grim can't say."""
    try:
        r = subprocess.run(["grim", "-t", "ppm", "-g", region, "-"], capture_output=True, timeout=20)
        return one_colour(r.stdout) if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


# Hyprland's layer levels above the windows: top and overlay (0 background, 1 bottom are under them)
ABOVE = ("2", "3")


def covering(layers, output, box, is_test):
    """The namespaces of the layers over box ((x, y, w, h) in the layout) on output, from `hyprctl -j layers`, but a
    test program's own (is_test(pid)): what grim gets instead of the window. The screensaver's black windows on every
    screen made each picture black while the user was away, with nothing saying why (#4897)."""
    x, y, w, h = box
    found = []
    screen = layers.get(output) if isinstance(layers, dict) else None
    levels = (screen or {}).get("levels") or {}
    for level in ABOVE:
        for l in levels.get(level) or []:
            if (l.get("x", 0) < x + w and x < l.get("x", 0) + l.get("w", 0) and l.get("y", 0) < y + h
                    and y < l.get("y", 0) + l.get("h", 0) and not is_test(l.get("pid", 0))):
                found.append(l.get("namespace") or "?")
    return sorted(set(found))
