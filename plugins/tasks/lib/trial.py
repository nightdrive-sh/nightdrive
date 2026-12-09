#!/usr/bin/env python3
"""Try (#3913, app/PLAN.md › Worktrees): a task's change tried from its worktree before it lands, beside the live
desktop, which still runs the project's checkout.

What there is to try comes from the paths the branch changes (committed or not):
- an app (a plugin with app/shell.qml, any of its files): a second window of it from the worktree, `qs -p <wt>/plugins/X/app`, on
  your real data (Jari 30.11.), with NIGHTDRIVE_TRY=N in its environment. Asked again, the open one comes forward.
- commands and scripts (bin/, a plugin's lib/ or bin/, anything else): a terminal in the worktree whose PATH has
  the worktree's bin/ (and the changed plugins' bin/) first, so `nightdrive …` or `tasks …` there is the branch's.
- the shell itself (top bar, launcher, Hyprland, the apps' kit): the worktree's own sandbox (#3914), in a terminal
  that brings it up and opens TigerVNC at its VNC (try-sandbox), with what the change is in open there (sandbox_view:
  a menu, a launcher level; `sandbox:menu:NAME`, `sandbox:level:NAME`, `sandbox:launcher` or `sandbox:desktop` picks it
  by hand). Only a repo with Nightdrive's sandbox has it.
Documentation (a *.md, docs/) has nothing to try (#4187): a branch that changes only that has no Try, only Land.
"""

import json
import os
import re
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
    # -z: without it git quotes a path with ä in it ("plugins/s\303\244\303\244"), which then matched no app and
    # Try gave a terminal instead (#4709)
    out = set(worktree.git(wt, "diff", "--name-only", "-z", f"{i['base']}...HEAD").split("\0"))
    # Not git()'s stripped output: the first entry's status may start with a space (" M path"). No optional locks: the
    # status mustn't take the index's lock from a commit in the worktree
    status = worktree.git(wt, "--no-optional-locks", "status", "--porcelain", "-z", "--untracked-files=all",
                          check=False).stdout
    parts, k = status.split("\0"), 0
    while k < len(parts):
        entry = parts[k]
        k += 1
        if len(entry) > 3:
            out.add(entry[3:])
            if entry[0] in "RC":    # a rename's source follows it, not a file of the branch's now
                k += 1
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


def doc(path):
    """Documentation, which Try can't open (#4187): a *.md, or anything in a docs/ folder. Not SHORTCUTS.md, which the
    launcher and the apps' key sheets read."""
    return path.startswith("docs/") or "/docs/" in path or (path.endswith(".md") and not path.endswith("SHORTCUTS.md"))


def targets(wt, n):
    """What there is to try: [{id, kind (app, terminal, sandbox), label, ready}], apps first"""
    return targets_of(wt, changed(wt, n))


def tryable(wt, into):
    """Whether the worktree's commits since into have anything to try (#4187: a waiting row's Try), from one git call;
    what isn't committed yet is the page's (targets)"""
    return bool(targets_of(wt, worktree.git(wt, "diff", "--name-only", f"{into}...HEAD").splitlines()))


def targets_of(wt, paths):
    apps, shell, other = set(), False, False
    for p in paths:
        if doc(p):
            continue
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


def first_level(path):
    """The first of a <Name>Levels.qml's levels (its page), or ''"""
    try:
        m = re.search(r'levels\s*:\s*\[\s*"([^"]+)"', Path(path).read_text(encoding="utf-8"))
    except OSError:
        return ""
    return m.group(1) if m else ""


def sandbox_view(wt, paths):
    """What Try opens in the sandbox (#4010), as `qs ipc call` arguments: the menu a change is in (a <Name>Menu.qml in
    config/quickshell or a plugin), else its launcher level (<Name>Levels.qml: its first page), else the launcher (a
    Launcher*.qml); [] leaves the desktop as it is (the top bar, Hyprland). The first in the paths' order wins."""
    def own(p):     # the shell's own QML or a plugin's top level, where menus and levels live
        d = p.split("/")
        return (p.startswith("config/quickshell/") and len(d) == 3) or (d[0] == "plugins" and len(d) == 3)
    qml = [p for p in paths if own(p) and p.endswith(".qml")]
    for p in qml:
        name = Path(p).name[:-len("Menu.qml")]
        if p.endswith("Menu.qml") and name:
            return ["menu", "toggle", name[0].lower() + name[1:]]
    for p in qml:
        level = p.endswith("Levels.qml") and first_level(Path(wt) / p)
        if level:
            return ["launcher", "openLevel", level]
    if any(Path(p).name.startswith("Launcher") for p in qml):
        return ["launcher", "toggle"]
    return []


def picked_view(how):
    """`sandbox:…` by hand: menu:NAME, level:NAME, launcher or desktop"""
    kind, _, name = how.partition(":")
    if kind == "menu" and name:
        return ["menu", "toggle", name]
    if kind == "level" and name:
        return ["launcher", "openLevel", name]
    if how in ("launcher", "desktop"):
        return ["launcher", "toggle"] if how == "launcher" else []
    raise ValueError(f"Nothing to open in the sandbox as {how!r}: menu:NAME, level:NAME, launcher or desktop.")


def env_for(wt, n, paths=()):
    """The environment of what Try opens: the worktree's commands first, and its number"""
    plugins = sorted({p.split("/")[1] for p in paths if p.startswith("plugins/") and p.count("/") > 1})
    first = [str(Path(wt) / "bin")] + [str(Path(wt) / "plugins" / x / "bin") for x in plugins
                                       if (Path(wt) / "plugins" / x / "bin").is_dir()]
    home = Path.home()
    # ~/.local/bin and ~/bin right after them: Fedora's .bashrc puts them first again unless PATH has them in this order
    rest = [str(home / ".local/bin"), str(home / "bin")]
    kept = [d for d in os.environ.get("PATH", "").split(":") if d and d not in first + rest]
    # Not the run's own task: what the user does there is theirs (a task added there went to the run's list, #4919)
    env = {k: v for k, v in os.environ.items() if k != "NIGHTDRIVE_TASK"}
    return {**env, "PATH": ":".join(first + rest + kept), "NIGHTDRIVE_TRY": str(n)}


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
        raise ValueError(f"#{n} has nothing to try: its worktree changes nothing yet, or only documentation.")
    if not target:
        ready = [t for t in every if t["ready"]]
        if len(ready) != 1:
            raise ValueError(f"#{n} has more than one thing to try: " + ", ".join(t["id"] for t in every) + ".")
        target = ready[0]["id"]
    target, _, how = target.partition(":") if target.startswith("sandbox:") else (target, "", "")
    view = picked_view(how) if how else None
    t = next((t for t in every if t["id"] == target), None)
    if not t:
        raise ValueError(f"Nothing to try as {target!r}: " + ", ".join(x["id"] for x in every) + ".")
    if not t["ready"]:
        raise ValueError(f"{wt} has no Nightdrive sandbox (config/sandbox, bin/nightdrive) to try the shell in.")
    paths = changed(wt, n)
    env = env_for(wt, n, paths)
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
        argv += ["--hold", "--", str(SANDBOX), str(wt)] + (sandbox_view(wt, paths) if view is None else view)
    subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return dict(t, opened=True)
