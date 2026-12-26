"""The desktop nightdrive bench measures on, also from a shell outside it (#6052): one over ssh has no
HYPRLAND_INSTANCE_SIGNATURE or WAYLAND_DISPLAY, and bench ended in a traceback though the user was logged in.

session_env.py finds the running desktop, as for the other commands. Here is what only bench needs: it doesn't guess
between several, and it doesn't measure on a desktop whose state would spoil the numbers. Each reason is one line that
says what to do.
"""
import json
import os
import shutil
import subprocess

import session_env
from testwin_shot import locked

SAVER = "^qs -p .*/screensaver/(synthwave|rain|clock)$"     # as screensaver/stop matches them
TIMEOUT = 10        # s for Hyprland to answer
# What hyprland.lua gives the programs it starts and an app's speed or look depends on: Qt's interpreter in place of its
# JIT, NVIDIA's drivers. The user's systemd has none of them, so they are read from the desktop's own shell
ENGINE = ("QV4_FORCE_INTERPRETER", "QT_QPA_PLATFORM", "LIBVA_DRIVER_NAME", "__GLX_VENDOR_LIBRARY_NAME", "NVD_BACKEND")
VIRTUAL = "HEADLESS-"       # testwin's screens and the like: they have no light to go off


class NoDesktop(Exception):
    """Why nothing can be measured, for the one who ran it."""


def running(base):
    try:
        return sorted(n for n in os.listdir(base) if session_env.display(base, n))
    except OSError:
        return []


def shell_env(sig):
    """The environment of the shell (plain `qs`; an app's is `qs -p …`) of the desktop sig, None when it doesn't run."""
    r = subprocess.run(["pgrep", "-u", str(os.getuid()), "-x", "-f", "qs"], capture_output=True, text=True, check=False,
                       timeout=TIMEOUT)
    for pid in r.stdout.split():
        try:
            with open(f"/proc/{pid}/environ", encoding="utf-8", errors="replace") as f:
                env = dict(v.split("=", 1) for v in f.read().split("\0") if "=" in v)
        except OSError:         # ended in between
            continue
        if env.get(session_env.SIGNATURE) == sig:       # a sandbox's has another
            return env
    return None


def find(env):
    """The variables env lacks for the desktop: this shell's own, else the only one the user has running."""
    run = env.get("XDG_RUNTIME_DIR")
    if not run:
        raise NoDesktop("this shell has no XDG_RUNTIME_DIR, so the desktop can't be found: log in with ssh as the "
                        "desktop's user, not through su or sudo")
    base = os.path.join(run, "hypr")
    sig = env.get(session_env.SIGNATURE)
    own = session_env.display(base, sig)
    if own:     # chosen by hand it may come without its display
        return {"WAYLAND_DISPLAY": own}
    found = running(base)
    if len(found) > 1:
        raise NoDesktop(f"{len(found)} desktops run here: choose one with {session_env.SIGNATURE}=NAME before the "
                        f"command ({', '.join(found)})")
    extra = session_env.missing(env)
    if not extra:
        raise NoDesktop("no Nightdrive desktop of yours runs on this machine: log in on its screen first")
    return extra


def saver():
    """The screensaver runs: this session's, not a sandbox's (the same user in another PID namespace)."""
    r = subprocess.run(["pgrep", "--ns", str(os.getpid()), "--nslist", "pid", "-u", str(os.getuid()), "-f", SAVER],
                       capture_output=True, check=False, timeout=TIMEOUT)
    return r.returncode == 0


def monitors():
    try:
        r = subprocess.run(["hyprctl", "-j", "monitors"], capture_output=True, text=True, check=False, timeout=TIMEOUT)
        found = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        found = None
    if not isinstance(found, list):
        raise NoDesktop("Hyprland doesn't answer: look at the desktop itself")
    return found


def check():
    """NoDesktop when the desktop (this process's variables) is in a state that would spoil the numbers."""
    if locked():
        raise NoDesktop("the desktop is locked, and no window is drawn under the lock: unlock it first")
    screens = [m for m in monitors() if not m.get("name", "").startswith(VIRTUAL)]
    if screens and all(m.get("dpmsStatus") is False for m in screens):
        raise NoDesktop("the screen is off: wake it with a key or the mouse first")
    if saver():
        raise NoDesktop("the screensaver runs and takes the GPU: end it first (~/.config/screensaver/stop)")


def enter():
    """This process, and what it starts, on the desktop; NoDesktop says why not."""
    os.environ.update(find(os.environ))
    theirs = shell_env(os.environ[session_env.SIGNATURE])
    if theirs is None:
        raise NoDesktop("the desktop's shell doesn't run, so the apps' own settings aren't known: nightdrive restart")
    os.environ.update((k, theirs[k]) for k in session_env.SESSION if k in theirs)
    for k in ENGINE:        # one set by hand for a try stays
        if k in theirs:
            os.environ.setdefault(k, theirs[k])
    check()


class Awake:
    """Holds the idle timers for the run: over ssh nobody touches the desk, and it would lock in the middle. It lasts
    as long as our end of the pipe is open, so it ends with us however we end."""

    def __enter__(self):
        self.held = None
        if shutil.which("systemd-inhibit"):
            self.held = subprocess.Popen(
                ["systemd-inhibit", "--what=idle", "--who=nightdrive bench", "--why=Timing how fast apps open", "cat"],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return self

    def __exit__(self, *_):
        if self.held:
            self.held.stdin.close()
            self.held.wait()
