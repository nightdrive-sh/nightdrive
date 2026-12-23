"""Podcasts' rule for the Hub (apps.py, #5739): ~/.local/share/nightdrive/podcasts, the subscriptions, their episodes, Up
Next and how far each episode is, the same on every device (plugins/podcasts; the Hub's docs/podcasts.md).

- The feeds are fetched on the Hub's machine by its own service (hub/podcasts there), a client like this one that writes
  feeds/ and fetcher.json, so a new episode comes with this computer's app closed.
- One file changed on two devices is merged by plugins/podcasts/lib/merge.py: a place by the latest change, Up Next with
  both sides' additions; without an agreed version too (merges_without_base), so what was here before joining stays.
- The sync reads and writes under the podcasts command's own lock. A file that isn't what it should be is neither sent
  nor taken. Mode 600: a private feed's address opens it.
- The only files Podcasts deletes are those of a podcast unsubscribed from, which the command writes down
  (store.ended), so only they are deleted on the Hub (deletes). Any other file gone, or the whole folder, was lost here,
  and comes back from the Hub: else a lost folder took what was heard from every device. So no deletion needs holding,
  and one from another device just goes: a subscription is a few lines, not work to keep in a trash.
- A lock of its own (own_lock): a recording's upload holds the others' for minutes, and how far you are should be on the
  phone as you pick it up (`nightdrive hub sync --only podcasts`).
- after_sync has the podcasts command send podcast.episode for what a pull brought.
"""
import os
import subprocess
import sys
from pathlib import Path

import apps
import tree_watch

LIB = Path(__file__).resolve().parents[3] / "plugins/podcasts/lib"      # resolve(): ~/.config/hub is a link
# The plugins the desktop has on, one id a line (bin/nightdrive.d/plugins.sh › plugins_installed)
PLUGINS_ON = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/plugins"
TIMEOUT = 60

store = apps.plugin_module(LIB, "store")
merge = store.merge


def wanted():
    """Where Podcasts is on, or was used: its folder is there."""
    try:
        if "podcasts" in PLUGINS_ON.read_text().split():
            return True
    except OSError:
        pass
    return store.root().is_dir()


class PodcastsRule(apps.Rule):
    name = "podcasts"
    merges_without_base = True
    holds_emptied = False
    guards_deletions = False
    private = True
    own_lock = True

    def __init__(self):
        self.anew = {}          # the files begin() gave as made anew
        self.fed = False        # whether this sync brought a feed or a subscription, in whichever order

    def root(self):
        return str(store.root())

    def accept(self, path):
        return merge.ours(path)

    def keeps_base(self, path):
        return path == merge.QUEUE      # the only one whose merge asks what was agreed

    def merge(self, path, base, mine, theirs):
        return merge.merge(path, base, mine, theirs)

    def refuses(self, path, data):
        return None if merge.parse(path, data) is not None else "it isn't a file Podcasts can read"

    def locked(self):
        return store.locked()

    def deletes(self, path):
        return path in store.ended()

    def put_away(self, path):
        try:
            os.unlink(self.full(path))
        except FileNotFoundError:
            pass
        self.tidy(path)

    def watcher(self):
        return tree_watch.Watcher(self.root())

    def begin(self):
        with store.locked():            # makes a folder lost altogether, so that it fills from the Hub again
            store.forget_ended()
            self.anew = store.read_state(store.ANEW)
        return list(self.anew)

    def after_pull(self, paths):
        self.fed = any(p.startswith(("feeds/", "subs/")) for p in paths)
        with store.locked():
            store.forget_ended()        # subscribed again elsewhere
        return []

    def after_sync(self):
        if self.anew:
            with store.locked():
                store.write_state(store.ANEW, {p: t for p, t in store.read_state(store.ANEW).items()
                                               if self.anew.get(p) != t})
        if not self.fed:
            return
        self.fed = False
        # A process of its own: the command's modules are Podcasts', not the Hub client's
        p = subprocess.run([sys.executable, str(LIB / "cli.py"), "announce"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=TIMEOUT)
        if p.returncode:
            print("podcasts announce: %s" % p.stderr.strip()[-300:], file=sys.stderr, flush=True)
