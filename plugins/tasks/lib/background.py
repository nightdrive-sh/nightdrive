#!/usr/bin/env python3
"""A helper of Tasks started so that it outlives the window: a build (build.py) or an action (action_state.py) goes on
when Tasks closes or reloads, and when the Claude turn that started it ends, which ends all in its unit. A systemd unit
of its own, else a process of its own."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# What a run needs of the caller's environment: a unit starts with the user manager's
CARRY = ("NIGHTDRIVE_TASKS_DIR", "NIGHTDRIVE_TASKS_CONFIG", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CONFIG_HOME",
         "WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "XDG_CURRENT_DESKTOP",     # a terminal's
         "SSH_AUTH_SOCK", "NIGHTDRIVE_TASKS_SSH",      # an action's that runs on another computer
         "NIGHTDRIVE_TASKS_WINDOW",      # the window that started it, told of its end (action_end.py)
         "NIGHTDRIVE_TASKS_NO_SIGNALS", "NIGHTDRIVE_BUILD_NO_NOTIFY", "NIGHTDRIVE_SIGNALS")


def path():
    """The caller's PATH, with the user's own commands (nightdrive, pnpm) in it: the user manager's has none, so a
    command that works in a terminal wasn't found here"""
    have = os.environ.get("PATH", "/usr/local/bin:/usr/bin").split(os.pathsep)
    local = os.path.expanduser("~/.local/bin")
    return os.pathsep.join(have + ([] if local in have else [local]))


def script(name, *args):
    """The command of one of lib/'s files"""
    return [sys.executable, str(HERE / name), *args]


def start(run):
    """run: the command. Returns at once"""
    quiet = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if shutil.which("systemd-run") and not os.environ.get("NIGHTDRIVE_BUILD_NO_UNIT"):
        env = [f"--setenv={k}={os.environ[k]}" for k in CARRY if k in os.environ] + [f"--setenv=PATH={path()}"]
        try:
            if subprocess.run(["systemd-run", "--user", "--collect", "--quiet", *env, "--"] + run, timeout=20,
                              **quiet).returncode == 0:
                return
        except subprocess.TimeoutExpired:
            return          # it may have started all the same: a second would run the command twice
        except OSError:
            pass
    subprocess.Popen(run, start_new_session=True, **quiet,
                     env={**{k: v for k, v in os.environ.items() if not k.startswith("NIGHTDRIVE_MCP")}, "PATH": path()})
