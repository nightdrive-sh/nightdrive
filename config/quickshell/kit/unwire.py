#!/usr/bin/python3 -I
"""Runs a command whose arguments come as FilePath.js' wire writes them ("%25" a "%", "%XX" a byte that isn't UTF-8):

  unwire.py CMD ARG...

Qt drops such a byte when it puts a string in argv, so a command given a folder named in Latin-1 (an old USB stick, a
Windows zip) got another name (#4900): Disk Usage scanned a folder that isn't there, and its Delete trashed nothing
(#4821). This reads each argument back as bytes and execs the command with them: for every command that takes a path
but no --wire of its own (the terminal, a shell's test of what is at a path, scan.py, gio trash, wl-copy).
"""
import os
import signal
import sys
from urllib.parse import unquote_to_bytes


def unwire(args):
    return [unquote_to_bytes(a) for a in args]


def main(argv):
    if not argv:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    args = unwire(argv)
    # Python ignores SIGPIPE and SIGXFSZ, and exec passes that on: a terminal started so gave its shell an ignored
    # SIGPIPE (`yes | head` going on). Back to the defaults, as subprocess's restore_signals does (found in review)
    for sig in (signal.SIGPIPE, signal.SIGXFSZ):
        signal.signal(sig, signal.SIG_DFL)
    try:
        os.execvp(args[0], args)
    except OSError as e:
        print(f"unwire.py: {os.fsdecode(args[0])}: {e.strerror}", file=sys.stderr)
        return 127


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
