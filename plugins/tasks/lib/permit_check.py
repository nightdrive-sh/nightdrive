#!/usr/bin/env python3
"""Whether permit.py, a turn's permission server, starts (#5612), asked before Claude Code is given it.

Claude Code given `--permission-prompt-tool mcp__tasks__ask` whose server doesn't start fails every tool call ("MCP
tool mcp__tasks__ask … not found"), even a ToolSearch, and the turn ends with no answer: on another computer a module
missing from the bundle did that to every session (#5554's grants.py). So turn.py asks first, as Claude Code would
start it, for the first two calls (initialize, tools/list: ~50 ms, nothing written), and without the tool it starts
Claude Code without the flag and tells it what is missing (NOTE), for it to tell the user.

Standard library and Python 3.9 only: it goes to another computer with turn.py (remote.bundle_files)."""

import json
import os
import subprocess

BASE_ENV = ("HOME", "LOGNAME", "PATH", "SHELL", "TERM", "USER")
WAIT = 20       # s: a busy or a slow computer's Python, importing the server
CALLS = "".join(json.dumps(c) + "\n" for c in (
    {"jsonrpc": "2.0", "id": 1, "method": "initialize",
     "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "turn", "version": "1"}}},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}))
NOTE = ("Nightdrive Tasks' permission server (the tasks MCP server, which shows Allow and Deny on the task's page) "
        "didn't start on this computer: {why}. So anything this session's permission mode would ask the user about is "
        "refused without a card, and AskUserQuestion has no one to show it to. Say so in a line at the start of your "
        "reply, with that reason, so the user can fix it; then go on with what needs no permission.")
WHY_CHARS = 300


def fault(server):
    """Nothing ("") when the server (its MCP config entry: command, args, env) lists the tool "ask", else why not, in
    a line"""
    # The environment Claude Code gives a stdio server: a few of its own variables and the entry's env
    env = {k: os.environ[k] for k in BASE_ENV if k in os.environ}
    env.update(server.get("env") or {})
    try:
        p = subprocess.run([server["command"], *server["args"]], input=CALLS, env=env,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=WAIT)
    except subprocess.TimeoutExpired:
        return f"it didn't answer within {WAIT} s"
    except OSError as e:
        return f"it couldn't be run: {e.strerror or e}"
    for line in p.stdout.splitlines():
        try:
            answer = json.loads(line)
        except ValueError:
            continue
        if answer.get("id") == 2 and any(t.get("name") == "ask" for t in answer.get("result", {}).get("tools", [])):
            return ""
    # The traceback's last line names it ("ModuleNotFoundError: No module named 'grants'")
    last = [l.strip() for l in p.stderr.splitlines() if l.strip()]
    return (last[-1] if last else f"it ended with {p.returncode} and listed no tool")[:WHY_CHARS]
