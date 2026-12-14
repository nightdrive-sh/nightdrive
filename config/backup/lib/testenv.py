"""A throwaway home for the backup tests, imported before conf.py reads it. No test reaches the desktop: run by hand,
a setup without --password-cmd called the real secret-tool, which found the session bus (through DISPLAY's X11
autolaunch, even with DBUS_SESSION_BUS_ADDRESS unset), started a gnome-keyring-daemon in the test's home and put its
"Choose password for new keyring" prompt on the screen (#4725). The bus is taken away, and a secret-tool of our own,
keeping its passwords in a file of the test's, comes first on PATH."""
import os
import stat
import tempfile

BUS_ENV = ("DBUS_SESSION_BUS_ADDRESS", "DISPLAY", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR",
           "XDG_CONFIG_HOME", "XDG_STATE_HOME")

# store reads the password from stdin, lookup prints it, clear forgets it: one per repository, as in the keyring
FAKE_SECRET_TOOL = """#!/usr/bin/env python3
import json, os, sys
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "keyring.json")
cmd, args = sys.argv[1], sys.argv[2:]
key = args[args.index("repository") + 1]
try:
    keys = json.load(open(path))
except (OSError, ValueError):
    keys = {}
if cmd == "store":
    keys[key] = sys.stdin.read()
elif cmd == "clear":
    keys.pop(key, None)
elif cmd == "lookup":
    if key not in keys:
        sys.exit(1)
    print(keys[key], end="")
    sys.exit(0)
json.dump(keys, open(path, "w"))
"""


# dnf and flatpak print what the test wrote beside them (dnf.out, flatpak.out), and fail without it: the lists of
# programs (programs.py) are never this machine's
FAKE_LISTER = """#!/bin/sh
exec cat "$0.out"
"""


def isolate(prefix):
    """A temporary folder with home/ as HOME, the desktop's bus taken away and the fake secret-tool, dnf and
    flatpak first on PATH. Returns the folder."""
    tmp = tempfile.mkdtemp(prefix=prefix)
    os.environ["HOME"] = os.path.join(tmp, "home")
    for var in BUS_ENV:
        os.environ.pop(var, None)
    os.environ["NIGHTDRIVE_BACKUP_NO_TIMER"] = "1"
    os.environ["NIGHTDRIVE_SIGNALS"] = "/bin/true"      # backup.done/failed go nowhere
    bindir = os.path.join(tmp, "bin")
    os.makedirs(bindir)
    for name, text in (("secret-tool", FAKE_SECRET_TOOL), ("dnf", FAKE_LISTER), ("flatpak", FAKE_LISTER)):
        tool = os.path.join(bindir, name)
        with open(tool, "w") as f:
            f.write(text)
        os.chmod(tool, stat.S_IRWXU)
    os.environ["PATH"] = bindir + os.pathsep + os.environ.get("PATH", "")
    return tmp
