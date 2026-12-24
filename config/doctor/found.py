"""What every check of `nightdrive doctor` is built on: a finding, a check's outcome, running a command, and which
checkout the desktop runs from.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.realpath(os.path.join(HERE, "../.."))
HOME = os.path.expanduser("~")
sys.path.append(os.path.join(REPO, "config/hypr/scripts"))     # unit_failed, session_env

# error: something is broken now. warning: it will bite, or a part of the desktop doesn't do its work. note: explained
# so that it isn't a mystery, with nothing the user has to do; notes alone still count as a clean result
LEVELS = ("error", "warning", "note")
TIMEOUT = 20      # seconds a command may take: a hung hyprctl or systemctl mustn't hang the doctor


class Finding:
    """One thing that is wrong: title says what, detail what is known of it, advice what to do, command does it.
    fix: the argv --fix runs after asking, only for what can't lose anything (link.sh, starting a unit); fix_note is
    what its question adds."""

    def __init__(self, level, title, detail="", advice="", command="", fix=None, fix_note=""):
        assert level in LEVELS, level
        self.level, self.title, self.detail = level, title, detail
        self.advice, self.command, self.fix, self.fix_note = advice, command, fix, fix_note

    def json(self, check):
        return {"check": check, "level": self.level, "title": self.title, "detail": self.detail,
                "advice": self.advice, "command": self.command, "fixable": bool(self.fix)}


class Skip(Exception):
    """The check doesn't apply here (no Hub joined, no desktop session): its message says why."""


def run(cmd, timeout=TIMEOUT, env=None):
    """(exit status, stdout, stderr), or None for a command that isn't there or took too long."""
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                           timeout=timeout, env={**os.environ, "LC_ALL": "C.UTF-8", **(env or {})})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.returncode, p.stdout, p.stderr


def live():
    """The checkout this desktop runs from, where its links lead: the doctor of a worktree looks at the desktop, not at
    itself. This one where both links are missing, which the links' check then tells."""
    for link in (".config/hypr", ".local/bin/nightdrive"):
        repo = os.path.dirname(os.path.dirname(os.path.realpath(os.path.join(HOME, link))))
        if os.path.isfile(os.path.join(repo, "link.sh")):
            return repo
    return REPO


def relink():
    """What a finding about links offers: link.sh. Only said, not offered by --fix, where live() had to fall back to a
    worktree: it would link the whole desktop there."""
    path = os.path.join(live(), "link.sh")
    worktree = os.path.isfile(os.path.join(live(), ".git"))
    return {"command": short(path), "fix": None if worktree else [path]}


def nightdrive():
    return os.path.join(live(), "bin/nightdrive")


def short(path):
    """A path as the user writes it: ~/…"""
    return "~" + path[len(HOME):] if path == HOME or path.startswith(HOME + "/") else path


def some(names, most=6):
    """A list in a line: the first few, then how many more."""
    names = list(names)
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")
