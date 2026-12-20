"""Network Drives' list of drives: ~/.config/nightdrive/netdrive.json, machine-specific, never in the repo.

    {"drives": [{"name": "Files", "ssh": "storage-files", "path": "~/Storage/Files"},
                {"name": "Photos", "ssh": "storage-photos", "path": "~/Storage/Photos", "read_only": true},
                {"name": "Jotta", "remote": "jotta:Sync", "path": "~/Storage/Jotta"}]}

A drive is either an ssh host (`ssh`: a Host of ~/.ssh/config, its key and agent as ssh has them, so no password is
ever written anywhere; `root`: an optional folder there) or any remote of `rclone config` (`remote`: "name:path"; what
it needs to log in is rclone's). An ssh drive's `key`, set by netdrive key, is a key of its own (lib/sshkey.py)
instead of the Host's. The name is the unit's instance (netdrive@Files.service), so it stays a plain word.
"""
import json
import os
import pwd
import re
from pathlib import Path

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
# The folder the drives go in when add gets no --path: one plain local folder in home, each drive a folder in it
DEFAULT_PARENT = "~/Storage"


class Refused(Exception):
    """A message for the user: printed as it is, exit 1"""


def config_file():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "nightdrive" / "netdrive.json"


def load():
    """[drive dicts], [] without the file. A broken file is refused rather than read as empty: add would overwrite it."""
    f = config_file()
    try:
        data = json.loads(f.read_text())
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        raise Refused(f"{f} can't be read: {e}")
    drives = data.get("drives") if isinstance(data, dict) else None
    if not isinstance(drives, list):
        raise Refused(f"{f} has no \"drives\" list.")
    return [d for d in drives if isinstance(d, dict) and NAME.match(str(d.get("name", "")))]


def save(drives):
    f = config_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"drives": drives}, indent=2) + "\n")
    os.replace(tmp, f)


def init():
    """An empty list, if there is none yet (the installer: plugin.conf's installed tests for the file)"""
    if not config_file().exists():
        save([])
    return {"file": str(config_file())}


def get(name):
    for d in load():
        if d["name"] == name:
            return d
    raise Refused(f"No drive named {name}: netdrive list shows them.")


def mountpoint(d):
    """The drive's folder, absolute and as /proc/self/mounts has it: its parent may be a link (~/Storage on another
    disk). The folder itself isn't resolved, as that would ask the mounted drive."""
    parent, name = os.path.split(_path(d))
    return os.path.join(os.path.realpath(parent), name)


def own_home():
    """Whether HOME is the user's own, as systemd has it. A throwaway one (a test's, testwin's) may have a drive of the
    same name, but the user's services and their mounts aren't its to touch (#5054)."""
    try:
        home = pwd.getpwuid(os.getuid()).pw_dir
    except KeyError:
        return False
    return os.path.realpath(os.path.expanduser("~")) == os.path.realpath(home)


def _path(d):
    return os.path.abspath(os.path.expanduser(d.get("path") or f"{DEFAULT_PARENT}/{d['name']}"))


def new(name, ssh="", remote="", path="", root="", read_only=False):
    """The drive as add would save it, or Refused"""
    if not NAME.match(name):
        raise Refused(f"{name!r}: a drive's name is letters, digits, - and _ (it names its service).")
    if name == "all":                          # netdrive start|stop|restart all means every drive
        raise Refused("all stands for every drive in netdrive's commands: give the drive another name.")
    if bool(ssh) == bool(remote):
        raise Refused("Give either --ssh HOST (a Host of ~/.ssh/config) or --remote NAME:PATH (from rclone config).")
    if remote and ":" not in remote:
        raise Refused(f"{remote!r}: an rclone remote is NAME:PATH, e.g. jotta:Sync (rclone listremotes lists them).")
    if ssh and not re.match(r"^[A-Za-z0-9._@-]+$", ssh):
        raise Refused(f"{ssh!r}: give the Host's name from ~/.ssh/config.")
    drives = load()
    if any(d["name"] == name for d in drives):
        raise Refused(f"There is a drive named {name} already: netdrive remove {name} first.")
    d = {"name": name}
    if ssh:
        d["ssh"] = ssh
        if root:
            d["root"] = root
    else:
        d["remote"] = remote
    path = path or f"{DEFAULT_PARENT}/{name}"
    d["path"] = path
    home = os.path.expanduser("~")
    where = mountpoint(d)
    if not _path(d).startswith(home + os.sep):
        raise Refused(f"{path}: the folder goes under your home folder.")
    for o in drives:
        mine, theirs = where + os.sep, mountpoint(o) + os.sep
        if mine.startswith(theirs) or theirs.startswith(mine):
            raise Refused(f"{path} is inside {o['name']}'s folder or holds it: one drive can't be inside another.")
    if read_only:
        d["read_only"] = True
    return d


def add(name, **options):
    d = new(name, **options)
    save([*load(), d])
    return d


def set_key(name, key):
    """The drive's own ssh key (lib/sshkey.py), or none again: it logs in as its Host does"""
    drives = load()
    for d in drives:
        if d["name"] == name:
            d.pop("key", None)
            if key:
                d["key"] = key
            save(drives)
            return d
    raise Refused(f"No drive named {name}: netdrive list shows them.")


def remove(name):
    drives = load()
    left = [d for d in drives if d["name"] != name]
    if len(left) == len(drives):
        raise Refused(f"No drive named {name}: netdrive list shows them.")
    save(left)
    return {"removed": name}
