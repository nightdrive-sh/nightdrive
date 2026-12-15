#!/usr/bin/env python3
"""Which Claude account a task's session runs on (#3895), when there are several (topbar/scripts/claude-accounts:
~/.claude, the default, and each ~/.claude-* signed in, each with its own usage limits).

Jari 30.11.: Do task, Create plan and tasks_run can pick the account; a project has a default one (Cold Start '74 →
feature, the rest → the default). A session stays on the account it began on: Claude Code finds its conversation
only in that account's folder, so a later turn, a reply or a terminal goes on there whatever is picked.

- **The project's default:** a file `claude-account` in the list's folder beside `displayname` (look.py's icon and
  colour are there too), so the Hub syncs it. A name, not a folder: another computer has the account elsewhere, or
  not at all, and then its runs go on the caller's account as before.
- **A session's account:** the one Tasks started it on (runs.settings' config), else the folder its transcript is in.
  Not the path first (#3943): accounts may share one projects folder (~/.claude-feature/projects a link to
  ~/.claude/projects), and then the transcript is found under whichever account is looked in first. In such a shared
  folder the account whose session-env has the session is the one; and a session there may go on with either
  account, as Claude Code finds its conversation from both.
- **Order for a new session:** the account given, the project's default, the caller's (CLAUDE_CONFIG_DIR: tasks_run
  from a session on another account), else the default.
- **An account turned off** (`nightdrive claude accounts off NAME`, #5230: a lapsed subscription) isn't offered, and
  one given or set as a project's default is passed over for the next in that order, with a quiet line (fallback),
  not an error: a PM's or a project's choice made before it went off goes on working. A session already on it stays
  there (Claude Code finds its conversation only in its folder).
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
    """[{name, dir, default, signedIn, plan, off}], the default first, the ones turned off too (a session on one still
    finds its folder); [] when claude-accounts can't tell (one account)"""
    global _every
    if _every is None:
        try:
            p = subprocess.run([str(ACCOUNTS), "--all", "--json"], capture_output=True, text=True, timeout=10,
                               stdin=subprocess.DEVNULL)
            _every = json.loads(p.stdout or "[]") if p.returncode == 0 else []
        except (OSError, subprocess.SubprocessError, ValueError):
            _every = []
    return _every


def on():
    """The accounts that are on: the ones offered where an account is chosen"""
    return [a for a in every() if not a.get("off")]


def is_off(name):
    return any(a.get("name") == name and a.get("off") for a in every())


def dir_of(name):
    """The account's config folder; ValueError when there is none of that name, or it is turned off"""
    if is_off(name):
        raise ValueError(f"The {name} account is off: `nightdrive claude accounts on {name}` turns it back on.")
    for a in on():
        if a.get("name") == name:
            return a["dir"]
    names = ", ".join(a["name"] for a in on()) or "default"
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


@store.locked()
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
    """The config folder the session is on: the one Tasks started it on, else its transcript's; "" when not known"""
    kept = runs.settings(sid).get("config", "") if sid else ""
    if kept:
        return kept
    return of_transcript(sid, transcript) if transcript else ""


def of_transcript(sid, transcript):
    """The account of a transcript CONF/projects/FOLDER/SID.jsonl: CONF, unless other accounts share its projects
    folder, where the path says nothing: then the one with the session's session-env (Claude Code's own, per account)"""
    conf = str(Path(transcript).parents[2])
    sharing = sharers(conf)
    if len(sharing) > 1 and sid:
        for d in sharing:
            if os.path.isdir(os.path.join(d, "session-env", sid)):
                return d
    return conf


def sharers(conf):
    """The accounts' folders whose projects folder is conf's (conf itself among them)"""
    real = os.path.realpath(os.path.join(conf, "projects"))
    dirs = [a["dir"] for a in every() if a.get("dir")]
    if norm(conf) not in map(norm, dirs):
        dirs.append(conf)
    return [d for d in dirs if os.path.realpath(os.path.join(norm(d), "projects")) == real]


def choose(lst, sid, given="", transcript=""):
    """The config folder a turn of the session runs with (as norm gives it). given: an account's name."""
    kept = of_session(sid, transcript)
    if given and is_off(given):
        given = ""      # passed over (fallback() says so): the next in the order
    if given:
        want = dir_of(given)
        # Another account only where it finds the conversation too: one sharing the projects folder
        if kept and norm(kept) != norm(want) and norm(want) not in map(norm, sharers(kept)):
            raise ValueError(f"Its session is on the {name_of(kept)} account: Claude Code finds the conversation "
                             f"only there.")
        return norm(want)
    kept = usable(kept) if kept else ""
    if kept:
        return norm(kept)
    default = project(lst)
    if default and any(a.get("name") == default for a in on()):
        return norm(dir_of(default))
    caller = os.environ.get("CLAUDE_CONFIG_DIR", "")
    # A session still on an account turned off: its runs go to the default, not on with it
    return norm("" if caller and off_dir(caller) else caller)


def usable(conf):
    """The folder a session on conf goes on with: conf, or when its account is off (#5230) one that is on and finds the
    conversation too (sharing its projects folder, the default first); where none does, conf, as only there can it go
    on"""
    return next((d for d in sharers(conf) if not off_dir(d)), conf) if off_dir(conf) else conf


def off_dir(conf):
    """Whether the config folder is an account turned off"""
    return any(a.get("off") and norm(a.get("dir", "")) == norm(conf) for a in every())


def fallback(lst, given, conf, kept=""):
    """The quiet line when an account turned off was passed over, "" otherwise: the one given, the one the session
    began on (kept: of_session() before this turn's choose() records the new one), or the project's default for a
    new session"""
    if given and is_off(given):
        passed = given
    elif kept:
        passed = name_of(kept) if off_dir(kept) else ""
    else:
        passed = "" if given else project(lst) if is_off(project(lst)) else ""
    if not passed or name_of(conf) == passed:
        return ""
    return f"The {passed} account is off: on the {name_of(conf)} account instead."


def env_value(conf):
    """CLAUDE_CONFIG_DIR for the folder: None for the default, which Claude Code uses without it (set, it would look
    for its settings in ~/.claude/.claude.json, not ~/.claude.json)"""
    return None if norm(conf) == norm(DEFAULT_DIR) else norm(conf)


def info(lst):
    """For the window: the accounts' names, the project's default and whether there is a choice to show"""
    names = [a["name"] for a in on()]
    own = project(lst)
    return {"accounts": names, "account": "" if is_off(own) else own}
