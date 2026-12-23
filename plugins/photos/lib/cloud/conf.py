"""Which remote each library on this machine has: ~/.config/nightdrive/photos-cloud.json, this machine's own and never synced,
as one machine writes a library's cloud (docs/sync.md).

  {"/home/me/Pictures": {"remote": "box:Photos", "id": "4f0c…"}}

id is the cloud's own (remote.CONTROL's library.json): the record (state.py) is named by it, so another remote never
meets this one's record."""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from . import Stop

ID = re.compile(r"[0-9a-f]{32}")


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


def need(root):
    got = get(root)
    if not got:
        raise Stop("setup", "Photos Cloud isn't set up: photos cloud setup REMOTE (an rclone remote, as box:Photos)")
    return got


def put(root, remote, cloud):
    """The library at root has this cloud, and no other library has it any more"""
    rest = {r: c for r, c in _load().items() if not isinstance(c, dict) or c.get("id") != cloud}
    write(file(), {**rest, root: {"remote": remote, "id": cloud}})


def root_of(cloud):
    """Where the library that has this cloud is by the list; None when none has"""
    return next((r for r, c in _load().items() if isinstance(c, dict) and c.get("id") == cloud), None)


def write(path, data):
    """Whole or not at all, and on the disk when this returns"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, part = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2, sort_keys=True)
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
