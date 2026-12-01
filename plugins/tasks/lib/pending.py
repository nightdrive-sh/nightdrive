#!/usr/bin/env python3
"""What was sent to a session and isn't in its conversation yet (#3926): the window shows it in the thread at once,
faint, until the session has taken it. Read from runs.py's files, so a message from anywhere shows alike (the
window, `tasks say`, tasks_message, tasks_pm_message):
- queued   waits in SID.queue for the next turn (a turn was running): shown with "Queued" until that turn begins
- sent     the running turn's prompt before Claude Code has it in its conversation (taken(): its transcript
           shows it, or Claude has answered since its init line), so it never vanishes in between (#4132)
- failed   the last turn's prompt when that turn ended (error, or a Stop) before it began: it never got there, and
           the window offers Retry. Not once the conversation has gone on since (in a terminal): that is older news
Each is {role: user, kind: text, text, pending, at}, after the conversation's own lines. What the window sends
shows before the command returns too: that one is the window's own (the kit's ClaudeOutbox.qml)."""

import json
import os

import runs

TURN = b'{"type": "nightdrive_turn"'     # turn.py's line (json.dumps' separators), searched for from the end


def last_turn(sid):
    """The events of the session's last turn, its nightdrive_turn line first; [] before one. Only that turn's are
    parsed: the file holds every turn's stream, and the window reads this every few seconds"""
    try:
        raw = runs.files(sid)["events"].read_bytes()
    except OSError:
        return []
    at = raw.rfind(TURN)
    if at < 0:
        return []
    out = []
    for line in raw[at:].decode("utf-8", "replace").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def queued(sid):
    try:
        lines = runs.files(sid)["queue"].read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            text = json.loads(line)
        except ValueError:
            continue
        if isinstance(text, str) and text.strip():
            out.append(text.strip())
    return out


def changed_at(path):
    try:
        return int(os.stat(path).st_mtime * 1000) if path else 0
    except OSError:
        return 0


def taken(events):
    """Whether Claude Code has the turn's prompt in its conversation, as far as the stream tells. Its init line
    alone doesn't say so: it comes 40-100 ms before the transcript has the prompt, longer with a UserPromptSubmit
    hook, and a thread read in that gap showed the message gone and then back (#4132). So after init it stays
    until the transcript has it (turn_lines' check) or Claude has said something since (an answer, a tool's result,
    the end), by which time the transcript has long had it"""
    init = next((i for i, e in enumerate(events) if e.get("type") == "system" and e.get("subtype") == "init"), -1)
    return init >= 0 and any(e.get("type") != "system" for e in events[init + 1:])


def turn_lines(sid, said, path=""):
    """The last turn's prompt as pending lines, or [] when the session took it (or there is none). path: the
    session's transcript"""
    events = last_turn(sid)
    if not events:
        return []
    head = events[0]
    text = str(head.get("prompt") or "").strip()
    if not text or taken(events):
        return []
    # Read as the transcript reads it: another session's message without the line before it, marked "from" (#3938),
    # and what waited joined into one prompt as its own lines (#3993)
    import work
    parts = work.reader().said_lines(text)
    if not parts:
        return []
    line = parts[-1]
    # The transcript may be a moment ahead of the stream: what it shows last isn't shown twice
    mine = [l for l in said if l.get("role") == "user" and l.get("kind") == "text"]
    if mine and mine[-1].get("text") == line["text"]:
        return []
    end = next((e for e in events if e.get("type") == "nightdrive_end"), None)
    if end is None:
        state = "sent" if runs.running(sid) else ""
    else:
        state = "failed" if end.get("status") in ("error", "cancelled") and changed_at(path) <= end.get("at", 0) else ""
    if not state:      # ended well without an init line (a fake Claude, an old turn): nothing is known to be lost
        return []
    out = [dict(p, pending=state, at=head.get("at", 0)) for p in parts]
    if state == "failed" and end.get("message"):
        out[-1]["error"] = end["message"]
    return out


def lines(sid, said, path=""):
    """said (the conversation, oldest first) with what is on its way to the session after it; path: its transcript"""
    if not sid:
        return said
    out = list(said)
    out += turn_lines(sid, said, path)
    import work
    out += [dict(p, pending="queued") for t in queued(sid) for p in work.reader().said_lines(t)]
    return out


def plain(line):
    """A thread's line as `tasks thread` and `tasks pm show` print it: yours after "> ", on its way marked so"""
    mark = f"[{line['pending']}] " if line.get("pending") else ""
    who = line.get("from")
    if who:      # another session's message: who sent it, as the thread's heading says (#3938)
        mark += "[from " + (f"#{who['task']}" if who.get("task") else f"{who['project']} PM" if who.get("project")
                            else who.get("name") or "another session") + "] "
    return ("> " if line["role"] == "user" else "") + mark + line["text"]
