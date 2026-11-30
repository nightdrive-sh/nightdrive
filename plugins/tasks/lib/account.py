#!/usr/bin/env python3
"""Which Claude account a task's session runs on (#3895), when there are several (topbar/scripts/claude-accounts:
~/.claude, the default, and each ~/.claude-* signed in, each with its own usage limits).

Jari 30.11.: Do task, Create plan and tasks_run can pick the account; a project has a default one (Cold Start '74 →
feature, the rest → the default). A session stays on the account it began on: Claude Code finds its conversation
only in that account's folder, so a later turn, a reply or a terminal goes on there whatever is picked.

- **The project's default:** a file `claude-account` in the list's folder beside `displayname` (look.py's icon and
  colour are there too), so the Hub syncs it. A name, not a folder: another computer has the account elsewhere, or
  not at all, and then its runs go on the caller's account as before.
- **A session's account:** the folder its transcript is in, else the one it was started on (runs.settings' config,
  kept before Claude Code has written anything).
- **Order for a new session:** the account given, the project's default, the caller's (CLAUDE_CONFIG_DIR: tasks_run
  from a session on another account), else the default.
"""

import json
import os
import subprocess
from pathlib import Path

import runs
import store

HERE = Path(__file__).resolve().parent
# claude-accounts; a test puts one here that lists its own
ACCOUNTS = Path(os.environ.get("NIGHTDRIVE_CLAUDE_ACCOUNTS") or HERE.parents[2] / "config/topbar/scripts/claude-accounts")
FILE = "claude-account"     # in the list's folder
DEFAULT_DIR = str(Path.home() / ".claude")

_every = None


def every():
    """[{name, dir, default, signedIn, plan}], the default first; [] when claude-accounts can't tell (one account)"""
    global _every
    if _every is None:
        try:
            p = subprocess.run([str(ACCOUNTS), "--json"], capture_output=True, text=True, timeout=10,
                               stdin=subprocess.DEVNULL)
            _every = json.loads(p.stdout or "[]") if p.returncode == 0 else []
        except (OSError, subprocess.SubprocessError, ValueError):
            _every = []
    return _every


def dir_of(name):
    """The account's config folder; ValueError when there is none of that name"""
    for a in every():
        if a.get("name") == name:
            return a["dir"]
    names = ", ".join(a["name"] for a in every()) or "default"
    raise ValueError(f"No Claude account named {name!r}: {names}.")


def name_of(conf):
    """The account's name ("default" for ~/.claude, or a folder that isn't one of them)"""
    conf = norm(conf)
    for a in every():
        if norm(a.get("dir", "")) == conf:
            return a["name"]
    return "default" if conf == norm(DEFAULT_DIR) else os.path.basename(conf).lstrip(".").removeprefix("claude-")


def norm(conf):
    return os.path.normpath(os.path.expanduser(conf)) if conf else norm(DEFAULT_DIR)


# The project's default

def project(lst):
    """The project's default account's name, "" for none"""
    f = lst["path"] / FILE
    try:
        return f.read_text(encoding="utf-8").strip() if f.is_file() else ""
    except (OSError, UnicodeDecodeError):
        return ""


def set_project(lst, name):
    """Sets the project's default ("" takes it away); a snapshot, so ⌘Z takes it back as a rename's"""
    name = (name or "").strip()
    if name:
        dir_of(name)    # only one this computer has: a typo would quietly run on another account
    f = lst["path"] / FILE
    sid = store.snapshot([f])
    if name:
        store.write(f, name + "\n")
    elif f.is_file():
        f.unlink()
    store.settle(sid, names=True)
    return sid


# A session's

def of_session(sid, transcript=""):
    """The config folder the session is on: its transcript's, else the one it was started on; "" when not known"""
    if transcript:
        return str(Path(transcript).parents[2])     # CONF/projects/FOLDER/SID.jsonl
    return runs.settings(sid).get("config", "") if sid else ""


def choose(lst, sid, given="", transcript=""):
    """The config folder a turn of the session runs with (as norm gives it). given: an account's name."""
    kept = of_session(sid, transcript)
    if given:
        want = dir_of(given)
        if kept and norm(kept) != norm(want):
            raise ValueError(f"Its session is on the {name_of(kept)} account: Claude Code finds the conversation "
                             f"only there.")
        return norm(want)
    if kept:
        return norm(kept)
    default = project(lst)
    if default and any(a.get("name") == default for a in every()):
        return norm(dir_of(default))
    return norm(os.environ.get("CLAUDE_CONFIG_DIR", ""))


def env_value(conf):
    """CLAUDE_CONFIG_DIR for the folder: None for the default, which Claude Code uses without it (set, it would look
    for its settings in ~/.claude/.claude.json, not ~/.claude.json)"""
    return None if norm(conf) == norm(DEFAULT_DIR) else norm(conf)


def info(lst):
    """For the window: the accounts' names, the project's default and whether there is a choice to show"""
    names = [a["name"] for a in every()]
    return {"accounts": names, "account": project(lst)}
