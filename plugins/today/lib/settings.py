"""Today's settings (#3287), in ~/.config/nightdrive/today.json, set in its window's Settings (`today settings`):
  suggest  Claude's suggestions on a light day (suggest.py), on unless turned off
  few      a light day has fewer than this many tasks due today or overdue
The morning invitation isn't here: it is the default rule default:today.morning, which Settings mutes and unmutes
(`nightdrive rules mute`), as any default notification.
"""
import json
import os

DEFAULTS = {"suggest": True, "few": 3}
FEW_MAX = 20


def path():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "nightdrive", "today.json")


def read():
    try:
        with open(path()) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    out = dict(DEFAULTS)
    if isinstance(data.get("suggest"), bool):
        out["suggest"] = data["suggest"]
    if isinstance(data.get("few"), int) and not isinstance(data.get("few"), bool):
        out["few"] = max(0, min(FEW_MAX, data["few"]))
    return out


def invite_on():
    """Whether the morning invitation is on: its default rule not muted (rules_defaults.py's file, read as it is)."""
    p = os.path.expanduser("~/.local/state/nightdrive/rules-defaults.json")   # rules_defaults.path()
    try:
        with open(p) as f:
            return "default:today.morning" not in json.load(f).get("muted", [])
    except (OSError, ValueError, AttributeError):
        return True


def write(**changes):
    """Changes some of them → all of them, as kept."""
    cur = read()
    for k, v in changes.items():
        if k == "suggest":
            cur[k] = bool(v)
        elif k == "few":
            cur[k] = max(0, min(FEW_MAX, int(v)))
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    tmp = path() + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cur, f, indent=1)
    os.replace(tmp, path())
    return cur
