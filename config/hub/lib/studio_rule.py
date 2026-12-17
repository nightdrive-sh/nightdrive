"""Studio's rule for the Hub (apps.py, #5328): ~/.local/share/nightdrive/studio-hub, each computer's songs exported for
listening (plugins/studio/app/songsync.py): <host>/NAME.m4a and NAME.json beside it, which Companion's Studio view
lists and plays (config/companion/lib/studioview.py).

- Synced where Studio is on, or once the folder is there (a computer without Studio still shows the songs in its
  Companion: config/companion/lib/state.py draws the card for the folder too).
- Each computer writes only its own <host> folder, from its own songs, so there is nothing to merge: the cautious
  default keeps both on the rare conflict. A song's two files are one item (root_check.py). An export deleted or
  renamed elsewhere is deleted here, not kept in the Hub's trash folder: it is made again from its song whenever
  needed, and each rename or switch turned off would otherwise leave megabytes there on every other computer.
- The exports are made again from the songs whenever they change; Studio empties its own folder when its switch is
  turned off, so an emptied folder isn't held (holds_emptied).
"""
import os
import re
from pathlib import Path

import apps
import tree_watch

# The plugins the desktop has on, one id a line (bin/nightdrive.d/plugins.sh › plugins_installed)
PLUGINS_ON = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/plugins"
FILES = re.compile(r"[^/.][^/]*/[^/.][^/]*\.(m4a|json)")


def root():
    return Path(os.environ.get("STUDIO_HUB_DIR") or Path.home() / ".local/share/nightdrive/studio-hub")


def wanted():
    try:
        if "studio" in PLUGINS_ON.read_text().split():
            return True
    except OSError:
        pass
    return root().is_dir()


class StudioRule(apps.Rule):
    name = "studio"
    holds_emptied = False

    def root(self):
        return str(root())

    def accept(self, path):
        return bool(FILES.fullmatch(path))

    def watcher(self):
        return tree_watch.Watcher(self.root())

    def item(self, path):
        return os.path.splitext(path)[0]

    def put_away(self, path):
        try:
            os.unlink(self.full(path))
        except FileNotFoundError:
            pass
        self.tidy(path)
