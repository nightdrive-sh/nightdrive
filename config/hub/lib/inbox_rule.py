"""Inbox's rule for the Hub (apps.py, #3513): ~/.local/share/nightdrive/inbox, a folder per message with its
message.json and its files, every computer's messages on every computer (each says which one it was left on: host).

- message.json edited on two computers (read here, archived there, updated by its sender) is merged field by field
  (config/inbox/hub_merge.py): read anywhere is read, archived anywhere is archived, the newer update wins whole.
- A message's files never change once it is left (an update adds new names), so they need no rule of their own.
- history/ (the message before each update, for inbox_post's undo) stays on the computer that made the update.
- A message deleted on another computer (inbox_post's undo, a message just left) just goes, with its folder: it never
  was the user's to keep. So its deletion wins over an edit made meanwhile elsewhere (#4680): a mark (read, archived,
  a task made) and its sender's update too, as the deletion took the message's files, and the message.json the edit
  would bring back names them.
- Archiving was a move to archive/<id>/ before; the store's migrate() brings an old inbox to the folder-per-message
  shape before the first scan, so an archive is a field and sends nothing but message.json again.
"""
import json
import os
import shutil
from pathlib import Path

import apps
import nfc
import tree_watch

REPO = Path(__file__).resolve().parents[3]       # resolve(): ~/.config/hub is a link
INBOX_LIB = REPO / "config/inbox"
# The plugins the desktop has on, one id a line (bin/nightdrive.d/plugins.sh › plugins_installed)
PLUGINS_ON = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/plugins"

store = apps.plugin_module(INBOX_LIB, "store")
hub_merge = apps.plugin_module(INBOX_LIB, "hub_merge")


def wanted():
    """Whether this computer syncs Inbox: the plugin is on; on a computer without the desktop's list (a test's home),
    whether there is an inbox folder."""
    try:
        return "inbox" in PLUGINS_ON.read_text().split()
    except OSError:
        return store.root().is_dir()


def in_strings(value, change):
    """A JSON value with change() made to every string in it, the keys aside."""
    if isinstance(value, str):
        return change(value)
    if isinstance(value, list):
        return [in_strings(v, change) for v in value]
    if isinstance(value, dict):
        return {k: in_strings(v, change) for k, v in value.items()}
    return value


class InboxRule(apps.Rule):
    name = "inbox"
    # Inbox's own folder, emptied by Inbox when its last message is undone: only a disk gone from under it is held
    holds_emptied = False

    def root(self):
        store.migrate()     # once: an inbox from before #3513 has its archive in a folder of its own
        return str(store.root())

    def accept(self, path):
        parts = path.split("/")
        return (len(parts) == 2 and bool(store.ID.match(parts[0])) and parts[1] != store.HISTORY
                and not parts[1].startswith("."))

    def keeps_base(self, path):
        return path.endswith("/" + store.MESSAGE)

    def merge(self, path, base, mine, theirs):
        if not self.keeps_base(path):
            return None
        return hub_merge.merge(base, mine, theirs)

    def watcher(self):
        return tree_watch.Watcher(self.root())

    def locked(self):
        # Inbox's own lock, which every change of a message holds from its read to its write (store.py): a message
        # marked read while the sync brings its sender's update keeps both (#4678)
        return store.locked()

    def deletion_wins(self, path):
        # Any file of a message: the edit that would win is message.json's (its files never change), and bringing it
        # back alone left a message without its pictures on every computer (#4680)
        return True

    def goes_with(self, path):
        # A file an update made elsewhere added, its message taken back here: deleted, not fetched into an empty folder
        mid, name = path.split("/")
        return None if name == store.MESSAGE else mid + "/" + store.MESSAGE

    def relink(self, moves):
        # The message names its files (attachments, buttons), and so do its versions kept for an undo of an update,
        # which deletes every file the older version doesn't name (store.revert)
        by_message = {}
        for old, new in moves.items():
            mid, name = old.split("/")
            by_message.setdefault(mid, {})[name] = new.split("/")[1]
        with store.locked() as base:
            for mid, names in by_message.items():
                swap = nfc.swapper(names)
                for f in [base / mid / store.MESSAGE, *(base / mid / store.HISTORY).glob("*.json")]:
                    try:
                        was = json.loads(f.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        continue
                    now = in_strings(was, swap)
                    if now != was:
                        store.write_json(f, now)

    def put_away(self, path):
        full = self.full(path)
        if path.endswith("/" + store.MESSAGE):
            # The message is gone: its files and this computer's history of it with it (their deletions, coming
            # after, find nothing left to do)
            shutil.rmtree(os.path.dirname(full), ignore_errors=True)
            return
        try:
            os.unlink(full)
        except FileNotFoundError:
            pass
        self.tidy(path)
