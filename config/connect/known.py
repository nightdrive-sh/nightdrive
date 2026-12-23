"""Which computers have a Nightdrive desktop to share (#5058), known without asking the network: Tailscale's menu and
the Launcher offer a screen only for them, and `nightdrive connect` lists them first.

Two sources, both files on this computer:
- the computers in `nightdrive sync` (their bundles in ~/.local/state/nightdrive/sync/bundles: one per machine that
  joined, by its sync name, the hostname unless it was given another): each runs Nightdrive;
- the ones `nightdrive connect` has reached once and found a desktop on (desktops.json here), which covers a computer
  outside sync, or one whose sync name isn't its Tailscale name.

A server in the tailnet (no desktop, no sync) is in neither, and nothing here opens an ssh connection to find out.
"""
import contextlib
import fcntl
import json
import os
import re
import time

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$")


def state_dir():
    # Read at each call: the tests point XDG_STATE_HOME elsewhere
    return os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "nightdrive")


def path():
    return os.path.join(state_dir(), "connect", "desktops.json")


def _read():
    try:
        with open(path()) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    m = data.get("machines") if isinstance(data, dict) else None
    return {k: v for k, v in m.items() if isinstance(k, str) and NAME_RE.match(k) and isinstance(v, dict)} \
        if isinstance(m, dict) else {}


def synced():
    """The other machines in `nightdrive sync`, by their sync names."""
    folder = os.path.join(state_dir(), "sync")
    try:
        with open(os.path.join(folder, "machine")) as f:
            me = f.read().strip()
    except OSError:
        me = ""
    try:
        files = os.listdir(os.path.join(folder, "bundles"))
    except OSError:
        return set()
    names = {f[:-len(".bundle")] for f in files if f.endswith(".bundle")}
    return {n for n in names if NAME_RE.match(n) and n != me}


def desktops():
    """Every name known to have a Nightdrive desktop, case-folded."""
    return {n.casefold() for n in synced() | set(_read())}


def is_desktop(known, *names):
    """Whether any of a machine's names (its MagicDNS name, its host name) is in known (desktops())."""
    return any(n and n.casefold() in known for n in names)


def remember(name):
    """name answered with a desktop: offered Screen from now on. Locked, and written whole (a temp file, then a rename),
    so two connects at once never leave half a file."""
    if not NAME_RE.match(name or ""):
        return
    folder = os.path.dirname(path())
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "desktops.lock"), "a") as lock, contextlib.suppress(OSError):
        fcntl.flock(lock, fcntl.LOCK_EX)
        machines = _read()
        machines[name] = {"last": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
        tmp = path() + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"machines": machines}, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(tmp, path())
