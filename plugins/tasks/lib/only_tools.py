#!/usr/bin/env python3
"""An app's conversation with a few of Nightdrive's tools and nothing else (chat.py --only-tools, #5070): Home's, which
arranges its pages. Of Claude Code's own tools it has only AskUserQuestion, the question on the app's pane, and of MCP
servers Nightdrive's, which lists only the tools named (registry.py's ONLY). No shell, no files, no web, so there is
nothing to hold to a folder (--sandbox).

What is named is what it has: Claude Code isn't given the rest (--tools, --strict-mcp-config), rather than told not to
use them. --restricted leaves out the user's and a folder's settings as well, with their hooks and plugins, which would
run outside all this, as Ask Claude does (ask-claude.d/setup.sh).
"""

import json
import re
from pathlib import Path

NIGHTDRIVE = Path(__file__).resolve().parents[3] / "bin/nightdrive"     # this checkout's: a worktree's own tools
NAME = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")       # as registry.NAME
ONLY = "NIGHTDRIVE_MCP_ONLY"                       # registry.ONLY
CHAT = "NIGHTDRIVE_CHAT"                           # chat.CHAT_VAR
ASK = "AskUserQuestion"


def names(text):
    """The tools of --only-tools a,b: refused when none is named, which would mean no limit to a reader of the spec"""
    out = [n.strip() for n in text.split(",") if n.strip()]
    if not out or not all(NAME.match(n) for n in out):
        raise ValueError("--only-tools takes the names of Nightdrive's tools, with commas between.")
    return out


def servers(only, key=""):
    """The MCP servers of such a conversation (runs.launch's mcp): Nightdrive's, with the tools named. Its tools are
    told the conversation's key as a shell's are (NIGHTDRIVE_CHAT), named here rather than left to the environment
    Claude Code passes on: what a tool adds there is a card in that conversation (claude_chat.added, #5471)"""
    env = {ONLY: ",".join(only), **({CHAT: key} if key else {})}
    return {"nightdrive": {"command": str(NIGHTDRIVE), "args": ["mcp"], "env": env}}


def args(only, config_dir):
    """Claude Code's flags for it. The model is the user's own choice, the one setting kept"""
    model = user_model(config_dir)
    # access_request too: the server lists it when Access has one of these tools' rights at No, so Claude can ask the
    # user for it on Nightdrive's card (config/mcp/grants.py, #5554)
    named = [*only, "access_request"]
    return ["--restricted", "--tools", ASK, "--allowedTools", *(f"mcp__nightdrive__{n}" for n in named),
            *(["--model", model] if model else [])]


def user_model(config_dir):
    """"" for config_dir: the session has a model of its own"""
    if not config_dir:
        return ""
    try:
        model = json.loads((Path(config_dir) / "settings.json").read_text(encoding="utf-8")).get("model")
    except (OSError, ValueError, AttributeError):
        return ""
    return model if isinstance(model, str) else ""
