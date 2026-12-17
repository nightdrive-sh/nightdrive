"""A session's own rules (the spec's system: a project manager's, an app's conversation's, an Ask turn's), added to
Claude Code's system prompt so that each turn has the ones given with it (#5078).

Claude Code records a conversation's system prompt at its first request and sends that record on every resume, whatever
--append-system-prompt a later turn gives, until the conversation is compacted (--system-prompt-snapshot, on by default).
Off, it is rendered on each request: rules that stay the same are cached as before, and changed ones cost one turn that
reads the conversation uncached, so a caller keeps out of them what changes without need (a time, a count).

An older Claude Code doesn't know the flag and ends at once on one it doesn't know, so it is asked first (--help, some
tens of milliseconds): a version would have to be known for every computer's own.

Ask Claude's turns ask here too (#5081): the Hub's (hub/ask/turn.py) imports this file, the desktop's (hypr/scripts/
ask-claude.d/setup.sh) runs it: `system_prompt.py CLAUDE` prints the flags to add, one a line, or nothing.
"""

import os
import re
import subprocess
import sys

FLAG = "--system-prompt-snapshot"
HELP_WAIT = 10      # s: an old or a busy computer's; without an answer the turn goes on without the flag


def knows_flag(claude, env):
    """Whether this Claude Code has FLAG. env: the turn's, as one that is a script finds its node by its PATH"""
    try:
        r = subprocess.run([claude, "--help"], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=HELP_WAIT)
    except (OSError, subprocess.SubprocessError):
        return False        # one that can't start says so as the turn does
    return r.returncode == 0 and bool(re.search(re.escape(FLAG) + r"(?![\w-])", r.stdout))


def unrecorded(claude, env):
    """The flags that keep a turn's rules its own, or none for a Claude Code that doesn't know them"""
    return [FLAG, "off"] if knows_flag(claude, env) else []


def args(spec, env):
    """Claude Code's flags for the spec's turn, on every turn: nothing of them is kept with the conversation. unruled: work
    in a session an Ask turn began, whose recorded rules (change nothing) it would be told again"""
    system = spec.get("system")
    rules = ["--append-system-prompt", system] if system else []
    return rules + (unrecorded(spec["claude"], env) if system or spec.get("unruled") else [])


if __name__ == "__main__":
    print("\n".join(unrecorded(sys.argv[1], dict(os.environ))))
