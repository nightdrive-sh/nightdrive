"""The signal bus as the crash test reads it: its socket, not the command line, so a look costs milliseconds."""
import json
import os
import socket
import subprocess

# Without XDG_RUNTIME_DIR a path that is never there, not one relative to the current folder: that could be a real bus's
SOCK = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/nonexistent", "nightdrive", "signals.sock")


def ask(op, **more):
    """The bus's answer to one command, {} while it is down."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(3)
            s.connect(SOCK)
            s.sendall(json.dumps({"op": op, **more}).encode() + b"\n")
            return json.loads(s.makefile("rb").readline() or b"{}")
    except (OSError, ValueError):
        return {}


def states():
    """{(topic, key): data} of every state the bus holds."""
    return {(s["t"], s.get("key", "")): s["data"] for s in ask("state").get("signals", [])}


def came(topics, since):
    """Whether a signal of one of the topics was sent after `since` (epoch seconds)."""
    return any(s["t"] in topics and s["ts"] >= since for s in ask("recent", n=200, patterns=list(topics)).get("signals", []))


def clients():
    """How many programs are connected to the bus: the bar, the sensors, Companion."""
    out = subprocess.run(["ss", "-xH", "state", "connected"], capture_output=True, text=True).stdout
    return sum(SOCK in line for line in out.splitlines())
