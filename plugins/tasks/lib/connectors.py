#!/usr/bin/env python3
"""Whether a project's sessions get the claude.ai connectors (#3960). Claude Code brings an account's claude.ai
connectors (Gmail, Drive, Calendar, Slack, the Dashboard…) into every session; a PM or a task's run rarely needs
them, and they cost tokens: their instructions and tools enter the context at the start and again as they reconnect,
nearly every turn. So Tasks starts its sessions without them (ENABLE_CLAUDEAI_MCP_SERVERS=false), unless the project
turns them on (`cli.py folder --connectors on`). Nightdrive's own MCP and a project's .mcp.json stay either way.
"""

import json
import os
from pathlib import Path

import store

CONFIG = store.CONFIG    # ~/.config/nightdrive/tasks, a test folder's own beside it
SETTINGS = CONFIG / "connectors.json"    # {list id: true}: the projects whose sessions keep them
VAR = "ENABLE_CLAUDEAI_MCP_SERVERS"


def settings():
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def on(lst):
    return bool(lst) and settings().get(lst["id"]) is True


@store.locked()
def set_on(lst, value):
    every = settings()
    if value:
        every[lst["id"]] = True
    else:
        every.pop(lst["id"], None)
    store.write(SETTINGS, json.dumps(every, ensure_ascii=False, indent=1) + "\n")


def env(lst):
    """What a session of the project gets in its environment: the variable that leaves them out, or None for one
    taken away (the caller's own doesn't decide; Claude Code's default is with them)"""
    return {VAR: None if on(lst) else "false"}


def apply(environ, extra):
    """environ with extra in it, a None taking its key away"""
    for k, v in (extra or {}).items():
        if v is None:
            environ.pop(k, None)
        else:
            environ[k] = v
    return environ
