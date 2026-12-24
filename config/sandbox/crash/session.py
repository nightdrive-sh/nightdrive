"""The session's own processes: what hypr/autostart.lua starts with Hyprland, outside systemd. Quickshell and hypridle
have a supervisor each (desktop-shell, idle); most of the rest have none, and stay away until the next login.

Read from the running session, not from a list: every process in Hyprland's login session whose parent isn't one of
them is a daemon, and what such a daemon (or a unit) keeps running under it is a helper (`pactl subscribe`, qs)."""
import json
import os
import re
import subprocess
import time
from pathlib import Path

import units

OWN = ("kwin_wayland", "start-hyprland", "Hyprland", "Xwayland", "systemd", "(sd-pam)", "dbus-broker", "dbus-daemon",
       "gnome-keyring-d", "at-spi", "sleep", "inside")     # the container's session itself, and what D-Bus starts
ENDS = {"theme", "wallpaper", "sh"}      # autostart.lua's that do one thing and end (sh -c: a line of its own)
SETTLED_S = 5       # younger helpers come and go (the bar's status scripts)
PASSING = ("bwrap", "glycin", "timeout")      # image loaders: gone once the picture is read
SLOW = {("logs-alert", "tail")}      # {(parent, helper)} back after a wait of its own longer than HELPER_S (alert.RETRY)
HELPER_S = 15       # s for a helper to be back: a unit's restart (10 s at most here) is in it


class Proc:
    def __init__(self, pid, ppid, age, comm, args):
        self.pid, self.ppid, self.age, self.comm, self.args = pid, ppid, age, comm, args
        words = [w.rsplit("/", 1)[-1] for w in args.split()]
        while len(words) > 1 and (words[0].startswith(("python", "bash", "sh", "env")) or words[0].startswith("-")):
            words.pop(0)
        self.name = " ".join(words[:2] if words[0] not in ("wl-paste", "swaybg") else words[:1] + words[2:3])[:40]


def processes():
    """{pid: Proc} of the user's."""
    out = subprocess.run(["ps", "-u", str(os.getuid()), "-o", "pid=,ppid=,etimes=,comm=,args="],
                         capture_output=True, text=True).stdout
    rows = (line.split(None, 4) for line in out.splitlines())
    return {int(r[0]): Proc(int(r[0]), int(r[1]), int(r[2]), r[3], r[4]) for r in rows if len(r) == 5}


def in_session(pid):
    """Started from Hyprland: in its login session's scope, not the user manager's units."""
    try:
        return "/user@" not in (cg := Path(f"/proc/{pid}/cgroup").read_text()) and "session-" in cg
    except OSError:
        return False


def daemons(procs=None):
    procs = processes() if procs is None else procs
    mine = {p.pid for p in procs.values() if in_session(p.pid) and not p.comm.startswith(OWN)}
    return [procs[p] for p in sorted(mine) if procs[p].ppid not in mine and procs[p].age >= SETTLED_S]


def missing(repo, procs=None):
    """What autostart.lua starts to stay that doesn't run here, so it isn't tested: by its script's or program's name."""
    text = (Path(repo) / "config/hypr/autostart.lua").read_text(encoding="utf-8")
    text = text.split("function NightdriveLocked()", 1)[1].split("\nend", 1)[0]
    names = set()
    for line in (line.split("   -- ")[0] for line in text.splitlines()):      # without its comment
        if line.strip().startswith("hl.exec_cmd("):
            names |= set(re.findall(r"scripts/([\w-]+)", line)) or set(re.findall(r'exec_cmd\("([\w-]+)', line))
    words = {w.rsplit("/", 1)[-1] for p in (processes() if procs is None else procs).values() for w in p.args.split()}
    return sorted(names - words - ENDS)


def helpers(parents, procs=None):
    """[(parent's label, Proc)] of the lasting processes right under each of parents {label: pid}. Not a bash daemon's
    own subshell, which has its command line."""
    procs = processes() if procs is None else procs
    out = []
    for label, pid in parents.items():
        for p in procs.values():
            if (p.ppid == pid and p.age >= SETTLED_S and not p.comm.startswith(PASSING)
                    and (label, p.comm) not in SLOW and pid in procs and p.args != procs[pid].args):
                out.append((label, p))
    return out


def wait_back(killed, old, timeout):
    """{pid killed: seconds} of the Procs in `killed` that run again: as many new ones of its command line as there
    were. New is what isn't in `old` (kill_all's): a dead bash daemon's subshell lives on with its command line."""
    t0, back = time.monotonic(), {}
    while time.monotonic() - t0 < timeout and len(back) < len(killed):
        new = [p.args for p in processes().values() if p.pid not in old]
        for p in killed:
            same = [k for k in killed if k.args == p.args]
            if p.pid not in back and new.count(p.args) > same.index(p):
                back[p.pid] = time.monotonic() - t0
        time.sleep(0.2)
    return back


class Shell:
    """The desktop's Quickshell: what the user set or had waiting there before it was killed."""

    @staticmethod
    def ipc(*args):
        r = subprocess.run(["qs", "ipc", "call", *args], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else None

    def before(self):
        self.ipc("notifications", "setDnd", "true")
        subprocess.run(["notify-send", "-a", "crashtest", "Waits in the list"], timeout=10)
        time.sleep(1)

    def after(self):
        """[what isn't as it was], once its IPC answers."""
        rows = None
        for _ in range(100):
            if (rows := self.ipc("notifications", "rows")) is not None:
                break
            time.sleep(0.1)
        if rows is None:
            return ["Quickshell answers nothing"]
        time.sleep(1)
        lost = []
        if self.ipc("notifications", "getDnd") != "true":
            lost.append("Do Not Disturb went off")
        # Another one first: the new server's ids start over, and it mustn't take an old row's place
        subprocess.run(["notify-send", "-a", "crashtest", "After the crash"], timeout=10)
        time.sleep(1)
        rows = [r.get("summary") for r in json.loads(self.ipc("notifications", "rows") or "[]")]
        lost += [f"the notification “{t}” is gone from the list" for t in ("Waits in the list", "After the crash") if t not in rows]
        layers = subprocess.run(["hyprctl", "layers", "-j"], capture_output=True, text=True).stdout
        if "nightdrive-bar" not in layers:
            lost.append("no top bar on the screen")
        return lost


def kill_all(procs):
    """The pids there were just before, for wait_back."""
    old = set(processes())
    for p in procs:
        units.kill(p.pid)
    return old
