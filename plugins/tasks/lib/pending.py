#!/usr/bin/env python3
"""What was sent to a session and isn't in its conversation yet (#3926): the window shows it in the thread at once,
faint, until the session has taken it. Read from runs.py's files, so a message from anywhere shows alike (the
window, `tasks say`, tasks_message, tasks_pm_message):
- queued   waits in SID.queue for the next turn (a turn was running): shown with "Queued" until that turn begins
- sent     the running turn's prompt before Claude Code has it in its conversation (taken(): its transcript
           shows it, or Claude has answered since its init line), so it never vanishes in between (#4132); and what
           was given to the running turn that Claude hasn't read in yet (SID.sent, #4308): it reads it at its next
           step, and the transcript then has it where it was read, among the turn's lines, not at the end
- failed   the last turn's prompt when that turn ended (error, a Stop, its turn.py gone without an end, #4704)
           before it began: it never got there, and the window offers Retry. Not once the conversation has gone on since (in a terminal): that is older news
Each is {role: user, kind: text, text, pending, at}, after the conversation's own lines; a queued or failed one the
thread shows cut has all its words as whole, for ↑ and Retry (#6111). What the window sends
shows before the command returns too: that one is the window's own (the kit's ClaudeOutbox.qml)."""

import json
import os

import message_queue
import runs
import sent

TURN = b'{"type": "nightdrive_turn"'     # turn.py's line (json.dumps' separators), searched for from the end


def last_turn(sid):
    """The events of the session's last turn, its nightdrive_turn line first; [] before one. Only that turn's are
    parsed: the file holds every turn's stream, and the window reads this every few seconds"""
    raw = _from_last_turn(runs.files(sid)["events"])
    if not raw:
        return []
    out = []
    for line in raw.decode("utf-8", "replace").split("\n"):    # not splitlines: message_queue
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def _from_last_turn(path):
    """The file's bytes from its last nightdrive_turn line on, b"" without one. Read back from the end a block at a
    time, as runs.last_end: read whole every few seconds, a long session's events file was megabytes each time (#4709)"""
    try:
        f = open(path, "rb")
    except OSError:
        return b""
    with f:
        pos, tail = f.seek(0, os.SEEK_END), b""
        while pos > 0:
            step = min(runs.BLOCK, pos)
            pos -= step
            f.seek(pos)
            tail = f.read(step) + tail      # whole from pos on: a mark cut by the block's edge is found too
            at = tail.rfind(TURN, 0, step + len(TURN))      # the new block, and a mark it began
            if at >= 0:
                return tail[at:]
    return b""


def queued(sid):
    return [t.strip() for t in message_queue.texts(runs.files(sid)["queue"])]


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
    # A replay of a message (--replay-user-messages, turn.argv) is Claude Code reading it in, not saying anything
    return init >= 0 and any(e.get("type") != "system" and not e.get("isReplay") for e in events[init + 1:])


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
    parts = work.reader().said_lines(text, whole=True)
    if not parts:
        return []
    line = parts[-1]
    # The transcript may be a moment ahead of the stream: what it shows last isn't shown twice
    mine = [l for l in said if l.get("role") == "user" and l.get("kind") == "text"]
    if mine and mine[-1].get("text") == line["text"]:
        return []
    end = next((e for e in events if e.get("type") == "nightdrive_end"), None)
    if end is None and not runs.running(sid):
        # Its turn.py gone without an end (a power cut, a crash): failed, with Retry, unless Claude took it (#4704)
        end = runs.outcome(sid, False) or None
        end = end if end and end.get("message") == runs.INTERRUPTED and end.get("at") == head.get("at") else None
        if end is None:
            return []
    if end is None:
        state = "sent"
    else:
        state = "failed" if end.get("status") in ("error", "cancelled") and changed_at(path) <= end.get("at", 0) else ""
    if not state:      # ended well without an init line (a fake Claude, an old turn): nothing is known to be lost
        return []
    import remote_files     # here: it brings the ssh side, which a run here doesn't need
    if state == "failed" and not remote_files.sent_here(sid, text):
        return []           # the host's own words, not the user's to send again (#4702)
    out = [dict(p, pending=state, at=head.get("at", 0)) for p in parts]
    if state == "failed" and end.get("message"):
        out[-1]["error"] = end["message"]
    return out


def sent_lines(sid, said):
    """What the running turn was given and Claude hasn't read in (SID.sent) as pending sent lines. The transcript may
    be a moment ahead of turn.py's file: one it already shows last isn't shown twice"""
    texts = sent.texts(runs.files(sid)["sent"])
    if not texts:
        return []
    import work
    at = changed_at(runs.files(sid)["sent"])
    out = [dict(p, pending="sent", at=at) for t in texts for p in work.reader().said_lines(t)]
    mine = [l.get("text") for l in said if l.get("role") == "user" and l.get("kind") == "text"]
    while out and mine and mine[-1] == out[0]["text"]:
        out.pop(0)
        mine.pop()
    return out


def lines(sid, said, path=""):
    """said (the conversation, oldest first) with what is on its way to the session after it; path: its transcript"""
    if not sid:
        return said
    out = list(said)
    out += turn_lines(sid, said, path)
    import work
    out += sent_lines(sid, said)
    # A turn that takes what is written at once has it from the queue within turn.POLL: sent already, not queued
    state = "sent" if runs.taking(sid) else "queued"
    out += [dict(p, pending=state) for t in queued(sid) for p in work.reader().said_lines(t, whole=True)]
    return out


def plain(line):
    """A thread's line as `tasks thread` and `tasks pm show` print it: yours after "> ", on its way marked so"""
    if line.get("kind") == "added":      # the tasks its session added (added_card.py, #4481): each on a line
        tasks = line["from"].get("tasks") or []      # an app's things (#5469) are named in its words already
        return "[" + line["text"] + "]" + "".join(f"\n  #{t.get('number')} {t.get('title')}"
                                                 for t in tasks if len(tasks) > 1)
    mark = f"[{line['pending']}] " if line.get("pending") else ""
    who = line.get("from")
    # Another session's message: who sent it, as the thread's heading says (#3938). A run's first prompt (#5383) is
    # printed whole, as yours
    if who and who.get("kind") != "prompt":
        mark += "[from " + (f"#{who['task']}" if who.get("task") else f"{who['project']} PM" if who.get("project")
                            else who.get("name") or "another session") + "] "
    return ("> " if line["role"] == "user" else "") + mark + line["text"]
