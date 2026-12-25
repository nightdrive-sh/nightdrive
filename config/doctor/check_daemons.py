"""The programs that run as long as the session does (hypr/daemons.lua: the lock's idle watch, the bar, the clipboard's
history …), each a unit of the user's systemd that scripts/daemon made: whether every one this session started is there.

scripts/daemon leaves a file for each it starts, with the Hyprland it was for: that is the list to compare with, as a
unit made on the fly leaves nothing behind when it is gone.
"""
import os

from found import Finding, Skip, live, run  # noqa: I001  found first: it puts hypr/scripts on sys.path
import session_env
import unit_failed as watch

PREFIX = "nightdrive-daemon-"
# Those that a script starts, not daemons.lua by their name: what starts each again
BY_SCRIPT = {"swaybg": "wallpaper restore", "easyeffects": "ee-follow start-ee"}


def started():
    """{name: whether it ended by itself with 0} of those this session's Hyprland started."""
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    signature = os.environ.get(session_env.SIGNATURE) or session_env.missing(os.environ).get(session_env.SIGNATURE)
    if not signature:
        raise Skip("no desktop session is running")
    folder = os.path.join(runtime, "nightdrive/daemons")
    names = {}
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            lines = f.read().split()
        if lines[:1] == [signature]:
            names[name] = "ended" in lines[1:]
    return names


def shown(names):
    """{name: its unit's properties}."""
    out = run(["systemctl", "--user", "show", "-p", "Id,LoadState,ActiveState,SubState", "--",
               *(f"{PREFIX}{n}.service" for n in names)])
    if not out or out[0] != 0:
        raise Skip("the user's systemd doesn't answer")
    blocks = [dict(line.split("=", 1) for line in b.splitlines() if "=" in line) for b in out[1].strip().split("\n\n")]
    return {b["Id"][len(PREFIX):-len(".service")]: b for b in blocks if b.get("Id", "").startswith(PREFIX)}


def again(name):
    """The command that starts it, in the session's environment."""
    script = BY_SCRIPT.get(name)
    if script:
        return [os.path.join(live(), "config/hypr/scripts", script.split()[0]), *script.split()[1:]]
    return ["hyprctl", "eval", f'NightdriveDaemon("{name}")']


def finding(name, props):
    start = again(name)
    command = " ".join(start) if name in BY_SCRIPT else f"hyprctl eval '{start[-1]}'"
    unit = f"{PREFIX}{name}.service"
    if props.get("LoadState") != "loaded" or props.get("ActiveState") in ("inactive", "failed"):
        return Finding("error", f"{name} isn't running", "It started with the session and is gone.",
                       "Start it:", command, start)
    return Finding("error", f"{name} keeps failing and restarting", watch.last_error(unit),
                   f"Its log tells why: nightdrive unit-failed log {unit}. To start it afresh:", command, start)


def check():
    names = started()
    if not names:
        raise Skip("this session began before its programs were supervised: they are from the next login on")
    units = shown(names)
    found, ended = [], 0
    for name in names:
        props = units.get(name, {})
        if props.get("SubState") == "running":
            continue
        if names[name]:       # nothing for it to do on this machine, or quit from its menu
            ended += 1
        else:
            found.append(finding(name, props))
    text = f"{len(names) - ended} running, each started again if it dies"
    return found, text + (f" ({ended} more had nothing to do here)" if ended else "")
