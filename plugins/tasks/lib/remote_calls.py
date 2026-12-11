#!/usr/bin/env python3
"""Nightdrive's tools for a run on another computer, this computer's side (#4204, remote_tools.py is the host's).

- tools(): what the host's server offers: these tools as Nightdrive's own MCP server here lists them, so its Access
  (Settings › Claude › Access) holds there too; remote.launch sends the list with each launch.
- apply(sid, call): a call the host wrote, made here as that session would make it: Nightdrive's MCP server run with
  the session's id, its task or project and its name (handoff.caller, inbox's sender), so a confirmation card, an
  undo, a notice and Needs you are the same as for a run here. The answer is the server's, as Claude reads it.

What the host names are its own: its files come in the call (remote_tools.carry_files) and are written to a folder
of their own here, and a button that opens a path or runs a command (its folder is the host's) isn't taken.
mail_draft's attachments travel as Inbox's do: it puts them in the draft at once, from the folder under /tmp it allows.
tasks_run (#4294) starts a run as a Do task would, in its project's folder (on its host, for one there): a `dir` it
gives is a folder on its own host, made HOST:PATH here, and a terminal (this desktop's) can't be asked for.
mail_thread (#4624) reads only the mails the user gave its task or project manager (given_mail.py): no other mail
leaves this computer, whatever Access lets Claude read here. Text and the attachments' names, not the files.
open_address (#4644) opens a page in the browser here; a localhost in it is the host's (remote_address.py).
A step's command (tasks_edit step_command, #4702) is the host's too: it is kept as `ssh -t HOST 'COMMAND'`, so the
step's Run and Copy run it there, not in a shell here.
A project's actions (#5024): it lists, sets and runs those that run on its own host, no others (action_cli.may).
"""

import base64
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import given_mail
import private
import remote_address
import runs

HERE = Path(__file__).resolve().parent
SERVER = HERE.parents[2] / "config/mcp/server.py"
# The tools a remote session gets: its own task's (done, waiting, a note, a step), others' to read, to write to and
# to start (a project manager there hands work on, #4294), Inbox, the project manager, and what it leaves the user
# when it finishes: a draft in Mail, a reminder (#4294); and a mail the user gave it (mail_refused, #4624), not the
# tools that find others; and a web page in the user's browser (#4644); and its project's actions, where New action…
# plans one there (#5024). Nothing else that acts on this desktop: tasks_run's terminal and a dir here aren't taken
# (run_args)
TOOLS = ("tasks_get", "tasks_list", "tasks_add", "tasks_edit", "tasks_done", "tasks_run", "tasks_message",
         "tasks_pm_message", "inbox_post", "inbox_update", "mail_draft", "mail_thread",
         "remind_add", "open_address", "tasks_actions", "tasks_action_set", "tasks_action_run")
FILE_ARGS = ("attachments",)
HOST_ACTIONS = ("open", "run")      # buttons whose path or folder would be the host's
LIST_TIMEOUT = 30       # s
# s: a call may wait for the user's card here (an ask once per project, a confirmation Access asks for)
CALL_TIMEOUT = 900
PROTOCOL = "2025-06-18"


def session_env(sid, spec=None):
    """The environment Nightdrive's server gets for this session: as Claude Code gives it to its servers here"""
    spec = spec if spec is not None else read_spec(sid)
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
    env.update(CLAUDE_CODE_SESSION_ID=sid, NIGHTDRIVE_SESSION_NAME=spec.get("name") or "",
               NIGHTDRIVE_SESSION_DIR=spec.get("dir") or "")
    # Never the user's (signal_emit.by), whatever started the mirror: what it writes gives nobody a mail (given_mail)
    for k in ("NIGHTDRIVE_TASK", "NIGHTDRIVE_PM", "NIGHTDRIVE_TASKS_BY", remote_address.ENV):
        env.pop(k, None)
    if spec.get("number"):
        env["NIGHTDRIVE_TASK"] = str(spec["number"])
    if spec.get("project"):
        env["NIGHTDRIVE_PM"] = spec["project"]
    conf = (spec.get("env") or {}).get("CLAUDE_CONFIG_DIR") or os.environ.get("CLAUDE_CONFIG_DIR")
    if conf:
        env["CLAUDE_CONFIG_DIR"] = conf
    return env


def read_spec(sid):
    try:
        return json.loads(runs.files(sid)["spec"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def rpc(messages, env, cwd, timeout):
    """Nightdrive's MCP server given these requests (initialize first): its answers by id. Its stdin stays open until
    the last answer: a server whose client is gone cancels the card it shows (server.listen), and tasks_pm_message
    asks once per project"""
    want = {m["id"] for m in messages if "id" in m}
    lines = "".join(json.dumps(m, ensure_ascii=False) + "\n" for m in
                    [{"jsonrpc": "2.0", "id": 0, "method": "initialize",
                      "params": {"protocolVersion": PROTOCOL, "clientInfo": {"name": "nightdrive-remote"}}},
                     {"jsonrpc": "2.0", "method": "notifications/initialized"}, *messages])
    p = subprocess.Popen([sys.executable, str(SERVER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env, cwd=cwd,
                         umask=private.user_umask())     # the mirror's own files are private, the user's aren't
    timer = threading.Timer(timeout, p.kill)
    timer.start()
    out = {}
    try:
        p.stdin.write(lines)
        p.stdin.flush()
        for line in p.stdout:
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if isinstance(m, dict) and "id" in m:
                out[m["id"]] = m
            if want <= set(out):
                break
    finally:
        timer.cancel()
        try:
            p.stdin.close()
        except OSError:
            pass
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
    if not want <= set(out) and p.returncode not in (0, None):
        raise subprocess.TimeoutExpired(SERVER.name, timeout)
    return out


def tools(host="", env=None):
    """TOOLS as this computer's server lists them, those Access leaves out left out too; [] when it can't be read"""
    try:
        got = rpc([{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}], env or dict(os.environ),
                  str(Path.home()), LIST_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return []
    listed = ((got.get(1) or {}).get("result") or {}).get("tools") or []
    out = []
    for t in listed:
        if not isinstance(t, dict) or t.get("name") not in TOOLS:
            continue
        if t["name"] == "mail_draft":
            t = dict(t, description=t.get("description", "") + (
                f" This session runs on {host or 'another computer'}: attachments are its files there, sent along "
                "(20 MB a call)."))
        if t["name"] == "mail_thread":
            t = dict(t, description=t.get("description", "") + (
                f" This session runs on {host or 'another computer'}: it reads only the mails the user gave it, by the "
                "id in the mail's line (thread:…, or what follows message), and their attachments can't be fetched. A "
                "task's run reads one too when its line is in the title or note you give the task, or in your message "
                "to it."))
        if t["name"] in ("inbox_post", "inbox_update"):
            t = dict(t, description=t.get("description", "") + (
                f" This session runs on {host or 'another computer'}: attachments are its files there, sent along; "
                "buttons that open a path or run a command can't be given from there."))
        if t["name"] == "open_address":
            t = dict(t, description=t.get("description", "") + (
                f" This session runs on {host or 'another computer'}, and the browser is on the user's: use this when "
                "they ask to see a site you made. http and https only (no mailto:). A localhost address is this "
                "computer's own, as you use it here: its port is brought to the user's computer over ssh, so a dev "
                "server needs no other address. A page that is only a file: "
                f"{remote_address.SERVE[0].lower()}{remote_address.SERVE[1:]}"))
        if t["name"] == "tasks_edit":
            t = dict(t, description=t.get("description", "") + (
                f" This session runs on {host or 'another computer'}: a step_command is a command there, as you would "
                f"run it in your shell; the user's Run and Copy give it as ssh -t {host or 'HOST'} '…'."))
        if t["name"] in ("tasks_actions", "tasks_action_set", "tasks_action_run"):
            t = dict(t, description=t.get("description", "") + (
                f" This session runs on {host or 'another computer'}: it has only the actions that run there, in a "
                "project whose folder is there. Such an action runs on this computer, over ssh, its command as you "
                "would run it in your shell; its log is on the user's computer, which you can't read (last.tail has "
                "a failure's last lines)."))
        if t["name"] == "tasks_run":
            t = dict(t, description=t.get("description", "") + (
                f" This session runs on {host or 'another computer'}: dir is a folder there (a full path or ~/…), "
                "and terminal can't be given from there."))
        out.append(t)
    return out


def error(text):
    return {"content": [{"type": "text", "text": text}], "isError": True}


def unpack(call, into):
    """The call's arguments with its files written into the folder `into` (their paths in place of the host's
    names); ValueError when a file named isn't in the call"""
    args = dict(call.get("arguments") or {})
    carried = list(call.get("files") or [])
    for key in FILE_ARGS:
        names = args.get(key)
        if not isinstance(names, list):
            continue
        paths = []
        for i, name in enumerate(names):
            got = carried.pop(0) if carried else None
            if not got or got.get("name") != name:
                raise ValueError(f"{name} didn't come with the call")
            safe = Path(str(name)).name.lstrip(".") or "file"
            d = into / str(i)
            d.mkdir()
            (d / safe).write_bytes(base64.b64decode(got.get("data") or ""))
            paths.append(str(d / safe))
        args[key] = paths
    return args


def on_host(command, host):
    """A command the host's session gave, as this computer runs it there (a terminal for its questions)"""
    return f"ssh -t {shlex.quote(host)} {shlex.quote(command)}"


def edit_args(args, host):
    """tasks_edit's arguments from a session on host: a step's command runs there; ValueError without the host"""
    command = args.get("step_command")
    if not isinstance(command, str) or not command.strip():
        return args
    if not host:
        raise ValueError("This session's host isn't known, so where step_command runs can't be told: leave it out.")
    return dict(args, step_command=on_host(command, host))


def run_args(args, host):
    """tasks_run's arguments from a session on host: its dir, a folder on host, as Tasks names it (HOST:PATH, the full
    path there); ValueError for a terminal, a dir on another computer, or one that isn't there"""
    if args.get("terminal"):
        raise ValueError("terminal opens a window on Tasks' computer, which a session on another computer can't ask "
                         "for: leave it out (the run works inside Tasks, in the bottom bar).")
    given = str(args.get("dir") or "").strip()
    if not given:
        return args
    import remote   # here, not at the top: remote imports this module
    named = remote.parse(given)
    if named and named[0] != host:
        raise ValueError(f"dir is a folder on {host or 'the host'}, not on {named[0]}.")
    path = named[1] if named else given
    if not (path.startswith("/") or path == "~" or path.startswith("~/")):
        raise ValueError(f"dir is a full path on {host or 'the host'} (/… or ~/…), not {given}.")
    if not host:
        raise ValueError("This session's host isn't known: start it without dir.")
    there = remote.check(remote.join(host, path))     # its full path there, or ValueError: no such folder
    return dict(args, dir=remote.join(host, there.get("dir") or path))


def mail_refused(sid, args):
    """Why the session can't read the mail it asks for, "" when the user gave it (given_mail.py)"""
    spec = read_spec(sid)
    if args.get("id") in given_mail.held(given_mail.holder(spec.get("number"), spec.get("project"))):
        return ""
    return ("A session on another computer reads only the mails the user gave it, and this isn't one of them. Use the "
            "id in the mail's line as it is. If you need another mail, ask the user to drag it from Mail into a "
            "message to you.")


def apply(sid, call, host=""):
    """The MCP result of the call made here as the session (never raises: a failure is an error result). A call is
    what the host wrote, any JSON: one that isn't as expected, a full /tmp, gets its error too (#4706)"""
    if not isinstance(call, dict) or not isinstance(call.get("arguments") or {}, dict):
        return error("A call is {name, arguments}, its arguments an object.")
    try:
        return _apply(sid, call, host)
    except Exception as e:  # noqa: BLE001 - the session waits for an answer, whatever went wrong
        return error(f"Nightdrive's tools on Tasks' computer failed: {type(e).__name__}: {e}")


def _apply(sid, call, host):
    name = call.get("name")
    if name not in TOOLS:
        return error(f"{name} isn't one of the tools a session on another computer has.")
    if name == "mail_thread":
        why = mail_refused(sid, call.get("arguments") or {})
        if why:
            return error(why)
    if name.startswith("tasks_action") and not host:     # action_cli.may couldn't tell what runs there
        return error("This session's host isn't known, so which actions run there can't be told.")
    env = {}
    if name == "open_address":
        if not host:
            return error("This session's host isn't known, so whose address it is can't be told.")
        try:
            remote_address.parse(str((call.get("arguments") or {}).get("url") or ""), host)
        except ValueError as e:
            return error(str(e))
        env = {remote_address.ENV: host}        # this tool's alone: what another starts must not be taken for the host's
    actions = (call.get("arguments") or {}).get("actions") or []
    if not isinstance(actions, list):
        return error("actions is a list of buttons.")
    for a in actions:
        if isinstance(a, dict) and a.get("kind") in HOST_ACTIONS:
            return error(f"The {a['kind']} button names {host or 'the host'}'s paths, which Tasks' computer can't "
                         "reach: leave it out (a url, task or session button works).")
    # Inbox and Mail take files from home or /tmp, not a hidden folder: a folder of their own under /tmp (not $TMPDIR,
    # which they may not take), removed after; both have copied them by then
    into = Path(tempfile.mkdtemp(prefix="nightdrive-remote-", dir="/tmp"))
    try:
        try:
            args = unpack(call, into)
            if name == "tasks_run":
                args = run_args(args, host)
            elif name == "tasks_edit":
                args = edit_args(args, host)
        except (OSError, ValueError) as e:
            return error(str(e))
        try:
            got = rpc([{"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                        "params": {"name": name, "arguments": args}}], {**session_env(sid), **env}, str(into),
                      CALL_TIMEOUT)
        except subprocess.TimeoutExpired:
            return error(f"{name} took over {CALL_TIMEOUT} s on Tasks' computer.")
        except (OSError, subprocess.SubprocessError) as e:
            return error(f"Nightdrive's tools on Tasks' computer: {e}")
        answer = got.get(1) or {}
        if "result" in answer:
            return answer["result"]
        return error(((answer.get("error") or {}).get("message")) or "Nightdrive's tools didn't answer.")
    finally:
        shutil.rmtree(into, ignore_errors=True)
