"""Tasks on the signal bus (docs/signals.md, signals.json, Dashboard #3770): task.added, task.done, task.snoozed and
task.trashed from cli.py's changes (the window and Claude's tools both run it), task.due from the minute timer.

Sending never waits: one datagram to the bus's emit socket, and with no bus nothing is sent and nothing fails, so a
change never depends on the bus. Kept to the standard library: Tasks works without the rest of Nightdrive.
"""

import json
import os
import socket
import time
import uuid

SRC = "tasks"
FIELD_MAX = 300   # characters of a title in a signal: a fact, not the whole note


def socket_path():
    """The bus's emit socket, or None without XDG_RUNTIME_DIR: the session and its units always have it, a test's bare
    environment doesn't, and must not reach the user's bus through /run/user/UID"""
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive", "emit.sock") if base else None


def by():
    """Who made the change: Claude's tools run the command with NIGHTDRIVE_MCP set (config/mcp), else the user"""
    return "claude" if os.environ.get("NIGHTDRIVE_MCP") else "user"


def send(topic, data, key=None):
    """One event to the bus; False when it isn't running"""
    msg = {"v": 1, "t": topic, "kind": "event", "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC,
           "data": data, **({"key": key} if key else {})}
    path = socket_path()
    if path is None:
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(), path)
        return True
    except OSError:
        return False
    finally:
        s.close()


def data_of(r, who=None):
    """A task's signal data from its row (cli.row): {id, title, list, due, by}"""
    d = {"id": r["id"], "title": (r["title"] or "")[:FIELD_MAX], "list": r["list"], "due": r["due"] or ""}
    if who:
        d["by"] = who
    return d


def change(topic, r):
    """A change made through cli.py; the id is the key, so a rule can follow one task"""
    return send(topic, data_of(r, by()), key=r["id"])


def due(r):
    """A task whose time has come (due.check), once per due time as its notification"""
    return send("task.due", data_of(r), key=r["id"])
