"""Garage's signals on Nightdrive's signal bus (docs/signals.md, Dashboard #3772), for its Python helpers (bootwait.py,
vmwatch.py); garage-ctl sends its own through the same command. The catalogue entries are in ../signals.json.

Through `signals emit`, as the bus's own command line takes care of the format and never waits: with no bus (or no
Nightdrive) the signal is lost, nothing else. NIGHTDRIVE_SIGNALS names another command (the tests' own).
"""
import json
import os
import subprocess

SRC = "garage"


def command():
    return os.environ.get("NIGHTDRIVE_SIGNALS") or os.path.expanduser("~/.config/hypr/scripts/signals")


def emit(topic, data):
    try:
        subprocess.run([command(), "emit", topic, "--json", json.dumps(data, ensure_ascii=False), "--src", SRC, "-q"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError):
        pass


def vm_name(vmdir):
    """A VM's name is its folder's (garage-ctl: $ROOT/NAME)."""
    return os.path.basename(os.path.normpath(vmdir))
