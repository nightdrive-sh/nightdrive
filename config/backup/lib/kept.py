"""What a backup run leaves for looking at later without the network (#1615): the snapshots kept, the repository's size
and the files that couldn't be read. Settings › Backup opens at once and works away from home, as it reads only these.

snapshots.json   {"repository", "at", "rows": [restic's own entries]}
unreadable.json  {"repository", "at", "rows": [{"path", "error"}]}: at most restic.UNREADABLE_MAX of them. In a file of
                 its own, not in status.json: Claude's backup_status has that, and a file's name may be private.

Each names its repository, so what is left from another one after a new setup isn't shown as this one's.
"""
import json
import socket

import conf
import restic


def _path(name):
    return conf.STATE_DIR / (name + ".json")


def _save(cfg, name, rows):
    conf.write_atomic(_path(name), json.dumps({"repository": cfg["repository"], "at": conf.now(), "rows": rows},
                                              indent=1) + "\n")


def _read(cfg, name):
    """The rows kept for this repository, or None."""
    try:
        data = json.loads(_path(name).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("repository") != cfg["repository"]:
        return None
    return data.get("rows")


def save_unreadable(cfg, files):
    _save(cfg, "unreadable", files)


def unreadable(cfg):
    return _read(cfg, "unreadable")


def snapshots(cfg):
    return _read(cfg, "snapshots")


def refresh_snapshots(cfg):
    """The snapshots from the repository, kept for later too. Raises as restic does."""
    snaps = restic.snapshots(cfg)
    _save(cfg, "snapshots", snaps)
    return snaps


def own(snaps):
    """This computer's snapshots out of a repository's (another computer may share it), newest first: by the machine's
    tag, and by the host name those without any (from before the tag, or made by hand)."""
    mt, host = restic.machine_tag(), socket.gethostname()

    def mine(s):
        tags = [t for t in s.get("tags") or [] if t.startswith("machine-")]
        return mt in tags if tags and mt else s.get("hostname") == host
    return sorted((s for s in snaps if mine(s)), key=lambda s: s["time"], reverse=True)
