"""A virtual screen: a headless output with its line in the state file that config/hypr/virtual-display.lua reads (its
size, scale, place and workspace). VNC Display's devices (serve.py) and Companion's Desktop view in Extend
(config/companion/lib/vncshare.py, #4395) make and remove theirs with this, so both settle and leave the same way.
"""
import json
import os
import subprocess
import tempfile
import time

STATE = os.path.expanduser("~/.local/state/nightdrive/virtual-displays")   # bin/vnc-display, virtual-display.lua
SETTLE = 0.3   # seconds after the display has its workspace before wayvnc starts on it (make_output)
FIRST_WORKSPACE, LAST_WORKSPACE = 9, 6   # as virtual-display.lua: from the top down, 1–5 stay on the desk
MAIN_WORKSPACE = 1   # where the display's windows go when it goes: the main screen's, as virtual-display.lua keeps it
MAKE_TRIES, MAKE_STEP = 40, 0.25   # 10 s for Hyprland to give a new output its size, scale and workspace


def out(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def outputs():
    try:
        return {m["name"] for m in json.loads(out("hyprctl", "-j", "monitors", "all"))}
    except (ValueError, KeyError, TypeError):
        return set()


def set_line(output, line=None):
    """The output's line in the state file replaced where it is, or added last, or removed without a line (as
    bin/vnc-display's set_state: its place in the file is its order on a side of the desk). Written whole, as Hyprland
    may read it at any moment."""
    try:
        with open(STATE) as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        lines = []
    if not lines and line:
        lines = ["# Virtual screens: vnc-display add (plugins/vnc-display); read by config/hypr/virtual-display.lua"]
    kept, done = [], False
    for old in lines:
        if old.split()[:1] == [output]:
            if line and not done:
                kept.append(line)
                done = True
            continue
        kept.append(old)
    if line and not done:
        kept.append(line)
    if kept == lines:
        return
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(STATE), prefix=".virtual-displays.")
    with os.fdopen(fd, "w") as f:
        f.write("".join(x + "\n" for x in kept))
    os.replace(tmp, STATE)


def has_line(output):
    try:
        with open(STATE) as f:
            return any(line.split()[:1] == [output] for line in f)
    except OSError:
        return False


def free_workspace(output=None):
    """The highest of 9–6 no other line has (bin/vnc-display's free_workspace, virtual-display.lua's order), or None"""
    taken = set()
    try:
        with open(STATE) as f:
            for line in f:
                w = line.split()
                if len(w) >= 5 and not w[0].startswith("#") and w[0] != output:
                    taken.add(w[4])
    except OSError:
        pass
    return next((n for n in range(FIRST_WORKSPACE, LAST_WORKSPACE - 1, -1) if str(n) not in taken), None)


def wanted(output):
    """What the state file gives the output once Hyprland has set it up: (width, height, scale, workspace), or None.
    A line without a workspace (virtual-display.lua picks a free one) waits for none."""
    try:
        with open(STATE) as f:
            for line in f:
                w = line.split()
                if len(w) >= 4 and w[0] == output:
                    width, height = w[1].split("@")[0].split("x")
                    return int(width), int(height), float(w[2]), int(w[4]) if len(w) >= 5 else None
    except (OSError, ValueError):
        pass
    return None


def current(output):
    """The same as Hyprland has it now, or None while the output isn't there."""
    try:
        for m in json.loads(out("hyprctl", "-j", "monitors", "all")):
            if m["name"] == output:
                return m["width"], m["height"], float(m["scale"]), m["activeWorkspace"]["id"]
    except (ValueError, KeyError, TypeError):
        pass
    return None


def settled(now, want):
    return now is not None and (want is None or now[:3] == want[:3] and want[3] in (None, now[3]))


def make_output(output, log=print):
    """The output, once Hyprland has settled it: a new output reloads the config and moves the workspaces
    (display.lua's monitor.added), and wayvnc capturing then, as the client moves its pointer, dies ("Fatal error while
    capturing", #1801). A headless output also comes at a size of its own, the device's only after the reload. So
    wayvnc waits for the output to have its size, scale and workspace, and SETTLE more; the device waits on the socket
    meanwhile."""
    start = time.monotonic()
    if output not in outputs():
        out("hyprctl", "output", "create", "headless", output)
    want = wanted(output)
    for _ in range(MAKE_TRIES):
        if settled(current(output), want):
            log(f"{output} set up in {time.monotonic() - start:.1f} s")
            time.sleep(SETTLE)
            return True
        time.sleep(MAKE_STEP)
    log(f"{output} not as the state file has it after 10 s: {current(output)}, not {want}")
    return output in outputs()   # better a display than none


def remove_output(output):
    """Its windows to the main screen's workspace first, quietly (the desk's focus stays): once the output is gone,
    Hyprland would move its workspace to the desk's screen as a workspace of its own, with an icon in the bar."""
    try:
        here = {w["id"] for w in json.loads(out("hyprctl", "-j", "workspaces")) if w.get("monitor") == output}
        windows = [c["address"] for c in json.loads(out("hyprctl", "-j", "clients"))
                   if c.get("workspace", {}).get("id") in here]
    except (ValueError, TypeError, AttributeError):
        windows = []
    for a in windows:
        out("hyprctl", "dispatch",
            f'hl.dsp.window.move({{ workspace = {MAIN_WORKSPACE}, follow = false, window = "address:{a}" }})')
    if output in outputs():
        out("hyprctl", "output", "remove", output)
