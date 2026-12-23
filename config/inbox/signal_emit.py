"""Inbox on the signal bus (docs/signals.md, config/signals/inbox.json, Dashboard #3771): inbox.new, inbox.updated,
inbox.read and inbox.archived from cli.py, which the window, the top bar and Claude's inbox tools all run.

The data is the message's id, title, sender and task, never its body or files: a rule tells it apart by those.
Sending never waits: one datagram to the bus's emit socket, and with no bus nothing is sent and nothing fails.
"""

import os
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../signals"))
import signal_send  # noqa: E402

SRC = "inbox"
TITLE_MAX = 200   # cli.TITLE_MAX: a title is never longer, kept here so a signal can't grow past it either


def send(topic, data, key=None):
    """One event to the bus; False when it isn't running"""
    return signal_send.send(SRC, topic, data, key)


def data_of(msg, label):
    """{id, title, from, task}: from is the sender as the window names it (sender.label), task its Dashboard number
    or null"""
    return {"id": msg["id"], "title": (msg.get("title") or "")[:TITLE_MAX], "from": label(msg.get("from") or {}),
            "task": msg.get("task")}


def message(topic, msg, label):
    """One message's event; its id is the key, so a rule can follow one message"""
    return send(topic, data_of(msg, label), key=msg["id"])
