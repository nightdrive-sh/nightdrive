"""Chat's rule for the Hub (apps.py, #5164): ~/.local/share/nightdrive/chat-hub, the few files every computer's Chat
shares (plugins/chat/backend/hubconf.py says what each holds): the Hub's soju and its password (hub.json), the
channels muted (settings.json), and each computer's Companion push key and subscriptions (push/<host>.json), which
the Hub's notifier reads from the Hub's data folder to notify the phone while the computers are off.

- Synced once Chat has made the folder (wanted): Chat makes it when it starts on a computer joined to a Hub, so a
  computer that never opened Chat gets nothing.
- Passwords and keys: written mode 600 (private), here and in the state folder.
- Chat's own state (the conversations closed, the reserved names' copies, soju's database) is in its other folder
  (~/.local/share/nightdrive/chat) and never syncs: with a Hub, soju on the Hub keeps what is shared.
- Each computer writes only its own push file, and hub.json comes from `hub setup … chat on`: the cautious default
  (both kept on a conflict) is enough.
"""
import os
import re
from pathlib import Path

import apps
import tree_watch

FILES = re.compile(r"(hub|settings)\.json|push/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,63}\.json")


def root():
    # hubconf.folder()'s place, under the home whatever XDG_DATA_HOME says, as the other rules do
    return Path(os.environ.get("CHAT_HUB_DIR") or Path.home() / ".local/share/nightdrive/chat-hub")


def wanted():
    return root().is_dir()


class ChatRule(apps.Rule):
    name = "chat"
    private = True
    # Chat's own folder, emptied only by the person: nothing to hold
    holds_emptied = False

    def root(self):
        return str(root())

    def accept(self, path):
        return bool(FILES.fullmatch(path))

    def watcher(self):
        return tree_watch.Watcher(self.root())
