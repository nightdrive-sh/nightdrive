#!/usr/bin/env python3
"""A command action whose folder is on another computer (HOST:PATH, #5024): run there over ssh, as the project's runs
are (remote.py), while its log and how it ended stay here as any other's (action_run.py).

One ssh connection for the run, not a unit of its own there: a link that drops ends the run here as failed, within ~30 s
(remote.SSH_OPTS), and what it had begun there may go on, which the log and the notification say."""

import shlex

import remote

# ssh's own "couldn't connect" and "the connection broke". The command's own 255 becomes 254 (argv), so it isn't taken
# for that
NO_LINK = 255
# Never a connection shared with others (ControlMaster): ServerAliveInterval would be that one's, and a first one would
# take the others with it as it ends
OWN = ("-o", "ControlMaster=no", "-o", "ControlPath=none")
# The command there, its output to a file that is sent on as it comes. Straight to ssh's pipe, a server it leaves in
# the background would hold the run open till its end, and one cut off from here would die of its next line
RELAY = """
import os, subprocess, sys, tempfile, time
with tempfile.TemporaryFile() as out:
    p = subprocess.Popen(["bash", "-c", sys.argv[1]], stdin=subprocess.DEVNULL, stdout=out, stderr=out)
    at, code = 0, None
    while code is None:
        code = p.poll()
        size = os.fstat(out.fileno()).st_size
        while at < size:
            at += os.write(1, os.pread(out.fileno(), min(65536, size - at), at))
        if code is None:
            time.sleep(0.2)
sys.exit(code if code >= 0 else 128 - code)
"""


def argv(where, command, terminal=False):
    """The ssh that runs command in where. A login shell there: a plain ssh command's PATH has none of the user's own"""
    host, path = remote.parse(where)
    run = f"bash -c {shlex.quote(command)}" if terminal else f"python3 -c {shlex.quote(RELAY)} {shlex.quote(command)}"
    script = (f"cd -- {remote.shell_path(path)} || exit 1; {run}; code=$?; "
              f"[ $code -ne {NO_LINK} ] || code={NO_LINK - 1}; exit $code")
    # In a terminal ssh may ask (a passphrase, a new host), so not BatchMode, its first option
    opts = ("-t", *remote.SSH_OPTS[2:]) if terminal else remote.SSH_OPTS
    return [*remote.SSH, *opts, *OWN, "--", host, "bash -lc " + shlex.quote(script)]


def lost(where, code):
    """What to say of a run whose connection failed, "" for one that ended by itself (or ran here)"""
    there = remote.parse(where)
    if not there or code != NO_LINK:
        return ""
    return f"No connection to {there[0]}. If the command had begun, it may still be running there."
