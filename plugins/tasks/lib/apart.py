#!/usr/bin/env python3
"""`tasks land` and `unland` in a process of their own (#4699).

Review #4655: Tasks' window runs its Land as its own child, and the window reloads itself about a second after its own
files change. A landing that changes Tasks' QML killed its own command right after the merge: the landing stood, but
it wasn't recorded (no Unland), the task wasn't Ready, and the notes kept the old hashes. So the command runs again in
a session of its own, which the caller's end doesn't reach, and the caller only passes on its output and exit code.
"""

import os
import subprocess
import sys

ENV = "NIGHTDRIVE_TASKS_APART"      # set in the process apart: it does the work itself


def relay():
    """Runs this command again apart and exits with its output and code; returns (doing nothing) in the process apart
    already, or when cli.py wasn't run as a script (a test's in-process call)"""
    if os.environ.get(ENV) or os.path.basename(sys.argv[0]) != "cli.py":
        return
    flags = ["-I"] if sys.flags.isolated else []
    p = subprocess.Popen([sys.executable, *flags, os.path.abspath(sys.argv[0]), *sys.argv[1:]],
                         env=dict(os.environ, **{ENV: "1"}), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, start_new_session=True)
    out, err = p.communicate()
    sys.stdout.buffer.write(out)
    sys.stderr.buffer.write(err)
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(p.returncode)     # as its own, with nothing of this process's to run after it
