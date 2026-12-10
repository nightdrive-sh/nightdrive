"""The settings' bundles for the Hub (apps.py, #3359): the collection `settings` carries `nightdrive sync`'s git bundles,
one file per machine (`<machine>.bundle`, docs/sync.md › How it works), in ~/.local/state/nightdrive/sync/bundles.

Each machine writes only its own bundle and reads the others', so two machines never write one file and the Hub needs
nothing of its own for settings: the history and the merge are in each machine's repository (config/hypr/scripts/
ndsync.py). The default Rule's caution fits otherwise: a bundle that lost a race (only a machine name used twice) waits
in the Hub's conflicts folder.

A bundle gone here is never a deletion to send (sends_deletions False): no machine deletes another's, so the folder
emptied or wiped (its state folder deleted, a join again) only fetches them again. Nor is the folder emptied held
(holds_emptied False), as that would stop the fetch.

It syncs once `nightdrive sync join` has named the machine (wanted); join itself syncs it before that, to see the
names taken.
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
    sends_deletions = False

    def root(self):
        bundles_dir().mkdir(parents=True, exist_ok=True)    # before the first bundle: a missing folder holds a sync
        return str(bundles_dir())

    def accept(self, path):
        return "/" not in path and path.endswith(".bundle")
