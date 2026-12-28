#!/usr/bin/env python3
"""`nightdrive backup`'s settings and state (docs/backup.md). Each machine backs up its own disk, so both stay on it
(docs/sync.md › What stays with each machine).

~/.config/nightdrive/backup.conf, `key = value` lines as the apps' .conf files have them:

    repository = sftp:backup-server:/home/laptop restic's repository (sftp:, s3:, b2:, rclone:, rest: or a path)
    password-cmd = secret-tool lookup service nightdrive-backup repository sftp:backup-server:/home/laptop
    path = ~                                           what to back up; a line each, ~ for the home folder
    keep-daily = 7                                     the snapshots kept (keep-weekly, keep-monthly, keep-yearly)

The password comes from a command and never sits in a file: the keyring's by default, or a password manager's
(`op read op://…`). ~/.config/nightdrive/backup-excludes.txt is restic's --exclude-file, written from
config/backup/excludes.txt the first time; a line the default gains later is added to it once (new_excludes.py).
"""
import json
import os
import shlex
import tempfile
import time
from pathlib import Path

HOME = Path.home()
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", HOME / ".config")) / "nightdrive"
CONF = CONFIG_DIR / "backup.conf"
EXCLUDES = CONFIG_DIR / "backup-excludes.txt"
EXCLUDES_DEFAULT = Path(__file__).resolve().parent.parent / "excludes.txt"
# Lines the default gained after people had their own list: (the line, the line of theirs it belongs with). An update
# adds each once to a list that still has the other (new_excludes.py). Fedora's aarch64 Steam has a folder of its own (#6191)
EXCLUDES_NEW = (("$HOME/.local/share/Steam-ARM64", "$HOME/.local/share/Steam"),)
STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state")) / "nightdrive" / "backup"
STATUS = STATE_DIR / "status.json"
# There while the person has the timer off (`timer off`, `setup --no-timer`): a file of its own, as a run rewrites
# status.json from what it read at its start
TIMER_OFF = STATE_DIR / "timer-off"
# The EXCLUDES_NEW lines this machine's list has had, one a line: one the person took out since stays out
EXCLUDES_HAD = STATE_DIR / "excludes-had"

# The keyring entry's attributes: one password per repository
KEYRING_SERVICE = "nightdrive-backup"
# What is kept after each prune, unless backup.conf says otherwise: a week of days, two months of weeks, two years of
# months, and a snapshot a year for ten years
KEEP = {"keep-daily": 7, "keep-weekly": 8, "keep-monthly": 24, "keep-yearly": 10}
LIST_KEYS = ("path",)
KEYS = ("repository", "password-cmd") + LIST_KEYS + tuple(KEEP)


def keyring_cmd(repository):
    return "secret-tool lookup service %s repository %s" % (KEYRING_SERVICE, shlex.quote(repository))


def parse(text):
    """{key: value} from backup.conf's text, `path` as a list. An unknown key is an error: a typo would otherwise
    leave a folder out of every backup without a word."""
    out = {"path": []}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or key not in KEYS:
            raise ValueError("backup.conf line %d: %r is not a setting (%s)" % (n, line, ", ".join(KEYS)))
        if key in LIST_KEYS:
            out[key].append(value)
        elif key in KEEP:
            if not value.isdigit():
                raise ValueError("backup.conf line %d: %s takes a number" % (n, key))
            out[key] = int(value)
        else:
            out[key] = value
    return out


def raw(path=None):
    """backup.conf's settings as written (~ unexpanded, no defaults), or None without one."""
    try:
        return parse(Path(path or CONF).read_text())
    except FileNotFoundError:
        return None


def load(path=None):
    """The settings, defaults filled in, or None without a backup.conf (backup not set up)."""
    path = Path(path or CONF)
    try:
        cfg = parse(path.read_text())
    except FileNotFoundError:
        return None
    if not cfg.get("repository"):
        raise ValueError("backup.conf has no repository (nightdrive backup setup REPOSITORY)")
    for key, n in KEEP.items():
        cfg.setdefault(key, n)
    cfg.setdefault("password-cmd", keyring_cmd(cfg["repository"]))
    cfg["path"] = [str(Path(p).expanduser()) for p in cfg["path"] or ["~"]]
    return cfg


def render(repository, paths, password_cmd=None, keep=None):
    """backup.conf's text for a setup. keep: keep-* values to write instead of the defaults."""
    lines = ["# nightdrive backup (docs/backup.md). This machine's own: it isn't synced.",
             "repository = " + repository,
             "password-cmd = " + (password_cmd or keyring_cmd(repository))]
    lines += ["path = " + p for p in paths or ["~"]]
    lines += ["%s = %d" % kv for kv in dict(KEEP, **(keep or {})).items()]
    return "\n".join(lines) + "\n"


def save(text, path=None):
    write_atomic(Path(path or CONF), text)


def ensure_excludes(path=None):
    """The excludes file, from the default the first time; the person's own edits are never overwritten."""
    path = Path(path or EXCLUDES)
    if not path.exists():
        write_atomic(path, EXCLUDES_DEFAULT.read_text())
        excludes_had([line for line, _ in EXCLUDES_NEW])    # all in the default
    return path


def excludes_had(more=()):
    """The EXCLUDES_NEW lines the list has had, with more recorded among them."""
    try:
        had = EXCLUDES_HAD.read_text().splitlines()
    except FileNotFoundError:
        had = []
    new = [line for line in more if line not in had]
    if new:
        write_atomic(EXCLUDES_HAD, "\n".join(had + new) + "\n")
    return had + new


def read_status():
    try:
        return json.loads(STATUS.read_text())
    except (FileNotFoundError, ValueError):
        return {}


def write_status(status):
    write_atomic(STATUS, json.dumps(status, indent=1) + "\n")


def timer_off(off=None):
    """Whether the person turned the timer off; with off, records it (True) or forgets it (False)."""
    if off:
        write_atomic(TIMER_OFF, now() + "\n")
    elif off is False:
        TIMER_OFF.unlink(missing_ok=True)
    return TIMER_OFF.exists()


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="." + path.name)
    try:
        # surrogateescape: a list with a file name that isn't UTF-8 goes back as it was read (new_excludes.py)
        with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError:         # a full disk: each try would leave its file behind, running.py's every 2 seconds
        os.unlink(tmp)
        raise


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def age_hours(stamp, at=None):
    """Hours since a status timestamp, None for never."""
    if not stamp:
        return None
    then = time.mktime(time.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S"))
    return ((at or time.time()) - then) / 3600
