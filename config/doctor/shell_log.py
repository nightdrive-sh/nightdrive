#!/usr/bin/env python3
"""Quickshell's errors since its last (re)load, from `qs log`: `nightdrive doctor` and `nightdrive sandbox check` both
read them here.

  shell_log.py [--no-sound] < LOG    prints them, a line each

Only since the last (re)load, so an error that's fixed and reloaded no longer counts. A failed reload keeps the old
config running and logs ERROR lines; a QML runtime error is a WARN with its place, e.g. "@Osd.qml[13:-1]: …" (the other
WARNs are Qt's own noise: propertyCache, portal registration). --no-sound: the sandbox has no PipeWire by design, so
Quickshell's failure to connect to it at launch isn't a finding there.
"""
import re
import sys

COLOUR = re.compile(r"\x1b\[[0-9;]*m")
LOADED = re.compile(r"INFO: (Launching config|Reloading configuration)")
NO_SOUND = re.compile(r"ERROR quickshell\.service\.pipewire.*Failed to connect pipewire context")
PLACED = re.compile(r"@[^ ]+\.qml\[")


def problems(log, sound=True):
    """[(level, line)], level ERROR or WARN."""
    out = []
    for line in COLOUR.sub("", log).splitlines():
        text = line.strip()
        if LOADED.search(text):
            out = []
        elif text.startswith("ERROR"):
            if sound or not NO_SOUND.search(text):
                out.append(("ERROR", text))
        elif text.startswith("WARN") and PLACED.search(text):
            out.append(("WARN", text))
    return out


if __name__ == "__main__":
    for _, text in problems(sys.stdin.read(), sound="--no-sound" not in sys.argv[1:]):
        print(" " + text)
