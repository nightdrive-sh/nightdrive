#!/usr/bin/env python3
"""The signal bus's catalogue read again after a landing or an unlanding changed it in the live checkout (#5830).

The bus (config/signals/broker.py) reads the catalogue when it starts and on `nightdrive signals reload`, which link.sh
does for an update but a landing didn't: a new signal's default notification stayed out until the next login, the bus
taking the signal in without its rule and the sender's own fallback (`signals emit --or-notify`) not firing as the
bus did answer. So Tasks reloads it when a file of the catalogue changed: a .json of config/signals/ or a plugin's
signals.json. Only for the desktop's own checkout, as Hyprland's reload beside it (hypr_reload.py)."""

import subprocess
from pathlib import Path

import hypr_reload

COMMAND = "config/hypr/scripts/signals"


def in_catalogue(path):
    """The files catalog.files() reads, by their path in the repo, none in a folder deeper"""
    parts = path.split("/")
    return len(parts) == 3 and (parts[:2] == ["config", "signals"] and parts[2].endswith(".json")
                                or parts[0] == "plugins" and parts[2] == "signals.json")


def after(top, before, after_):
    """Has the bus read its catalogue again when the move from before to after_ in top changed it: True when it did"""
    if before == after_ or not hypr_reload.live(top):
        return False
    try:
        if not any(map(in_catalogue, hypr_reload.changed(top, before, after_))):
            return False
        # The checkout's own command: it finds the bus only through XDG_RUNTIME_DIR, and with none running exits 1
        return subprocess.run([str(Path(top) / COMMAND), "reload"], capture_output=True, timeout=15,
                              stdin=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.SubprocessError, ValueError):
        return False    # the landing stands: `nightdrive signals reload` by hand does the rest
