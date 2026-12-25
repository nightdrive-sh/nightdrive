"""The user's systemd units: failed ones (anyone's: a failed unit is worth knowing about), Nightdrive's that keep
restarting, timers and services that should run and don't, and those every install has turned on.

Why a unit failed and for how long comes from the service watch (hypr/scripts/unit_failed.py), which counts failures.
"""
import json
import os
import shlex

from check_daemons import PREFIX
from found import HOME, Finding, Skip, live, run  # noqa: I001  found first: it puts hypr/scripts on sys.path
import unit_failed as watch
from check_links import UNITS

OFF = os.path.join(HOME, ".local/state/nightdrive/plugins-off")
# What link.sh turns on for everyone (check_units_test.py compares the two)
UPDATES = "nightdrive-update-check.timer"
ALWAYS = [UPDATES, "nightdrive-gamepad.service", "nightdrive-printers.service",
          "nightdrive-signals.service", "nightdrive-signals-logind.service", "nightdrive-signals-hyprland.service",
          "nightdrive-signals-devices.service", "nightdrive-signals-pipewire.service",
          "nightdrive-signals-downloads.service", "nightdrive-signals-journal.service",
          "nightdrive-signals-graphics.service"]
PROPS = "Id,LoadState,ActiveState,SubState,UnitFileState,ConditionResult,ConditionTimestamp,Transient,Restart,Result"


def systemctl(*args):
    out = run(["systemctl", "--user", *args])
    return out[1] if out and out[0] == 0 else ""


def listed(*args):
    """The units `systemctl list-units|list-unit-files … --output=json` names."""
    try:
        rows = json.loads(systemctl(*args, "--output=json") or "[]")
        return [r.get("unit") or r.get("unit_file") for r in rows]
    except (ValueError, AttributeError, TypeError):
        return []


def shown(units):
    """{unit: its properties}, asked in one go."""
    if not units:
        return {}
    blocks = systemctl("show", "-p", PROPS, "--", *units).strip().split("\n\n")
    rows = [dict(line.split("=", 1) for line in b.splitlines() if "=" in line) for b in blocks]
    return {r["Id"]: r for r in rows if r.get("Id")}


def unmet(props):
    """Whether its condition was asked and not met. systemd says "no" of a unit never started too, with no time."""
    return props.get("ConditionResult") == "no" and bool(props.get("ConditionTimestamp"))


def plugin_off(unit):
    """Whether the unit's plugin is turned off (nightdrive plugins off): it isn't to run then."""
    parts = os.path.realpath(os.path.join(UNITS, unit)).split(os.sep)
    return parts[-2:-1] == ["systemd"] and len(parts) > 3 and os.path.exists(os.path.join(OFF, parts[-3]))


def failure(unit, props, streaks):
    """The finding for a unit that failed or keeps restarting."""
    ours = unit.startswith("nightdrive-")
    restarting = props.get("ActiveState") != "failed"
    streak = (streaks.get(unit) or {}).get("count") or 0
    detail = watch.last_error(unit) if ours else ""     # another program's log stays in its log
    if streak > 1:
        detail = f"{streak} failures in a row" + (f". Its last line: {detail}" if detail else "")
    title = f"{unit} {'keeps failing and restarting' if restarting else 'has failed'}"
    log = f"nightdrive unit-failed log {unit}" if ours else f"journalctl --user -e -u {unit}"
    if props.get("Transient") == "yes":     # a rule's or a schedule's one run: nothing to start again
        return Finding("note", title, detail, f"It was a single run. Its log: {log}. To forget it:",
                       f"systemctl --user reset-failed {unit}")
    # A unit that isn't Nightdrive's is the user's to judge: told, never touched by --fix
    # start, not restart: a timer may have started it since, and that run goes on. --no-block: a backup takes a while
    name = shlex.quote(unit)
    again = f"systemctl --user reset-failed {name}; systemctl --user start --no-block {name}"
    return Finding("error" if ours else "warning", title, detail, f"Its log tells why: {log}. To start it again:", again,
                   ["bash", "-c", again] if ours else None)


def source(unit):
    """The unit's file in the checkout: `enable` with its path links it again, which `disable` had undone."""
    return os.path.join(live(), "config/systemd/user", unit)


def check():
    state = run(["systemctl", "--user", "is-system-running"])
    if not state or state[1].strip() in ("", "offline", "unknown"):
        raise Skip("the user's systemd isn't running")
    # The session's own programs have a check of their own, which knows what starts each again
    failed = [u for u in listed("list-units", "--state=failed") if not u.startswith(PREFIX)]
    ours = [u for u in listed("list-units", "--all", "nightdrive-*") if not u.startswith(PREFIX)]
    enabled = listed("list-unit-files", "--state=enabled", "nightdrive-*")
    props = shown(sorted({*failed, *ours, *(u for u in enabled if "@." not in u), *ALWAYS}))
    streaks = watch.load()
    # The desktop's units wait for its session (nightdrive-session.target): over ssh with no login they rest
    session = systemctl("is-active", "graphical-session.target").strip() == "active"

    found, seen, off, idle = [], set(), [], []
    for unit, p in sorted(props.items()):
        if plugin_off(unit):
            continue
        # One turned off after it failed is remembered as failed, with its file gone: that is an off one, not a fault
        left = p.get("LoadState") == "not-found" and unit.startswith("nightdrive-")
        if not left and (p.get("ActiveState") == "failed" or p.get("SubState") == "auto-restart"):
            found.append(failure(unit, p, streaks))
            seen.add(unit)
        elif unit in ALWAYS and p.get("UnitFileState") not in ("enabled", "enabled-runtime"):
            off.append(unit)
        elif p.get("UnitFileState") == "enabled" and p.get("ActiveState") == "inactive" and not unmet(p):
            # A service may end well on purpose (nothing to watch); a timer, or one systemd is to keep up, doesn't
            if unit.endswith(".timer") or (session and (unit in ALWAYS or p.get("Restart") == "always")):
                idle.append(unit)
    if off:
        # The update check may be turned off on purpose (its timer's file says how); the desktop relies on the others
        cmd = ["systemctl", "--user", "enable", "--now", *map(source, off)]
        found.append(Finding("note" if off == [UPDATES] else "warning", f"Turned off: {', '.join(off)}",
                             "Every Nightdrive install has these on, and an update turns them on again.",
                             "Unless you turned them off yourself:", shlex.join(cmd), cmd, "they were turned off"))
    if idle:
        found.append(Finding("warning", f"Not running: {', '.join(idle)}", "They are turned on, but stopped.",
                             "Start them:", "systemctl --user start " + " ".join(idle),
                             ["systemctl", "--user", "start", *idle]))
    return found, f"{len(ours)} of Nightdrive's units, none failed" if not seen else f"{len(ours)} of Nightdrive's units"
