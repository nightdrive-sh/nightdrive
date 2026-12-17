"""Inbox on the signal bus (docs/signals.md, config/signals/inbox.json, Dashboard #3771): inbox.new, inbox.updated,
inbox.read and inbox.archived from cli.py, which the window, the top bar and Claude's inbox tools all run.

The data is the message's id, title, sender and task, never its body or files: a rule tells it apart by those.
Sending never waits: one datagram to the bus's emit socket, and with no bus nothing is sent and nothing fails.
"""

import json
import os
import socket
import time
import uuid

SRC = "inbox"
TITLE_MAX = 200   # cli.TITLE_MAX: a title is never longer, kept here so a signal can't grow past it either


def socket_path():
    """The bus's emit socket, or None without XDG_RUNTIME_DIR: a test's bare environment must not reach the user's
    bus through /run/user/UID"""
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive", "emit.sock") if base else None


def send(topic, data, key=None):
    """One event to the bus; False when it isn't running"""
    path = socket_path()
    if path is None:
        return False
    msg = {"v": 1, "t": topic, "kind": "event", "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC,
           "data": data, **({"key": key} if key else {})}
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), path)
        return True
    except OSError:
        return False
    finally:
        s.close()


def data_of(msg, label):
    """{id, title, from, task}: from is the sender as the window names it (sender.label), task its Dashboard number
    or null"""
    return {"id": msg["id"], "title": (msg.get("title") or "")[:TITLE_MAX], "from": label(msg.get("from") or {}),
            "task": msg.get("task")}


def message(topic, msg, label):
    """One message's event; its id is the key, so a rule can follow one message"""
    return send(topic, data_of(msg, label), key=msg["id"])
