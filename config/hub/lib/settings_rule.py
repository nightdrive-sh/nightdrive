"""The settings' bundles for the Hub (apps.py, #3359): the collection `settings` carries `nightdrive sync`'s git bundles,
one file per machine (`<machine>.bundle`, docs/sync.md › How it works), in ~/.local/state/nightdrive/sync/bundles.

Each machine writes only its own bundle and reads the others', so two machines never write one file and the Hub needs
nothing of its own for settings: the history and the merge are in each machine's repository (config/hypr/scripts/
ndsync.py). The default Rule's caution fits as it is: a bundle that lost a race (only a machine name used twice) waits
in the Hub's conflicts folder, one deleted elsewhere goes to its trash.

It syncs once `nightdrive sync join` has named the machine (wanted); join itself syncs it before that, to see the
names taken. The folder is the sync's own, so a bundle gone from it is a deletion like any (holds_emptied False).
"""
import os
from pathlib import Path

import apps

NAME = "settings"


def sync_dir():
    """~/.local/state/nightdrive/sync: this machine's name, the last sync's status, the bundles."""
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "nightdrive/sync"


def bundles_dir():
    return sync_dir() / "bundles"


def machine():
    """This machine's name in sync, or None before it joined."""
    try:
        name = (sync_dir() / "machine").read_text().strip()
    except OSError:
        return None
    return name or None


def wanted():
    return machine() is not None


class SettingsRule(apps.Rule):
    name = NAME
    holds_emptied = False

    def root(self):
        bundles_dir().mkdir(parents=True, exist_ok=True)    # before the first bundle: a missing folder holds a sync
        return str(bundles_dir())

    def accept(self, path):
        return "/" not in path and path.endswith(".bundle")
