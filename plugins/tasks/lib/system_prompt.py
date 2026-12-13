"""A session's own rules (the spec's system: a project manager's, an app's conversation's, an Ask turn's), added to
Claude Code's system prompt so that each turn has the ones given with it (#5078).

Claude Code records a conversation's system prompt at its first request and sends that record on every resume, whatever
--append-system-prompt a later turn gives, until the conversation is compacted (--system-prompt-snapshot, on by default).
Off, it is rendered on each request: rules that stay the same are cached as before, and changed ones cost one turn that
reads the conversation uncached, so a caller keeps out of them what changes without need (a time, a count).

An older Claude Code doesn't know the flag and ends at once on one it doesn't know, so it is asked first (--help, some
tens of milliseconds): a version would have to be known for every computer's own.
"""

import functools
import re
import subprocess

FLAG = "--system-prompt-snapshot"
HELP_WAIT = 10      # s: an old or a busy computer's; without an answer the turn goes on without the flag


@functools.lru_cache(maxsize=None)
def knows_flag(claude):
    """Whether this Claude Code has FLAG; once per turn.py, so an update is seen by the next one"""
    try:
        r = subprocess.run([claude, "--help"], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=HELP_WAIT)
    except (OSError, subprocess.SubprocessError):
        return False        # one that can't start says so as the turn does
    return r.returncode == 0 and bool(re.search(re.escape(FLAG) + r"(?![\w-])", r.stdout))


def args(claude, system):
    """Claude Code's flags for it, on every turn: nothing of them is kept with the conversation"""
    if not system:
        return []
    return ["--append-system-prompt", system, *([FLAG, "off"] if knows_flag(claude) else [])]
