#!/usr/bin/env python3
"""Try (#3913, app/PLAN.md › Worktrees): a task's change tried from its worktree before it lands, beside the live
desktop, which still runs the project's checkout.

What there is to try comes from the paths the branch changes (committed or not):
- an app (a plugin with app/shell.qml, any of its files): a second window of it from the worktree, `qs -p <wt>/plugins/X/app`, on
  your real data (Jari 30.11.), with NIGHTDRIVE_TRY=N in its environment. Asked again, the open one comes forward.
- commands and scripts (bin/, a plugin's lib/ or bin/, anything else): a terminal in the worktree whose PATH has
  the worktree's bin/ (and the changed plugins' bin/) first, so `nightdrive …` or `tasks …` there is the branch's.
- the shell itself (top bar, launcher, Hyprland, the apps' kit): the worktree's own sandbox (#3914), in a terminal
  that brings it up and opens TigerVNC at its VNC (try-sandbox). Only a repo with Nightdrive's sandbox has it.
"""

import json
import os
import subprocess
from pathlib import Path

import worktree

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SANDBOX = HERE / "try-sandbox"
TERMINAL = Path(os.environ.get("NIGHTDRIVE_TASKS_TRY_TERMINAL") or REPO / "config/hypr/scripts/terminal")
QS = os.environ.get("NIGHTDRIVE_TASKS_QS") or "qs"
SHELL = ("config/quickshell/", "config/topbar/", "config/hypr/")


def changed(wt, n):
    """The paths task n's branch changes from where it began, and those changed in the worktree not yet committed"""
    i = worktree.info(wt, n)
    out = set(worktree.git(wt, "diff", "--name-only", f"{i['base']}...HEAD").splitlines())
    # Not git()'s stripped output: the first line's status may start with a space (" M path")
    status = worktree.git(wt, "status", "--porcelain", "--untracked-files=all", check=False).stdout
    for line in status.splitlines():
        out.add(line[3:].split(" -> ")[-1].strip('"'))
    return sorted(p for p in out if p)


def app_name(wt, plugin):
    """The app's name as its plugin.conf gives it (Mail), else the folder's"""
    try:
        for line in (Path(wt) / "plugins" / plugin / "plugin.conf").read_text(encoding="utf-8").splitlines():
            if line.startswith("name="):
                return line[5:].strip()
    except OSError:
        pass
    return plugin.capitalize()


def targets(wt, n):
    """What there is to try: [{id, kind (app, terminal, sandbox), label, ready}], apps first"""
    paths = changed(wt, n)
    apps, shell, other = set(), False, False
    for p in paths:
        parts = p.split("/")
        if len(parts) > 2 and parts[0] == "plugins" and (Path(wt) / "plugins" / parts[1] / "app/shell.qml").exists():
            apps.add(parts[1])      # its lib/ too: the window runs the worktree's copy of it
            other = other or parts[2] != "app"
        elif p.startswith(SHELL):
            shell = True
        else:
            other = True
    out = [{"id": f"app:{a}", "kind": "app", "label": app_name(wt, a), "ready": True} for a in sorted(apps)]
    if other:
        out.append({"id": "terminal", "kind": "terminal", "label": "Terminal", "ready": True})
    if shell:
        ready = (Path(wt) / "config/sandbox/sandbox").exists() and (Path(wt) / "bin/nightdrive").exists()
        out.append({"id": "sandbox", "kind": "sandbox", "label": "Sandbox", "ready": ready})
    return out


def env_for(wt, n, paths=()):
    """The environment of what Try opens: the worktree's commands first, and its number"""
    plugins = sorted({p.split("/")[1] for p in paths if p.startswith("plugins/") and p.count("/") > 1})
    first = [str(Path(wt) / "bin")] + [str(Path(wt) / "plugins" / x / "bin") for x in plugins
                                       if (Path(wt) / "plugins" / x / "bin").is_dir()]
    home = Path.home()
    # ~/.local/bin and ~/bin right after them: Fedora's .bashrc puts them first again unless PATH has them in this order
    rest = [str(home / ".local/bin"), str(home / "bin")]
    kept = [d for d in os.environ.get("PATH", "").split(":") if d and d not in first + rest]
    return {**os.environ, "PATH": ":".join(first + rest + kept), "NIGHTDRIVE_TRY": str(n)}


def pid_of(app_dir):
    p = subprocess.run([QS, "list", "-p", str(app_dir)], capture_output=True, text=True, timeout=10,
                       stdin=subprocess.DEVNULL)
    for line in p.stdout.splitlines():
        if "Process ID" in line:
            return line.split()[-1]
    return ""


def focus(pid):
    """Its window forward, when Hyprland runs"""
    p = subprocess.run(["hyprctl", "-j", "clients"], capture_output=True, text=True, timeout=10)
    for c in json.loads(p.stdout or "[]"):
        if str(c.get("pid")) == pid:
            subprocess.run(["hyprctl", "dispatch", f'hl.dsp.focus({{ window = "address:{c["address"]}" }})'],
                           capture_output=True, timeout=10)
            return True
    return False


def open_target(wt, n, target=""):
    """Opens one of targets() (its id; none: the only one there is). Returns what was opened."""
    every = targets(wt, n)
    if not every:
        raise ValueError(f"#{n}'s worktree changes nothing yet.")
    if not target:
        ready = [t for t in every if t["ready"]]
        if len(ready) != 1:
            raise ValueError(f"#{n} has more than one thing to try: " + ", ".join(t["id"] for t in every) + ".")
        target = ready[0]["id"]
    t = next((t for t in every if t["id"] == target), None)
    if not t:
        raise ValueError(f"Nothing to try as {target!r}: " + ", ".join(x["id"] for x in every) + ".")
    if not t["ready"]:
        raise ValueError(f"{wt} has no Nightdrive sandbox (config/sandbox, bin/nightdrive) to try the shell in.")
    env = env_for(wt, n, changed(wt, n))
    if t["kind"] == "app":
        app = Path(wt) / "plugins" / t["id"].split(":", 1)[1] / "app"
        pid = pid_of(app)
        if pid:
            try:
                focus(pid)
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
            return dict(t, opened=False, pid=pid)
        subprocess.Popen([QS, "-p", str(app)], env=env, cwd=str(wt), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return dict(t, opened=True)
    argv = [str(TERMINAL), "--dir", str(wt)]
    if t["kind"] == "sandbox":    # the terminal stays open: it has the VNC password
        argv += ["--hold", "--", str(SANDBOX), str(wt)]
    subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return dict(t, opened=True)
