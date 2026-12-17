"""Deck's rule for the Hub (apps.py, #3412): ~/.local/share/deck, Deck's data as one folder of JSON files (the shelf,
Curated and its history, favourite and own genres, what was played and listened to), the same on every computer.

- Deck is a player of its own (~/Projects/deck) that works without Nightdrive and without a Hub: it only reads and
  writes its files, and the Hub carries them. So Deck knows its files' shapes, not this rule: two computers' edits of
  one file are merged by `deck merge NAME BASE MINE THEIRS` (shelf and genres as sets with what either side removed,
  Curated's newest round with rejections kept, the histories together). A Deck too old to have it, or one missing, or
  a file it can't read: the default keep_both, this side waiting in the Hub's conflicts folder.
- A first sync has no agreed version: Deck merges without one (merges_without_base), as a union, so two computers
  that each kept a shelf before joining end up with both shelves rather than one beside the other.
- Deck's API keys (~/.config/deck/keys.toml), its settings (config.toml) and its per-computer state (~/.local/state/
  deck: playback, Pick for me's hat) are elsewhere and never sync. Its temporary files are hidden (".shelf.json.….tmp").
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import apps
import tree_watch

# The plugins the desktop has on, one id a line (bin/nightdrive.d/plugins.sh › plugins_installed)
PLUGINS_ON = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/plugins"
FILES = ("shelf.json", "curated.json", "curated-history.json", "genres.json", "my-genres.json", "history.json",
         "listened.json")
# A merge is a few small JSON files: a Deck that takes longer is stuck, and the sync mustn't wait on it
MERGE_TIMEOUT = 10


def root():
    # Deck's own place for it, under the home whatever XDG_DATA_HOME says (Deck's config.rs: data_dir), as on macOS
    return Path.home() / ".local/share/deck"


def wanted():
    """Whether this computer syncs Deck: Deck has made its data folder, and the plugin is on (on a computer without the
    desktop's list, a test's home, the folder alone). The folder first: a Deck from before it keeps its data in
    ~/.config/deck and ~/.local/state/deck, and a folder the Hub made for it would hold the other computers' data,
    which a newer Deck would take as already moved and leave this one's behind. Deck makes it when it starts, moving
    its files there; the sync after that merges them with the Hub's (merges_without_base)."""
    if not root().is_dir():
        return False
    try:
        return "deck" in PLUGINS_ON.read_text().split()
    except OSError:
        return True


def find_deck():
    """The `deck` command: on PATH, or in ~/.local/bin, where one built from its source goes, which a systemd service's
    PATH (the live sync's, the timer's) doesn't have (#4685)."""
    return shutil.which("deck") or shutil.which("deck", path=str(Path.home() / ".local/bin"))


def deck_merge(name, base, mine, theirs):
    """`deck merge`'s answer as bytes, or None when there is no Deck, it fails, or it takes too long. base None: no
    agreed version, given to Deck as an empty path."""
    deck = find_deck()
    if not deck:
        return None
    with tempfile.TemporaryDirectory(prefix="hub-deck-") as tmp:
        paths = []
        for side, data in (("base", base), ("mine", mine), ("theirs", theirs)):
            if data is None:
                paths.append("")
                continue
            p = os.path.join(tmp, side + ".json")
            with open(p, "wb") as f:
                f.write(data)
            paths.append(p)
        try:
            r = subprocess.run([deck, "merge", name] + paths, capture_output=True, timeout=MERGE_TIMEOUT,
                               stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return None
    return r.stdout if r.returncode == 0 and r.stdout.strip() else None


class DeckRule(apps.Rule):
    name = "deck"
    merges_without_base = True

    def root(self):
        return str(root())

    def accept(self, path):
        return path in FILES

    def keeps_base(self, path):
        return path in FILES

    def merge(self, path, base, mine, theirs):
        return deck_merge(path, base, mine, theirs) if path in FILES else None

    def watcher(self):
        return tree_watch.Watcher(self.root())
