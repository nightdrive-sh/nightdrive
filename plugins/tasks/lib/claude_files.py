"""Claude Code's own files a turn writes without a card (#4243): its auto-memory (~/.claude*/projects/*/memory/) and
a plan mode's plan (~/.claude*/plans/). Both are outside the session's folder, so its auto mode asks about every
Write and Edit there, and each became an Allow card in Tasks: a project manager's memory notes all day, and every
Create plan's plan file. They are Claude Code's own bookkeeping, as a terminal session writes them, so permit.py lets
them through.

Standard library only, as permit.py: it runs with the user manager's environment.
"""

import os
from pathlib import Path

TOOLS = ("Write", "Edit")
# A Claude account's folder: ~/.claude, or one of its own beside it (~/.claude-feature, account.py), or the one
# CLAUDE_CONFIG_DIR names
NAME = ".claude"


def config_dirs(home=None, env=None):
    home = Path(home or Path.home())
    env = os.environ if env is None else env
    out = []
    try:
        out = [p for p in home.iterdir() if (p.name == NAME or p.name.startswith(NAME + "-")) and p.is_dir()]
    except OSError:
        pass
    if env.get("CLAUDE_CONFIG_DIR"):
        out.append(Path(env["CLAUDE_CONFIG_DIR"]))
    return [Path(os.path.normpath(p)) for p in out]


def own(tool, given, home=None, env=None):
    """True when the call writes a file in a memory or plans folder of a Claude account"""
    if tool not in TOOLS:
        return False
    path = str((given or {}).get("file_path") or "")
    if not path.startswith("/"):
        return False
    # normpath: a ../ can't climb out of the folder it names
    parts = Path(os.path.normpath(path)).parts
    for d in config_dirs(home, env):
        base = d.parts
        if parts[:len(base)] != base:
            continue
        rest = parts[len(base):]
        if len(rest) >= 2 and rest[0] == "plans":
            return True
        if len(rest) >= 4 and rest[0] == "projects" and rest[2] == "memory":
            return True
    return False
