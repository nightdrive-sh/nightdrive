"""Access's Home Assistant choices for Claude's calls (#1830): bin/home-assistant and lib/configs.py keep to them.

Nightdrive's MCP server runs a tool with NIGHTDRIVE_MCP=1 and the area's choices in NIGHTDRIVE_MCP_OPTIONS
({"unlock": false}). The launcher and the bar don't set it, so the user's own controls have no limits.
"""
import json
import os


def claude_options():
    """Access's choices for Claude's call, {option: on}; None when this isn't Claude's (no limits). What can't be read
    is {}: every choice off, as they only ever allow more."""
    if os.environ.get("NIGHTDRIVE_MCP") != "1":
        return None
    try:
        options = json.loads(os.environ.get("NIGHTDRIVE_MCP_OPTIONS", ""))
    except ValueError:
        return {}
    return options if isinstance(options, dict) else {}


def allowed(option):
    options = claude_options()
    return options is None or options.get(option) is True


# The end of every refusal: Claude says so rather than finding another way round (a service call, a script)
THEIRS = "That is theirs to do; don't try it another way."
WHERE = "the user's Access (Settings › Claude › Access › Home Assistant)"
