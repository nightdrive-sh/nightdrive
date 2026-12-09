"""The machines `nightdrive wake` has learned (#4826): ~/.config/nightdrive/wake.json, the user's own (mode 600, never in
the repo). {"machines": {NAME: {mac, iface, ip, prefix, broadcast, gateway_mac, connection, via, learned}}}.

The file is read as it is and written back keeping keys this code doesn't know (a newer Nightdrive's), as places.json
is. A name is the one `ssh NAME` reaches the machine by (its Tailscale name, a Host in ~/.ssh/config), so it is a host
name's characters only: it goes to ssh as an argument and must never read as an option.
"""
import contextlib
import fcntl
import json
import os
import re

KEY = "machines"
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")
RESERVED = {"learn", "list", "forget"}   # the command's own words: `wake learn` is never a machine called learn


class WakeError(Exception):
    """A request that can't be done, said for the user (the command prints it, Claude reads it)."""


def path():
    # Read at each call, not at import: the tests point HOME elsewhere
    return os.path.expanduser("~/.config/nightdrive/wake.json")


def check_name(name, what="A machine's name"):
    name = (name or "").strip()
    if not NAME_RE.match(name):
        raise WakeError(f"{what} is the one ssh reaches it by: letters, digits, . _ -, not starting with - "
                        f"({name!r} isn't).")
    return name


def _read_file():
    try:
        with open(path()) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _clean(machines):
    """The file's machines that can be woken: a valid name and a MAC. A hand-edit's slip drops one, not the command."""
    out = {}
    for name, m in (machines.items() if isinstance(machines, dict) else []):
        if isinstance(name, str) and NAME_RE.match(name) and isinstance(m, dict) and isinstance(m.get("mac"), str):
            out[name] = m
    return out


def load():
    """{name: machine}; empty when there is no file or it is broken."""
    return _clean(_read_file().get(KEY))


def get(name):
    """The machine called name (any case), as (its name, its dict), or None."""
    for n, m in load().items():
        if n.casefold() == name.casefold():
            return n, m
    return None


@contextlib.contextmanager
def editing():
    """The machines as a dict to change in place, under a lock; written back atomically, mode 600, only if changed."""
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = _read_file()
        machines = _clean(data.get(KEY))
        before = json.dumps(machines, sort_keys=True)
        yield machines
        if json.dumps(machines, sort_keys=True) != before:
            data[KEY] = machines
            tmp = p + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
                f.write("\n")
            os.replace(tmp, p)
