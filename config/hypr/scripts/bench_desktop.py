"""nightdrive bench's shell, launcher and menus (#5925), measured by bench_inside.py.

In a sandbox container of its own, gone after, so nothing opens on the user's desktop. On a machine without Podman, or
for the desk's own numbers (its plugins, its screens), --desk measures the desktop itself: it restarts the shell and
opens the launcher and the menus there, which take the keyboard, so agent-warn comes first.
"""
import json
import os
import shutil
import subprocess

import gpu_turn

SANDBOX = "bench"           # its container's --name
INSIDE = "/home/nd/nightdrive/config/hypr/scripts/bench_inside.py"      # the checkout, as the container has it
MENUS = ("calendar", "notifications", "system", "volume", "wifi")       # those on every desktop, one of each kind
ITEMS = ("shell", "launcher", *(f"menu-{m}" for m in MENUS))
ROUND_S = 90                # s at most for one round of all of them


class Failed(Exception):
    """Why there are no numbers, for the one who ran it."""


def result(cmd, rounds):
    """bench_inside.py's last line, read."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60 + rounds * ROUND_S,
                           check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Failed(str(e)) from e
    lines = r.stdout.strip().splitlines()
    try:
        return json.loads(lines[-1])
    except (IndexError, ValueError) as e:
        raise Failed(" ".join((r.stdout + r.stderr).strip().splitlines()[-3:]) or f"exit {r.returncode}") from e


def in_sandbox(root, items, cold, warm):
    name = f"{SANDBOX}-{os.getpid()}"
    box = [os.path.join(root, "config/sandbox/sandbox"), "--name", name]
    try:        # its turn on an Apple Silicon Mac's GPU, taken here: what `up` says of a wait isn't shown
        turn = gpu_turn.take("light")
    except gpu_turn.NoTurn as e:
        raise Failed(str(e)) from e
    try:
        up = subprocess.run([*box, "up"], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
        if up.returncode:
            # All it said: the ends of its logs are there, and the container they were in is gone (#6054)
            raise Failed("no sandbox:\n" + (up.stdout + up.stderr).strip())
        return result([*box, "exec", "python3", "-I", INSIDE, "sandbox", str(cold), str(warm), *items], cold + warm)
    finally:
        subprocess.run([*box, "down"], capture_output=True, stdin=subprocess.DEVNULL, check=False)
        # Its folder of state, which `down` keeps for the next `up` of the same name: this name never comes again
        cache = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
        shutil.rmtree(os.path.join(cache, "nightdrive", f"sandbox-{name}"), ignore_errors=True)
        turn.release()


def on_desk(root, items, cold, warm):
    scripts = os.path.join(root, "config/hypr/scripts")
    if subprocess.run([os.path.join(scripts, "agent-warn"), "the Launcher and menus, for a few minutes"],
                      stdout=subprocess.DEVNULL, check=False).returncode:
        raise Failed("the warning before the Launcher opens failed, so nothing was opened")
    return result(["python3", "-I", os.path.join(scripts, "bench_inside.py"), "desk", str(cold), str(warm), *items],
                  cold + warm)
