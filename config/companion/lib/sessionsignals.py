"""A session's change heard on the signal bus (session.status: the bar's look, every few seconds), so that the snapshot
on the Hub (snapshot.py) has it within seconds with no page open: a lid close leaves no time to write one (#6081).
Looking oftener would cost ~0.3 s of CPU each time; this costs a look only when something changed. With no bus the look
once a minute (state.py) remains.
"""
import json
import os
import socket
import sys
import threading
import time

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), "../../signals"))
import wire  # noqa: E402

TOPIC = "session.status"    # passes for a new session and an ended one too
RETRY = 30                  # seconds between tries to reach a bus that isn't there


def start(changed):
    """changed(): called at each change, in a thread of its own"""
    threading.Thread(target=_follow, args=(changed,), daemon=True, name="session-signals").start()


def _follow(changed):
    while True:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.connect(wire.stream_path())
                with s.makefile("rwb") as f:
                    f.write(json.dumps({"op": "watch", "patterns": [TOPIC]}).encode() + b"\n")
                    f.flush()
                    for line in f:
                        if line.strip():
                            changed()
        except (OSError, ValueError):
            pass
        time.sleep(RETRY)
