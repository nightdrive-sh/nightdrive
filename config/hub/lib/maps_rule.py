"""Maps' favourites' rule for the Hub (apps.py, #5932): ~/.local/share/nightdrive/maps, the places you saved, a file each
(plugins/maps/lib/favstore.py).

- A file's name comes from the place, so the same one saved on two computers is one file, and meets here also without an
  agreed version. A field only one side changed takes that; one both did, the later's; two notes are both kept, one under
  the other (favstore.merge). Notes too long for one: the Hub's stays, this side is put aside (the default).
- order.json is the order the user has put them in (plugins/maps/lib/favorder.py): the later one, with what only the other
  has in it.
- route-KEY.json is a saved route (plugins/maps/lib/routestore.py), by a key made up when it was saved. Its name and the route
  itself are merged apart, each the side's that changed it, or the later one's.
- The sync reads and writes under Maps' own lock, and the files are private (mode 600).
- A file that isn't a favourite (cut off, edited by hand) is neither sent nor taken: `nightdrive hub status` says so.
- One removed on another computer goes to the Hub's trash here (the default). The last one removed empties the folder on
  purpose, so that isn't held.
- Synced where Maps is on, or once the folder is there. The Hub's Ask copy doesn't sync it (apps.ONLY_APPS).
"""
import os
from pathlib import Path

import apps
import tree_watch

REPO = Path(__file__).resolve().parents[3]       # resolve(): ~/.config/hub is a link
# The plugins the desktop has on, one id a line (bin/nightdrive.d/plugins.sh › plugins_installed)
PLUGINS_ON = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/plugins"

favorder = apps.plugin_module(REPO / "plugins/maps/lib", "favorder")
routestore = apps.plugin_module(REPO / "plugins/maps/lib", "routestore")
store = favorder.store
file_lock = apps.plugin_module(REPO / "plugins/tasks/lib", "file_lock")


def wanted():
    try:
        if "maps" in PLUGINS_ON.read_text().split():
            return True
    except OSError:
        pass
    return store.root().is_dir()


def of(path):
    """(the module whose file it is, favstore or routestore, its key), None for no file of theirs"""
    route = routestore.NAME.fullmatch(path)
    key = route[1] if route else path.removesuffix(".json")
    return (routestore if route else store, key) if route or path.endswith(".json") and store.KEY.fullmatch(key) else None


class MapsRule(apps.Rule):
    name = "maps"
    merges_without_base = True
    holds_emptied = False
    flat = True
    private = True

    def root(self):
        return str(store.root())

    def accept(self, path):
        return path == favorder.NAME or of(path) is not None

    def keeps_base(self, path):
        return self.accept(path)

    def merge(self, path, base, mine, theirs):
        if path == favorder.NAME:
            m, t = favorder.parse(mine), favorder.parse(theirs)
            if not m or not t:
                return mine if m else None
            both = favorder.merge(m, t)
            return theirs if both == t else favorder.dump(both).encode("utf-8")
        kind, key = of(path)
        m, t = kind.parse(mine, key), kind.parse(theirs, key)
        if m and not t:
            return mine     # the Hub's isn't one (refuses): this side's goes over it, as the Hub keeps every version
        if not m:
            return None
        both = kind.merge(kind.parse(base, key) if base is not None else None, m, t)
        if not both:
            return None
        return theirs if both == t else store.dump(both).encode("utf-8")

    def refuses(self, path, data):
        if path == favorder.NAME:
            return None if favorder.parse(data) else "it isn't an order Maps can read"
        kind, key = of(path)
        return None if kind.parse(data, key) else "it isn't a %s Maps can read" % ("route" if kind is routestore else "place")

    def locked(self):
        # Maps' own flock (favstore.locked), here counted when taken again inside. The folder first, as Maps makes it: the
        # lock would make it open to others
        store.root().mkdir(parents=True, exist_ok=True, mode=0o700)
        return file_lock.hold(store.root() / store.LOCK, busy="Maps' favourites are being changed: try again.")

    def watcher(self):
        return tree_watch.FolderWatcher(self.root())
