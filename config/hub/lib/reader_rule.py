"""Reader's rule for the Hub (apps.py, #6375): ~/.local/share/nightdrive/reader, the feeds, the stories' marks (read, Saved,
Read later) and the stories in Saved and Read later with their texts (plugins/reader/lib/merge.py has the files).

- The folder is the sync's own: Reader keeps its feeds.json and state.json as before, and each sync exchanges what differs
  between them and the folder (plugins/reader/lib/synced.py), before the pull, after it and at the end, under Reader's own
  lock. So nothing here needs a lock while the sync writes (locked): no one else does.
- Every feed and mark has the time of its last change, one taken away too, and merges by it alone: without an agreed
  version (merges_without_base), and a file lost here is made again from what Reader has and merged into (begin).
- The only files deleted are a story's, once it is taken out of Saved and Read later (deletes). Any other gone here was
  lost, and comes back. Nothing to hold or to keep in a trash: a story stays in Reader until its feed's time is up.
- A lock of its own (own_lock), as Podcasts: a mark mustn't wait for a recording's upload.
- An open window shows what came (after_sync, `reader synced`).
- The Hub's server needs nothing for it: it carries files. The Hub's Ask copy doesn't sync it yet (apps.ONLY_APPS, #6376).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import apps
import tree_watch

PLUGIN = Path(__file__).resolve().parents[3] / "plugins/reader"      # resolve(): ~/.config/hub is a link
# The plugins the desktop has on, one id a line (bin/nightdrive.d/plugins.sh › plugins_installed)
PLUGINS_ON = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/plugins"
TIMEOUT = 30

synced = apps.plugin_module(PLUGIN / "lib", "synced")
merge, store = synced.merge, synced.store


def wanted():
    """Where Reader is on, or its folder is there from when it was."""
    try:
        if "reader" in PLUGINS_ON.read_text().split():
            return True
    except OSError:
        pass
    return os.path.isdir(synced.root())


class Watcher(tree_watch.Watcher):
    """Reader's own two files, in two folders: its other files there (the articles, each fetch) are nothing to the sync."""
    FILES = {os.path.basename(p) for p in (store.STATE, store.FEEDS)}

    def folders(self):
        return [self.root] + [d for d in (os.path.dirname(store.FEEDS),) if os.path.isdir(d)]

    def events(self, timeout):
        out = super().events(timeout)
        # Without the folder yet, what is made above it tells that it came
        return out if self.root not in self.dirs.values() else [e for e in out if e[1] in self.FILES]


class ReaderRule(apps.Rule):
    name = "reader"
    merges_without_base = True
    holds_emptied = False
    guards_deletions = False
    private = True
    own_lock = True

    def __init__(self):
        self.changed = self.fetch = False       # what this sync brought to Reader

    def root(self):
        return synced.root()

    def accept(self, path):
        return merge.ours(path)

    def merge(self, path, base, mine, theirs):
        return merge.merge(path, mine, theirs)

    def refuses(self, path, data):
        return None if merge.parse(path, data) is not None else "it isn't a file Reader can read"

    def deletes(self, path):
        iid = merge.story_of(path)
        return bool(iid) and synced.ended(iid)

    def put_away(self, path):
        try:
            os.unlink(self.full(path))
        except FileNotFoundError:
            pass
        self.tidy(path)

    def watcher(self):
        return Watcher(store.DATA_DIR)

    def waiting(self):
        return synced.waiting()

    def exchange(self):
        got = synced.exchange()
        self.changed |= got["changed"]
        self.fetch |= got["fetch"]

    def begin(self):
        self.changed = self.fetch = False
        synced.drop_broken()
        self.exchange()
        return synced.anew()

    def after_pull(self, paths):
        self.exchange()
        return []

    def after_sync(self):
        synced.sent()
        self.exchange()         # what the push merged, when another device was quicker
        if self.changed and shutil.which("qs"):
            p = subprocess.run([str(PLUGIN / "bin/reader"), "synced"] + ["fetch"] * self.fetch, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=TIMEOUT)
            if p.returncode:
                print("reader synced: %s" % p.stderr.strip()[-300:], file=sys.stderr, flush=True)
