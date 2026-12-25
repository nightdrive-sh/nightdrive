"""The desktop itself: the session's PATH, Hyprland's config errors, Quickshell running and its errors, the signal bus."""
import json
import os
import re
import time

from found import HOME, Finding, Skip, live, nightdrive, relink, run, short, some  # noqa: I001  found first: it puts hypr/scripts on sys.path
import gpu_log
import session_env
from shell_log import problems

NO_SESSION = "no desktop session is running"
PLACE = re.compile(r"@([^ ]+\.qml\[\d+)")


def session():
    """What a command needs to reach the desktop from outside it (ssh); Skip when nobody is logged in to it."""
    extra = session_env.missing(os.environ)
    if not extra and not os.environ.get(session_env.SIGNATURE):
        raise Skip(NO_SESSION)
    return extra


def path():
    """Whether the session's programs find the user's own commands (nightdrive …): hypr/path.lua puts their folder in
    PATH. Asked of the user's systemd, which gets Hyprland's: this shell's own may be ~/.bashrc's doing (#5984)."""
    session()
    has = session_env.manager(os.environ).get("PATH")
    if not has:
        raise Skip("the user's systemd doesn't tell its PATH")
    if os.path.join(HOME, ".local/bin") in has.split(":"):
        return [], "~/.local/bin is in the session's PATH"
    return [Finding("warning", "The session's PATH lacks ~/.local/bin",
                    "What the desktop starts (apps, services, Claude's runs) may not find nightdrive and your other "
                    "commands there, though a terminal does.",
                    "Log out and in again: the session gets it as it starts. Still missing then? Link the "
                    "config again:", relink()["command"])], ""


def silent():
    """Whether Hyprland runs and leaves two more questions unanswered, 10 s apart. One that crashed isn't silent: a new
    login brings it back."""
    env = {**os.environ, **session()}
    if not session_env.display(os.path.join(env.get("XDG_RUNTIME_DIR", ""), "hypr"), env.get(session_env.SIGNATURE)):
        return False
    for _ in range(2):
        time.sleep(10)
        out = run(["hyprctl", "version"], timeout=5, env=session())
        if out and out[0] == 0:
            return False
    return True


def hyprland():
    out = run(["hyprctl", "configerrors"], env=session())
    if out is None or out[0] != 0:
        said = run(gpu_log.SAID)
        # The push's words (companion/lib/stuckpush.py). The kernel's line may be hours old and Hyprland only slow under
        # a load, and a restart loses work: so said only when it stays silent, as the sensor has it
        if said and said[0] == 0 and said[1].strip() and silent():
            return [Finding("error", "The graphics have stopped", f"Hyprland doesn't answer. The kernel: {said[1].strip()}",
                            "Restart the computer to get the desktop back. Programs still run: save your work over ssh "
                            "first, then:", "systemctl reboot")], ""
        return [Finding("error", "Hyprland doesn't answer", "hyprctl configerrors failed.",
                        "Log out and in again if the desktop is stuck.")], ""
    errors = [line for line in out[1].splitlines() if line.strip()]
    if not errors:
        return [], "no config errors"
    config = os.path.join(live(), "config/hypr")
    return [Finding("error", "Hyprland's config has errors", "\n".join(errors[:12]),
                    f"Correct the line it names (yours are in {short(config)}/local.lua and local.d); it reloads on save. "
                    "To see them again:", "hyprctl configerrors")], ""


def quickshell():
    env = session()
    if run(["qs", "--version"]) is None:
        return [Finding("error", "Quickshell isn't installed", "It draws the bars, menus and notifications.",
                        "Install Nightdrive's packages again:", "nightdrive update")], ""
    running = run(["qs", "list", "--any-display"], env=env)
    if not running or "Instance " not in running[1]:
        return [Finding("error", "Quickshell isn't running", "It draws the bars, menus and notifications.",
                        "Start it:", "nightdrive restart")], ""
    log = run(["qs", "log"], env=env)
    if not log or log[0] != 0:
        return [Finding("warning", "Quickshell's log can't be read", (log[2].strip()[-300:] if log else ""),
                        "Start it afresh:", "nightdrive restart")], ""
    lines = problems(log[1])
    errors = list(dict.fromkeys(text for level, text in lines if level == "ERROR"))
    warnings = [text for level, text in lines if level == "WARN"]
    found = []
    if errors:
        found.append(Finding("error", "Quickshell has errors", "\n".join(errors[:12]),
                             "After a failed reload the old version goes on running. A fresh start shows whether they stay:",
                             "nightdrive restart"))
    if warnings:
        places = dict.fromkeys(m.group(1).replace("[", ":") for m in map(PLACE.search, warnings) if m)
        n = len(warnings)
        found.append(Finding("note", f"Quickshell has {n} QML warning{'s' * (n != 1)} since it last loaded", some(places),
                             "A small fault in Nightdrive's own code (or a plugin's), usually with nothing to see: nothing "
                             "to do here. The lines:", "qs log"))
    return found, "running, no errors"


def signals():
    out = run([nightdrive(), "signals", "recent", "-n", "1", "--json"])
    try:
        answered = out is not None and out[0] == 0 and isinstance(json.loads(out[1]), dict)
    except ValueError:
        answered = False
    unit = "nightdrive-signals.service"
    if not answered:
        if not os.environ.get("XDG_RUNTIME_DIR"):
            raise Skip("no XDG_RUNTIME_DIR here")
        state = run(["systemctl", "--user", "is-system-running"])
        if not state or state[1].strip() in ("", "offline", "unknown"):
            raise Skip("the user's systemd isn't running")      # nothing starts it then (the sandbox)
        return [Finding("error", "The signal bus doesn't answer", "Rules, alarms and most notifications go through it.",
                        "Start it again:", f"systemctl --user restart {unit}", ["systemctl", "--user", "restart", unit])], ""
    stale = run(["python3", "-I", os.path.join(live(), "config/signals/stale.py")])
    old = stale[1].split() if stale and stale[0] == 0 else []
    if old:
        return [Finding("warning", "Part of the signal bus still runs the code from before an update", some(old),
                        "Start them again:", "systemctl --user try-restart " + " ".join(old),
                        ["systemctl", "--user", "try-restart", *old])], ""
    return [], "answers"
