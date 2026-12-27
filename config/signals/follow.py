"""A program's ear on the signal bus for as long as it runs: watches some topics, and connects again by itself whenever the
bus was away (a restart, a crash, a login where the bus starts after the program).

The first try after a break comes soon, as the bus is back in a second or so, and what is sent before then isn't heard:
Companion waited 30 s each time, deaf (#6100). Only a bus that stays away is asked more and more seldom, to MAX_S.
"""
import json
import os
import socket
import sys
import time

sys.path.append(os.path.dirname(os.path.realpath(__file__)))   # last: none of its names hide the caller's
import wire  # noqa: E402  the bus's path, with no /run/user fallback: #3816

FIRST_S = 0.5       # s before the first try after a break; each one that fails doubles it
MAX_S = 5           # s between tries at most


def follow(patterns, up, heard, down=lambda: None):
    """Never returns. up(): connected, now or again, so what came meanwhile may have been missed; heard(): a signal of
    the patterns; down(): no bus, or it went away."""
    wait = FIRST_S
    while True:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.connect(wire.stream_path())
                with s.makefile("rwb") as f:
                    f.write(json.dumps({"op": "watch", "patterns": patterns}).encode() + b"\n")
                    f.flush()
                    wait = FIRST_S
                    up()
                    for line in f:
                        if line.strip():
                            heard()
        except (OSError, ValueError):
            pass
        down()
        time.sleep(wait)
        wait = min(wait * 2, MAX_S)
