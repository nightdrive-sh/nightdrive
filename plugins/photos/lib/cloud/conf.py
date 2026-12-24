"""Which remote each library on this machine has: ~/.config/nightdrive/photos-cloud.json, this machine's own and never synced,
as one machine writes a library's cloud (docs/sync.md).

  {"/home/me/Pictures": {"remote": "box:Photos", "id": "4f0c…", "free": true, "limit": 200000000000}}

auto: false when nothing is sent but by hand (auto.py). free: originals over limit bytes, the oldest first, are only in the cloud
(free.py); not unless the user has turned it on. reads: true when another computer, host, writes the cloud and this one only looks at
it (browse.py), with at most cache bytes of the originals it has opened. id is the cloud's own (remote.CONTROL's library.json): the record (state.py) is named by it, so another remote never
meets this one's record."""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from . import Stop

ID = re.compile(r"[0-9a-f]{32}")
LIMIT = 100 * 10**9     # bytes of originals on this computer, unless the user says otherwise
CACHE = 10 * 10**9      # and of those opened, on one that only looks at the cloud
UNSET = "Photos Cloud isn't set up: photos cloud setup REMOTE (an rclone remote, as box:Photos)"


def file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nightdrive/photos-cloud.json"


def _load():
    """A file that can't be read isn't one with no libraries: setup would write over it"""
    try:
        got = json.loads(file().read_text())
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Stop("setup", f"{file()} can't be read: {e}") from None
    if not isinstance(got, dict):
        raise Stop("setup", f"{file()} isn't a list of libraries.")
    return got


def get(root):
    """{"remote", "id"} of the library at root; None when it has no cloud"""
    got = _load().get(root)
    if got is None:
        return None
    if not (isinstance(got, dict) and isinstance(got.get("remote"), str) and got["remote"]
            and isinstance(got.get("id"), str) and ID.fullmatch(got["id"])):
        raise Stop("setup", f"{file()} has no usable remote for {root}.")
    return got


def either(root):
    """The cloud the library at root has, whether this computer writes it or only looks at it"""
    got = get(root)
    if not got:
        raise Stop("setup", UNSET)
    return got


def reads(root):
    """Whether this computer only looks at the cloud"""
    return bool((get(root) or {}).get("reads"))


def need(root):
    """The cloud that this computer writes. All that changes one, or the record of one, asks here: Stop where it only looks"""
    got = either(root)
    if got.get("reads"):
        raise Stop("writer", f"Photos on {got.get('host') or 'another computer'} changes this library, and this computer only looks at it.")
    return got


def looks(root):
    """The cloud that this computer only looks at"""
    got = either(root)
    if not got.get("reads"):
        raise Stop("setup", "This computer writes this library's cloud: there is no other's list to read.")
    return got


def put(root, remote, cloud, host=None):
    """The library at root has this cloud, and no other library has it any more. What was chosen for the cloud stays, so a new
    cloud starts with nothing removed. host: the computer that writes it, when this one only looks at it"""
    had, chosen = _load(), {"reads": True, "host": host} if host is not None else {}
    for c in had.values():
        if isinstance(c, dict) and c.get("id") == cloud and bool(c.get("reads")) == (host is not None):
            chosen = {**{k: c[k] for k in ("free", "limit", "auto", "cache") if k in c}, **chosen}
    rest = {r: c for r, c in had.items() if not isinstance(c, dict) or c.get("id") != cloud}
    write(file(), {**rest, root: {**chosen, "remote": remote, "id": cloud}})


def room(root):
    """(whether originals are removed from this computer, how many bytes of them stay). Only a plain yes is one"""
    got = need(root)
    limit = got.get("limit", LIMIT)
    if type(limit) is not int or limit <= 0:
        raise Stop("setup", f"{file()} has no usable limit for {root}.")
    return got.get("free") is True, limit


def choose(root, **what):
    """free, limit, auto; on a computer that only looks at the cloud: auto, cache, host"""
    write(file(), {**_load(), root: {**(need if what.keys() & {"free", "limit"} else either)(root), **what}})


def cache(root):
    """How many bytes of opened originals a computer that only looks at the cloud has at most"""
    got = looks(root).get("cache", CACHE)
    return got if type(got) is int and got > 0 else CACHE


def drop(root):
    """The library has no cloud any more"""
    write(file(), {r: c for r, c in _load().items() if r != root})


def root_of(cloud):
    """Where the library that has this cloud is by the list; None when none has"""
    return next((r for r, c in _load().items() if isinstance(c, dict) and c.get("id") == cloud), None)


def write(path, data, indent=2):
    """Whole or not at all, and on the disk when this returns"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, part = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=indent, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(part, path)
    except BaseException:
        os.unlink(part)
        raise


def machine():
    """This machine, by a hash of its id, which isn't to be told as it is (machine-id(5))"""
    try:
        raw = Path("/etc/machine-id").read_bytes().strip()
    except OSError:
        raw = b""
    if not raw:
        raise Stop("setup", "/etc/machine-id can't be read, and by it one machine alone writes the cloud.")
    return hashlib.sha256(b"nightdrive-photos-cloud:" + raw).hexdigest()[:32]


def states():
    base = os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state"
    return Path(base) / "nightdrive/photos"
