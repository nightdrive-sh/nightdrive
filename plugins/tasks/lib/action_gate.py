#!/usr/bin/env python3
"""The question before an action that asks (confirm: a deploy to production, #5012), for every way in: a terminal is
asked, and anything else must say it has asked (--yes): the window after its own question, Claude's tool after its card.
A Claude session's own shell can't say so: --yes there would be Claude's word for the user's."""

import os
import sys

import signal_emit


def claude_shell():
    """Claude, but not through the nightdrive MCP, whose tool has asked on screen"""
    return signal_emit.by() == "claude" and not os.environ.get("NIGHTDRIVE_MCP")


def ask(action, yes=False, quiet=False):
    """Returns when the action may run; ValueError when not. quiet: no question (--json)"""
    if not action["confirm"]:
        return
    name = action["name"]
    if claude_shell():
        raise ValueError(f"{name} asks the user before it runs: run it with the tasks_action_run tool, which does.")
    if yes:
        return
    if quiet or not (sys.stdin.isatty() and sys.stderr.isatty()):
        raise ValueError(f"{name} asks before it runs: --yes runs it.")
    sys.stderr.write(f"Run {name}?\n  {action['command'] or action['instruction']}\n[y/N] ")
    sys.stderr.flush()
    if sys.stdin.readline().strip().lower() not in ("y", "yes"):
        raise ValueError("Not run.")


def keep(was, now):
    """Claude's shell may not take the question away either, and so run it on its next line"""
    if was["confirm"] and claude_shell() and (now is None or not now["confirm"]):
        raise ValueError(f"{was['name']} asks the user before it runs: only the user, or the tasks_action_set and "
                         "tasks_action_remove tools, may change that.")
