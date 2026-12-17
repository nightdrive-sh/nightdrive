#!/usr/bin/env python3
"""What an action (or a build) printed, read from its log for Tasks' result panel (#5050): its runner's own two lines at
the top left out (action_run.py, build_run.py write them), and what only a terminal draws, as colours and a progress
line written over itself."""

import os
import re

MAX = 200_000       # the end of a longer one is what the panel shows; the file has it all
LOOK = 4096         # how far past the runner's lines printed() looks
# A terminal's escapes: colours and moves (CSI), titles and links (OSC), the two-character ones
ESCAPES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[ -/]*[0-~])")
CONTROLS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def head(title, command):
    return f"# {title}\n$ {command}\n"


def output(said, command):
    """What the command printed, of its log. The command of now may be another than the one that ran: then the two
    lines go as lines"""
    top, mark, rest = said.partition(f"\n$ {command}\n")
    if mark and "\n" not in top:
        return rest
    lines = said.split("\n", 2)
    if lines[0].startswith("# ") and len(lines) > 1 and lines[1].startswith("$ "):
        return lines[2] if len(lines) > 2 else ""
    return said


def plain(said):
    said = ESCAPES.sub("", said).replace("\r\n", "\n")
    # Written over itself (a progress bar): the last it said
    said = "\n".join(next((x for x in reversed(line.split("\r")) if x), "") for line in said.split("\n"))
    return CONTROLS.sub("", said)


def read(log, command, most=MAX):
    """(output, cut): cut when it was longer than most bytes, and only its end is given"""
    try:
        with open(log, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            cut = size > most
            if cut:
                f.seek(size - most)
            got = f.read(most).decode("utf-8", errors="replace")
    except OSError:
        return "", False
    said = got.partition("\n")[2] or got if cut else output(got, command)
    return plain(said).strip("\n"), cut


def printed(log, command):
    """Whether the last run said anything"""
    if not log:
        return False
    try:
        with open(log, "rb") as f:
            got = f.read(len(command.encode()) + LOOK).decode("utf-8", errors="replace")
    except OSError:
        return False
    return bool(plain(output(got, command)).strip())
