"""The programs installed on this computer, listed for the backup (#1613): the snapshot holds the home folder, and
these say what to install around it on a new computer. One name a line, as `dnf install` and `flatpak install` take
them, in conf.STATE_DIR/programs:

dnf.txt      the packages the person (or Nightdrive's setup) asked for, not their dependencies
flatpak.txt  the Flatpak apps, the user's and the system's

Web apps and plugins have no list: their own files in the home folder bring them back (webapp-add's .desktop files,
~/.local/share/nightdrive/plugins), and what a plugin installs with dnf or Flatpak is in these two.

`software installed` and ndsync_system.py read the same sources, but the first gives up on both when one fails and
neither has the system's Flatpak apps, so they are asked here.
"""
import os
import subprocess

import conf

TIMEOUT = 90        # seconds for each, as in hypr/scripts/software
LISTS = {
    "dnf.txt": ["dnf", "repoquery", "--userinstalled", "-q", "--queryformat", "%{name}\n"],
    "flatpak.txt": ["flatpak", "list", "--app", "--columns=application"],
}
# An empty answer that can't be true: a Fedora without one package asked for. No Flatpak apps is an ordinary answer
NEVER_EMPTY = ("dnf.txt",)


def folder():
    return conf.STATE_DIR / "programs"


def read(cmd):
    """The names the command prints, sorted, each once; None when it isn't there, fails or hangs."""
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                           timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    return None if r.returncode else sorted({ln.strip() for ln in r.stdout.splitlines() if ln.strip()})


def save():
    """Both lists as they are now. One that can't be read or written leaves its earlier list, and the other is still
    made: never an error, as the backup goes on without them."""
    for name, cmd in LISTS.items():
        names = read(cmd)
        if names is None or not names and name in NEVER_EMPTY:
            continue
        try:
            conf.write_atomic(folder() / name, "".join(n + "\n" for n in names))
        except OSError:
            pass


def covers(path, real):
    """Whether restic, given path, reaches the folder real (its links resolved): it stores a link as the link alone,
    and stays on path's own disk (--one-file-system), which / doesn't share with /home on Fedora's btrfs."""
    top = os.path.realpath(path)
    try:
        return (not os.path.islink(path) and os.path.commonpath([real, top]) == top
                and os.stat(top).st_dev == os.stat(real).st_dev)
    except OSError:
        return False


def with_lists(cfg):
    """cfg whose paths hold the lists: as it is when the home folder (or what has them) is backed up, else with their
    folder added. The folder is made even without a list: a path that comes and goes would change the snapshots' set of
    paths, which the prune keeps apart (restic.forget).

    With none of the paths there (their disk unplugged) it isn't added: restic then fails as it should, where the lists
    alone would make a snapshot that counts as a good backup, and in time prunes away the ones with the files."""
    if not any(os.path.lexists(p) for p in cfg["path"]):
        return cfg
    real = os.path.realpath(folder())
    try:
        os.makedirs(real, exist_ok=True)
    except OSError:
        return cfg          # restic would call it missing, and the run an error
    if any(covers(p, real) for p in cfg["path"]):
        return cfg
    return dict(cfg, path=cfg["path"] + [real])
