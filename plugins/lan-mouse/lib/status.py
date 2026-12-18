"""Lan Mouse's state for the menu, the bar and Claude (`lanmouse status`): whether it runs, the computers it shares
with, which one the pointer is on, and trouble. Built from `lan-mouse cli list` and the watchdog's state file; the
parsing is apart from the running, so lanmouse_test.py can feed it made-up lines.

A peer's addresses are left out: the menu doesn't show them and Claude needn't know them.
"""
import re
import tomllib

# `lan-mouse cli list`, one line a computer: "id 0: host.local:4242 (right) active: true, ips: {…}"
# (lan-mouse-cli/src/lib.rs; a computer added without a host name is "unknown")
LINE = re.compile(r"^id (\d+): (.*):(\d+) \((\w+)\) active: (true|false)")
SIDES = ("left", "right", "top", "bottom")


def parse_list(text):
    """The computers in `cli list`'s output: [{id, host, port, side, active}], lines it doesn't know left out."""
    peers = []
    for line in text.splitlines():
        m = LINE.match(line.strip())
        if not m:
            continue
        host = m.group(2)
        peers.append({"id": int(m.group(1)), "host": "" if host == "unknown" else host,
                      "port": int(m.group(3)), "side": m.group(4) if m.group(4) in SIDES else "",
                      "active": m.group(5) == "true"})
    return peers


def label(host):
    """A host name as the menu shows it: without .local, mDNS's own ending (Jari---MacBook.local → Jari---MacBook)."""
    return re.sub(r"\.local\.?$", "", host) or "A computer without a name"


# Lan Mouse's release bind: pressed together on this computer's keyboard while the pointer is on the other one, they
# bring it back. It is the way out when the other side's edge doesn't send it back (a Mac's Lan Mouse kept the edge of
# a display unplugged since, #5404), as the menu and a terminal need the mouse and keyboard Lan Mouse holds.
# config.toml's release_bind, scancode names (input-event/src/scancode.rs); upstream's default when it has none.
DEFAULT_RELEASE = ["KeyLeftCtrl", "KeyLeftShift", "KeyLeftMeta", "KeyLeftAlt"]
KEY_SIGNS = {"Ctrl": "⌃", "Shift": "⇧", "Meta": "⌘", "Alt": "⌥"}


def release_keys(config_text):
    """The release bind as the menu writes keys: "left ⌃ ⇧ ⌘ ⌥" for the default, from config.toml's text."""
    try:
        keys = tomllib.loads(config_text or "").get("release_bind")
    except tomllib.TOMLDecodeError:
        keys = None
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys):
        keys = DEFAULT_RELEASE
    parts = []
    for key in keys:
        m = re.fullmatch(r"Key(Left|Right)?(.+)", key)
        side, name = (m.group(1) or "", m.group(2)) if m else ("", key)
        parts.append((side.lower(), KEY_SIGNS.get(name, name)))
    sides = {side for side, _ in parts}
    if len(sides) == 1:   # all on one side (the default's left): said once
        return " ".join(filter(None, [sides.pop()] + [name for _, name in parts]))
    return " ".join(f"{side} {name}" if side else name for side, name in parts)


def parse_state(text):
    """The watchdog's key=value lines: {on, at, lost, gave_up}, numbers, missing or bad ones at their defaults."""
    state = {"on": -1, "at": 0, "lost": 0, "gave_up": 0}
    for line in text.splitlines():
        key, _, value = line.partition("=")
        if key in state and re.fullmatch(r"-?\d+", value.strip()):
            state[key] = int(value.strip())
    return state


def build(running, peers, state, start, off=False, error="", release=""):
    """The status object. running: the service is active; peers: parse_list's; state: parse_state's (ignored while
    it doesn't run: a stopped Lan Mouse holds no pointer); start: start_at.load's; off: the plugin is turned off;
    release: release_keys'."""
    on = state["on"] if running else -1
    out = []
    for p in peers:
        out.append({"id": p["id"], "name": label(p["host"]), "host": p["host"], "side": p["side"],
                    "active": p["active"], "here": p["id"] == on})
    trouble = ""
    if running and state["gave_up"]:
        trouble = "gave_up"
    elif running and state["lost"]:
        trouble = "capture_lost"
    return {
        "running": running,
        "power": "on" if running else "off",
        "off": off,
        "peers": out,
        "on_peer": on if on >= 0 else None,
        "crossed_at": state["at"] if running and state["at"] else None,
        "trouble": trouble,
        "start": start,
        "error": error,
        "release_keys": release or release_keys(""),
    }


def text(status):
    """`lanmouse status` without --json: a line or two for a terminal."""
    if status["off"]:
        return "Lan Mouse is turned off as a plugin (nightdrive plugins on lan-mouse)"
    lines = ["Lan Mouse is " + ("running" if status["running"] else "stopped")]
    for p in status["peers"]:
        where = " (the pointer is there)" if p["here"] else ""
        lines.append(f"  {p['name']}, {p['side'] or '?'}: {'on' if p['active'] else 'off'}{where}")
    if status["running"] and status["peers"]:
        lines.append(f"  pointer stuck over there? {status['release_keys']} together on this keyboard brings it back")
    if status["trouble"]:
        lines.append("  trouble: " + status["trouble"].replace("_", " "))
    if status["error"]:
        lines.append("  " + status["error"])
    return "\n".join(lines)
