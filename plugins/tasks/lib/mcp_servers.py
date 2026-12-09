#!/usr/bin/env python3
"""Which MCP servers a project's sessions get (#3966). Jari 30.11.: some projects need hardly any; each server's
tools and instructions cost tokens on every turn. Picked per project in Tasks' ⋯ menu (MCP servers…), with
`tasks mcp LIST --on/--off NAME…` or the PM's tasks_project_mcp_set.

The servers are what Claude Code would load in the project's folder: the account's own (user scope, its
.claude.json), the folder's local ones (the same file's projects entry) and the project's .mcp.json, plus the
claude.ai connectors (connectors.py, an environment variable of their own). Tasks' own permission server (`tasks`,
turn.py's permit.py) is always there and isn't listed.

Nothing picked: Claude Code's own choice, as before. Once a project has a choice, its sessions run with
--strict-mcp-config and exactly the servers that are on, given with --mcp-config. A .mcp.json server is on by default
only if Claude Code has it approved (enabledMcpjsonServers, enableAllProjectMcpServers): strict mode would otherwise
start one Claude Code never asked about. Without `nightdrive`, the tasks_* tools are gone: the prompts then say to use
the `tasks` command (NO_NIGHTDRIVE).
"""

import hashlib
import json
import os
from pathlib import Path

import account
import connectors
import private
import store

SETTINGS = connectors.CONFIG / "mcp.json"     # {list id: {server name: true|false}}, this computer's
CLAUDEAI = "claude.ai"      # the connectors, as a row of their own
OWN = "tasks"               # Tasks' permission server: always given, never listed
NIGHTDRIVE = "nightdrive"
SCOPES = ("user", "local", "project")
VAR = "NIGHTDRIVE_CLAUDE_MCP"     # terminal-or-claude: --strict-mcp-config --mcp-config with it (a file's path)
GIVEN = store.STATE / "mcp"      # those files, one a project, 0600 in a 0700 folder
NO_NIGHTDRIVE = """

Nightdrive's MCP server is off in this project, so the tasks_* and inbox_* tools aren't there: use the `tasks` \
command in their place (`tasks list --list LIST`, `tasks show N`, `tasks add --parent N --note TEXT TITLE`, \
`tasks edit N --note-append TEXT`, `tasks done N`, `tasks run N`, `tasks message N TEXT`, `tasks pm message LIST TEXT`, `tasks land N`)."""


def read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def every():
    return read_json(SETTINGS)


def choices(lst):
    """The project's own choices, {name: bool}; {} when it has none (Claude Code's own)"""
    got = every().get(lst["id"]) if lst else None
    return {k: v for k, v in got.items() if isinstance(v, bool)} if isinstance(got, dict) else {}


def user_file(conf):
    """The account's .claude.json: ~/.claude.json for the default account, CONF/.claude.json for another"""
    value = account.env_value(conf)
    return Path(value) / ".claude.json" if value else Path.home() / ".claude.json"


def settings_files(conf, folder):
    value = account.env_value(conf) or account.DEFAULT_DIR
    files = [Path(value) / "settings.json"]
    if folder:
        files += [Path(folder) / ".claude/settings.json", Path(folder) / ".claude/settings.local.json"]
    return files


def approved(name, conf, folder, user):
    """Whether Claude Code would load the .mcp.json server name without asking (its approval, wherever it is)"""
    places = [read_json(f) for f in settings_files(conf, folder)]
    places.append((user.get("projects") or {}).get(folder) or {})
    if any(name in (p.get("disabledMcpjsonServers") or []) for p in places):
        return False
    return any(p.get("enableAllProjectMcpServers") is True or name in (p.get("enabledMcpjsonServers") or [])
               for p in places)


def found(conf, folder):
    """{name: {scope, config, default}} as Claude Code finds them in folder (a later scope over an earlier one)"""
    user = read_json(user_file(conf))
    out = {}
    for name, cfg in (user.get("mcpServers") or {}).items():
        out[name] = {"scope": "user", "config": cfg, "default": True}
    if folder:
        for name, cfg in (read_json(Path(folder) / ".mcp.json").get("mcpServers") or {}).items():
            out[name] = {"scope": "project", "config": cfg, "default": approved(name, conf, folder, user)}
        for name, cfg in (((user.get("projects") or {}).get(folder) or {}).get("mcpServers") or {}).items():
            out[name] = {"scope": "local", "config": cfg, "default": True}
    out.pop(OWN, None)
    return {k: v for k, v in out.items() if isinstance(v["config"], dict)}


def listing(lst, conf, folder):
    """The rows the window and `tasks mcp` show: [{name, scope, on, chosen}], the connectors first"""
    picked = choices(lst)
    rows = [{"name": CLAUDEAI, "scope": "claude.ai", "on": connectors.on(lst), "chosen": connectors.on(lst)}]
    for name, s in sorted(found(conf, folder).items()):
        rows.append({"name": name, "scope": s["scope"], "on": picked.get(name, s["default"]), "chosen": name in picked})
    # A choice for a server this account or folder doesn't have (another computer's, one removed): kept, shown off
    for name in sorted(set(picked) - {r["name"] for r in rows}):
        rows.append({"name": name, "scope": "missing", "on": False, "chosen": True})
    return rows


def servers(lst, conf, folder):
    """For a session: None for Claude Code's own (no choice made), else {name: config} of the servers that are on,
    to give with --strict-mcp-config"""
    picked = choices(lst)
    if not picked:
        return None
    return {name: s["config"] for name, s in found(conf, folder).items() if picked.get(name, s["default"])}


def nightdrive_off(lst):
    return choices(lst).get(NIGHTDRIVE) is False


def note(lst):
    """What a session's prompt says when Nightdrive's own tools are left out"""
    return NO_NIGHTDRIVE if nightdrive_off(lst) else ""


def state(lst):
    """Everything picked, as one JSON string (put takes it back): the undo of the PM's tool"""
    out = dict(choices(lst))
    if connectors.on(lst):
        out[CLAUDEAI] = True
    return json.dumps(out, sort_keys=True, separators=(",", ":"))


@store.locked()
def put(lst, value):
    """The project's choices set to value ({name: bool}, or its JSON): {} is Claude Code's own again"""
    if isinstance(value, str):
        try:
            value = json.loads(value or "{}")
        except ValueError:
            raise ValueError(f"Not a JSON object of server names: {value!r}")
    if not isinstance(value, dict) or not all(isinstance(v, bool) for v in value.values()):
        raise ValueError("The choices are a JSON object {name: true|false}.")
    value = dict(value)
    connectors.set_on(lst, value.pop(CLAUDEAI, False) is True)
    value.pop(OWN, None)
    every_ = every()
    if value:
        every_[lst["id"]] = value
    else:
        every_.pop(lst["id"], None)
    store.write(SETTINGS, json.dumps(every_, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def set_on(lst, names, on, conf, folder):
    """Turns the servers named on or off. The first choice in a project pins the rest as they were, so turning one
    off doesn't turn an unapproved .mcp.json server on, nor the other way round"""
    known = {r["name"]: r for r in listing(lst, conf, folder)}
    for name in names:
        if name == OWN:
            raise ValueError("Tasks' own server (tasks) is always there.")
        if name not in known:
            raise ValueError(f"No MCP server named {name!r} here: {', '.join(known) or 'none'}.")
    with store.locked():
        picked = choices(lst)
        if not picked:
            picked = {n: r["on"] for n, r in known.items() if r["scope"] in SCOPES}
        picked[CLAUDEAI] = connectors.on(lst)
        for name in names:
            picked[name] = on
        put(lst, picked)


def env(lst, conf, folder):
    """A terminal session's (terminal-or-claude): the connectors' variable, and the servers as one --mcp-config"""
    out = dict(connectors.env(lst))
    picked = servers(lst, conf, folder)
    out[VAR] = None if picked is None else str(given_file(lst, conf, picked))
    return out


def given_file(lst, conf, picked):
    """The servers as a file for --mcp-config, not the JSON on its command line: their env and headers hold tokens,
    which ps shows anyone for as long as the session runs (#4707). Kept, as Claude Code reads it whenever the terminal
    gets to start it; written again each time, so it is never older than the project's choice"""
    # One a project and account: what the servers are depends on both, and two terminals may start at once
    acct = hashlib.sha256(str(account.env_value(conf) or "").encode()).hexdigest()[:8]
    return private.write(private.folder(GIVEN) / f"{os.path.basename(str(lst['id']))}-{acct}.json",
                         json.dumps({"mcpServers": picked}, ensure_ascii=False))

