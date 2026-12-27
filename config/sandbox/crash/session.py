"""The session's own programs: what hypr/autostart.lua's daemon() starts, each a unit that hypr/scripts/daemon makes
(nightdrive-daemon-NAME.service), and what they keep running under them, the helpers (`pactl subscribe`, qs).

Read from the running session, not from a list. A process that lasts in Hyprland's login session itself was started
past daemon(), so nothing brings it back before the next login (loose())."""
import json
import os
import re
import subprocess
import time
from pathlib import Path

import units

OWN = ("kwin_wayland", "start-hyprland", "Hyprland", "Xwayland", "systemd", "(sd-pam)", "dbus-broker", "dbus-daemon",
       "gnome-keyring-d", "at-spi", "sleep", "inside")     # the container's session itself, and what D-Bus starts
PREFIX = "nightdrive-daemon-"
SETTLED_S = 5       # younger helpers come and go (the bar's status scripts)
PASSING = ("bwrap", "glycin", "timeout")      # image loaders: gone once the picture is read
SLOW = {("logs-alert", "tail")}      # {(parent, helper)} back after a wait of its own longer than HELPER_S (alert.RETRY)
ANSWER_S = 20       # s for Quickshell to answer once it is started again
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


class Daemon:
    """One of them, as main.kill_units takes a Unit."""
    stand_in = ""

    def __init__(self, name):
        self.name, self.short = name, name.removeprefix(PREFIX).removesuffix(".service")
        self.restart, self.limit = "on-failure", 1 + units.START_S       # scripts/daemon's RestartSec


def supervised():
    """The ones that run now, but not one that ended by itself with nothing to do here (vm-display)."""
    out = units.systemctl("list-units", "--output=json", PREFIX + "*").stdout
    return [Daemon(u["unit"]) for u in json.loads(out or "[]") if u["sub"] == "running"]


def loose(procs=None):
    procs = processes() if procs is None else procs
    mine = {p.pid for p in procs.values() if in_session(p.pid) and not p.comm.startswith(OWN)}
    return [procs[p] for p in sorted(mine) if procs[p].ppid not in mine and procs[p].age >= SETTLED_S]


def missing(repo, running):
    """What autostart.lua starts to stay that doesn't run here, so it isn't tested."""
    text = (Path(repo) / "config/hypr/autostart.lua").read_text(encoding="utf-8")
    return sorted(set(re.findall(r'^daemon\("([\w-]+)"', text, re.M)) - {d.short for d in running})


def left_behind(procs=None):
    """What a killed daemon left running in its unit beside the new one: its parent gone, and older than the unit's own
    process (blueman-applet lets go of its tray icon at once, so a new one's has no parent either)."""
    procs = processes() if procs is None else procs
    mains = {name: procs.get(units.main_pid(s)) for name, s in units.show(supervised()).items()}
    out = []
    for p in procs.values():
        try:
            unit = Path(f"/proc/{p.pid}/cgroup").read_text().strip().rsplit("/", 1)[-1]
        except OSError:
            continue
        parent, main = procs.get(p.ppid), mains.get(unit)
        if main and p.age > main.age and (parent is None or parent.comm == "systemd"):
            out.append(p)
    return out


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


def shells(procs):
    """The desktop's own Quickshell, not an app's (`qs -p …`). Nor what looks like it for a moment (#6101):
    - a child it has just forked, which has its name and command line until it becomes the program it is for (the bar's
      status scripts, many times a minute). A second desktop shell is never the first one's child
    - a `qs ipc …` that is ending: its command line is gone before it is, and ps gives its name in brackets"""
    named = {p.pid: p for p in procs.values() if p.comm == "qs" and len(p.args.split()) == 1 and p.args != "[qs]"}
    return [p for p in named.values() if p.ppid not in named]


def watchers(procs=None):
    """The command lines of what the desktop's Quickshell keeps running itself (udevadm, wl-paste)."""
    procs = processes() if procs is None else procs
    return sorted({p.args for _, p in helpers({str(s.pid): s.pid for s in shells(procs)}, procs)})


def not_one_each(kept, procs=None):
    """[what is wrong] unless each of the command lines in `kept` runs exactly once, under the Quickshell there is now:
    a killed one's that lives on is one too many."""
    procs = processes() if procs is None else procs
    now, out = [s.pid for s in shells(procs)], []
    if len(now) != 1:
        out.append(f"{len(now)} Quickshells run")
    for args in kept:
        same = [p for p in procs.values() if p.args == args]
        if len(same) != 1 or same[0].ppid not in now:
            name = Proc(0, 0, 0, "", args).name
            out.append(f"{len(same)} × {name} run, {sum(p.ppid in now for p in same)} of them the shell's")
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
        try:
            r = subprocess.run(["qs", "ipc", "call", *args], capture_output=True, text=True, timeout=5)
        except subprocess.TimeoutExpired:      # it takes the call but is still loading (a loaded machine): asked again
            return None
        return r.stdout.strip() if r.returncode == 0 else None

    def before(self):
        self.ipc("notifications", "setDnd", "true")
        subprocess.run(["notify-send", "-a", "crashtest", "Waits in the list"], timeout=10)
        time.sleep(1)

    def after(self):
        """[what isn't as it was], once its IPC answers."""
        rows, end = None, time.monotonic() + ANSWER_S
        while rows is None and time.monotonic() < end:
            rows = self.ipc("notifications", "rows")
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
