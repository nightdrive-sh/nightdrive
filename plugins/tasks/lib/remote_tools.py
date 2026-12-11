#!/usr/bin/env python3
"""Nightdrive's tools for a run on another computer (#4204, part of #4186): `remote_tools.py SID`, the MCP server
turn.py gives Claude Code there as "nightdrive", so its tools have the names they have here (mcp__nightdrive__…).

The host has no Nightdrive and no tasks, so nothing is done there. The tools are the ones Tasks' computer offers
(remote_calls.TOOLS, as its Access lets them: remote.launch brings their list, SID.tools.json), and a call is a line
in SID.calls.jsonl, which remote_agent's serve sends to the mirror. The mirror makes the same call to Nightdrive's
own MCP server there, as this session (its task, its project, its name), and its answer comes back as
SID.results/ID.json, which this server hands Claude. Files a call names (inbox_post's attachments) are the host's:
they go along in the call, read here, as the computer that applies it can't reach them.

While the link is down the call waits (WAIT); past that Claude is told it is kept and applied once the link is back,
which the mirror does, from the place it kept.

Standard library and Python 3.9 only, as turn.py: a host has nothing of Nightdrive installed.
"""

import base64
import fcntl
import json
import os
import sys
import time
import uuid
from pathlib import Path

import private

RUNS = Path(os.environ.get("NIGHTDRIVE_RUNS") or "")
PROTOCOL = "2025-06-18"
POLL = 0.2              # s
# s: how long a call waits for the mirror's answer. A call may wait on the user there (a card to allow it), and a
# turn's MCP_TOOL_TIMEOUT is an hour (turn.ASK_MS); a link down this long is told to Claude instead
WAIT = float(os.environ.get("NIGHTDRIVE_REMOTE_WAIT") or 900)
FILE_MAX = 25 * 1024 * 1024         # inbox's own limit for one file
FILES_MAX = 20 * 1024 * 1024        # all of a call's files: they travel in one line over ssh
FILE_ARGS = ("attachments",)        # arguments that name files of this host


def files(sid):
    return {"tools": RUNS / f"{sid}.tools.json", "calls": RUNS / f"{sid}.calls.jsonl",
            "lock": RUNS / f"{sid}.calls.lock", "results": RUNS / f"{sid}.results"}


def tools(sid):
    try:
        got = json.loads(files(sid)["tools"].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [t for t in got if isinstance(t, dict) and t.get("name")] if isinstance(got, list) else []


def text_result(text, error=False):
    return {"content": [{"type": "text", "text": text}], "isError": error}


def carry_files(arguments):
    """The files a call names, read here: (arguments with their names only, [{name, data}]), or ValueError"""
    out, carried, total = dict(arguments), [], 0
    for key in FILE_ARGS:
        paths = arguments.get(key)
        if not isinstance(paths, list):
            continue
        names = []
        for p in paths:
            full = Path(os.path.expanduser(str(p)))
            full = full if full.is_absolute() else Path.cwd() / full
            if not full.is_file():
                raise ValueError(f"No such file on this computer: {full}")
            size = full.stat().st_size
            total += size
            if size > FILE_MAX:
                raise ValueError(f"{full.name} is over {FILE_MAX >> 20} MB")
            if total > FILES_MAX:
                raise ValueError(f"The files together are over {FILES_MAX >> 20} MB: send fewer or smaller ones")
            carried.append({"name": full.name, "data": base64.b64encode(full.read_bytes()).decode("ascii")})
            names.append(full.name)
        out[key] = names
    return out, carried


def call(sid, name, arguments):
    """The call written for the mirror, and its answer waited for"""
    if name not in {t["name"] for t in tools(sid)}:
        return text_result(f"Unknown tool: {name}", True)
    try:
        arguments, carried = carry_files(arguments)
    except (OSError, ValueError) as e:
        return text_result(str(e), True)
    cid = uuid.uuid4().hex
    f = files(sid)
    # ASCII: a lone surrogate (JSON may carry one, "\ud800") can't be written as UTF-8, and the server died of it
    line = json.dumps({"id": cid, "name": name, "arguments": arguments, "files": carried,
                       "at": int(time.time())}) + "\n"
    answer = f["results"] / f"{cid}.json"
    waiting = f["results"] / f"{cid}.wait"      # remote_agent writes an answer only for a call that waits for it
    # Before the call is written, not after (#4709): an answer that came in between was dropped as no one's
    waiting.touch()
    try:
        with open(f["lock"], "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)     # one line at a time, as Claude may call while another call waits
            with open(f["calls"], "a", encoding="utf-8") as out:
                out.write(line)
        return wait(answer)
    finally:
        waiting.unlink(missing_ok=True)


def wait(answer):
    end = time.time() + WAIT
    while time.time() < end:
        try:
            got = json.loads(answer.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            time.sleep(POLL)
            continue
        answer.unlink()
        return got if isinstance(got, dict) and "content" in got else text_result(str(got))
    return text_result("Tasks' computer hasn't answered (the link to it is down, or it sleeps): the call is kept and "
                       "is made there once it is back. Don't make it again.")


def handle(sid, msg):
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None                                     # a notification
    if method == "initialize":
        asked = (msg.get("params") or {}).get("protocolVersion")
        result = {"protocolVersion": asked if isinstance(asked, str) else PROTOCOL,
                  "capabilities": {"tools": {"listChanged": False}},
                  "serverInfo": {"name": "nightdrive", "title": "Nightdrive (Tasks' computer)", "version": "remote"},
                  "instructions": "Nightdrive's tools for this session, made on the computer Nightdrive Tasks runs "
                                  "on: the task's done, its waiting and note, Inbox, the project manager, "
                                  "the project's actions, "
                                  "the mails the user gave it, and a web page in the user's browser."}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": tools(sid)}
    elif method == "tools/call":
        p = msg.get("params") or {}
        args = p.get("arguments") if isinstance(p.get("arguments"), dict) else {}
        result = call(sid, str(p.get("name") or ""), args)
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main(sid):
    private.umask()             # the calls carry what Claude sends, files too: its user's alone (#4707)
    private.folder(files(sid)["results"])
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if not isinstance(msg, dict):
            continue
        out = handle(sid, msg)
        if out is not None:
            sys.stdout.write(json.dumps(out) + "\n")     # ASCII, as the call's line: a lone surrogate is no error
            sys.stdout.flush()


if __name__ == "__main__":
    main(sys.argv[1])
