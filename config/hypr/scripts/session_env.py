#!/usr/bin/python3 -I
"""The desktop's session for a command that runs outside it (#5019): `nightdrive sync` or `plugins off` over ssh has no
HYPRLAND_INSTANCE_SIGNATURE or WAYLAND_DISPLAY, so its hyprctl and `qs ipc` failed though the user was logged in.

  session_env.py   the missing variables as shell exports (bin/nightdrive.d/plugins.sh), nothing when none are

The running Hyprland is found in $XDG_RUNTIME_DIR/hypr, so only this user's own; the rest of the session's variables
come from the user's systemd, which autostart.lua gives them to. That keeps them after a logout, so a signature is taken
only when its Hyprland still runs. Without XDG_RUNTIME_DIR nothing is looked for, never /run/user/UID: a test's bare
environment mustn't reach the user's desktop (#3816).
"""
import os
import shlex
import subprocess

SIGNATURE = "HYPRLAND_INSTANCE_SIGNATURE"
# The desktop's values over this shell's: ssh has ones of its own (a tty session type, a forwarded DISPLAY)
SESSION = ("DISPLAY", "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE", "QT_QPA_PLATFORMTHEME")
# Only where this shell has none
IF_UNSET = ("DBUS_SESSION_BUS_ADDRESS", "XDG_DATA_DIRS")
TIMEOUT = 5     # s


def display(base, sig):
    """The Wayland display of a running Hyprland's instance folder, or None when it doesn't run (a crash leaves the
    folder). Its lock file has the pid and the display, a line each; hyprctl finds the instances by it too."""
    if not sig or "/" in sig:
        return None
    path = os.path.join(base, sig)
    try:
        with open(os.path.join(path, "hyprland.lock")) as f:
            pid, wayland = f.read().split()[:2]
    except (OSError, ValueError):
        return None
    running = pid.isdigit() and os.path.exists("/proc/" + pid)
    return wayland if running and os.path.exists(os.path.join(path, ".socket.sock")) else None


def newest(base):
    try:
        names = [n for n in os.listdir(base) if display(base, n)]
        return max(names, key=lambda n: os.path.getmtime(os.path.join(base, n)), default=None)
    except OSError:
        return None


def manager(env):
    """The environment of the user's systemd."""
    try:
        out = subprocess.run(["systemctl", "--user", "show-environment"], env=env, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, timeout=TIMEOUT).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    pairs = (line.split("=", 1) for line in out.splitlines() if "=" in line)
    return {k: v for k, v in pairs if not v.startswith("$'")}      # quoted: none of ours need it


def missing(env):
    """{name: value} to add to env for the desktop's session: {} in the session itself, or when there is none."""
    run = env.get("XDG_RUNTIME_DIR")
    if not run:
        return {}
    base = os.path.join(run, "hypr")
    if display(base, env.get(SIGNATURE)):
        return {}
    if not newest(base):
        return {}
    theirs = manager(env)
    sig = theirs.get(SIGNATURE)
    if not display(base, sig):
        sig, theirs = newest(base), {}
    wayland = sig and display(base, sig)
    if not wayland:
        return {}       # logged out meanwhile
    out = {SIGNATURE: sig, "WAYLAND_DISPLAY": wayland}
    out.update((k, theirs[k]) for k in SESSION if k in theirs)
    out.update((k, theirs[k]) for k in IF_UNSET if k in theirs and not env.get(k))
    return out


if __name__ == "__main__":
    for name, value in missing(os.environ).items():
        print("export %s=%s" % (name, shlex.quote(value)))
