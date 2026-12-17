#!/usr/bin/python3 -I
"""Ferry on the signal bus (docs/signals.md, ../signals.json, Dashboard #3771): ferry.received and ferry.sent.

Ferry's hook (../hook) runs this on "changed": the box changed or a send went. Ferry's hook says no more than that, so
this reads `ferry list --json` and compares it with what it saw last time ($XDG_RUNTIME_DIR/nightdrive/ferry-seen.json):
- an item in the box it hasn't seen, sent to this computer, is ferry.received;
- `sent`, the last send (Ferry keeps it a few seconds), newer than the one it saw, is ferry.sent.
A text's words never go in a signal: a received text is {kind: text, name: ""}, and a send's kind and name come from
the fields Ferry gives for it (kind, name, count; a Ferry before them leaves kind "", never its `what`, which has a
text's first words). The first run after login has no memory yet: it takes only what came in the last FRESH seconds.

  ferry_signals.py            once, from the hook
  FERRY=PATH                  the ferry command (a test's fake)
"""
import fcntl
import json
import os
import socket
import subprocess
import sys
import time
import uuid

SRC = "ferry"
FERRY = os.environ.get("FERRY") or os.path.expanduser("~/.local/bin/ferry")
FRESH = 15          # seconds: on the first run, an item this new is taken as just received
LIST_TIMEOUT = 10   # seconds `ferry list` may take (it asks Tailscale)
NAME_MAX = 255


def runtime():
    """$XDG_RUNTIME_DIR/nightdrive, or None without it: a test's bare environment must not reach the user's bus"""
    base = os.environ.get("XDG_RUNTIME_DIR")
    return os.path.join(base, "nightdrive") if base else None


def send(topic, data):
    """One event to the bus; False when it isn't running. Never waits."""
    msg = {"v": 1, "t": topic, "kind": "event", "id": uuid.uuid4().hex[:8], "ts": time.time(), "src": SRC,
           "data": data}
    base = runtime()
    if base is None:
        return False
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    s.setblocking(False)
    try:
        s.sendto(json.dumps(msg, ensure_ascii=False).encode(errors="replace"), os.path.join(base, "emit.sock"))
        return True
    except OSError:
        return False
    finally:
        s.close()


def received(item):
    text = item.get("kind") == "text"
    # Ferry's items are text or file; a picture is a file whose MIME type is image/… (its docs/protocol.md)
    kind = item.get("kind") or ""
    if kind == "file" and str(item.get("type") or "").startswith("image/"):
        kind = "image"
    return {"kind": kind, "name": "" if text else str(item.get("name") or "")[:NAME_MAX],
            "device": item.get("from") or "", "path": "" if text else item.get("path") or ""}


def sent(last):
    return {"kind": last.get("kind") or "", "name": str(last.get("name") or "")[:NAME_MAX],
            "count": last.get("count") or 0, "device": last.get("to") or "", "waiting": bool(last.get("waiting"))}


def diff(listing, seen, now=None):
    """([(topic, data)], what to remember) from `ferry list --json` and the memory before (None: none yet)"""
    now = time.time() if now is None else now
    items = [i for i in listing.get("items") or [] if isinstance(i, dict) and i.get("id")]
    last = listing.get("sent") or {}
    events = []
    old = set(seen["items"]) if seen else None
    for it in items:
        new = it["id"] not in old if old is not None else now - (it.get("time") or 0) < FRESH
        if new and it.get("to") == "computer":
            events.append(("ferry.received", received(it)))
    when = last.get("time") or 0
    if when > (seen or {}).get("sent", 0) and not last.get("error") and last.get("to"):
        events.append(("ferry.sent", sent(last)))
    return events, {"items": [i["id"] for i in items], "sent": max(when, (seen or {}).get("sent", 0))}


def listing():
    out = subprocess.run([FERRY, "list", "--json"], capture_output=True, text=True, timeout=LIST_TIMEOUT,
                         stdin=subprocess.DEVNULL)
    return json.loads(out.stdout) if out.returncode == 0 else None


def main():
    base = runtime()
    if base is None:
        return 0
    os.makedirs(base, mode=0o700, exist_ok=True)
    path = os.path.join(base, "ferry-seen.json")
    # One at a time: a burst of changes runs the hook several times, and each must see what the one before saw
    with open(path + ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            now = listing()
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return 0
        if not isinstance(now, dict):
            return 0
        try:
            with open(path) as f:
                seen = json.load(f)
        except (OSError, ValueError):
            seen = None
        events, keep = diff(now, seen)
        with open(path + ".tmp", "w") as f:
            json.dump(keep, f)
        os.replace(path + ".tmp", path)
    for topic, data in events:
        send(topic, data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
