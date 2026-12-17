"""The confirmation card on the phone while you are away (#3184, #4398): confirm.py offers each card to Companion's
server (config/companion/lib/cards.py) through its socket in the runtime folder, and asks it for the answer as it asks
the desktop's card. Companion takes it only while you are away from the computer (locked, idle, or as you said on the
page) and a phone can see it (a page open, or the app's notifications): then the card is on the phone, and on the
screen too unless it is locked, and the first answer counts.

There is no request here, nor on that socket, that allows: Companion's answer is what the phone said, and the phone's
Allow reaches it only through tailscaled, from this user's own Tailscale login (config/companion/lib/access.py). A
process of yours could pose as Companion's server, as it could pose as Quickshell's card: that is the same boundary
the card has always had (Ask Claude's Claude runs no commands of its own; docs/claude.md).

    offer(request)  → {"id", "desk": bool} when Companion took it (desk: show it on the screen too), else None
    answer(id)      → "pending" | "allow" | "rest" | "deny" | "timeout" | "gone"; None when Companion can't be asked
    withdraw(id)    the card is answered elsewhere, or no longer waited for: it goes from the phone
"""
import json
import os
import socket

TIMEOUT = 2          # seconds for one request: a local socket, so more is a server that hangs
LINE_MAX = 64 * 1024  # bytes of an answer: one short JSON line


def path():
    """The socket's path, through XDG_RUNTIME_DIR only: without it there is no Companion to find"""
    run = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(run, "nightdrive", "companion-card.sock") if run else None


def call(req):
    """One request, its answer as a dict; None when there is no Companion or it didn't answer"""
    where = path()
    if not where or not os.path.exists(where):
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(TIMEOUT)
            s.connect(where)
            s.sendall((json.dumps(req, ensure_ascii=True) + "\n").encode())
            with s.makefile("rb") as f:
                got = json.loads(f.readline(LINE_MAX) or b"null")
    except (OSError, ValueError):
        return None
    return got if isinstance(got, dict) else None


def offer(request):
    got = call({"op": "offer", "card": request})
    if got and got.get("id") == request.get("id"):
        return {"id": got["id"], "desk": got.get("desk") is not False}
    return None


def answer(cid):
    got = call({"op": "answer", "id": cid})
    said = got.get("answer") if got else None
    return said if said in ("pending", "allow", "rest", "deny", "timeout", "gone") else None


def withdraw(cid):
    call({"op": "withdraw", "id": cid})
