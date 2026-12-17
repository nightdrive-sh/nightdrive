"""An inotify watch on a collection's folders at any depth, for `nightdrive hub live` (live.py): Tasks' own watch
(plugins/tasks/lib/watch.py) watches its lists, one level; Notes' folders (#3399) and Inbox's messages (#3513) go
deeper. Hidden folders and links are left out, as their rules leave them out of the collection."""
import os
from pathlib import Path

import apps

TASKS_LIB = Path(__file__).resolve().parents[3] / "plugins/tasks/lib"     # resolve(): ~/.config/hub is a link

watch = apps.plugin_module(TASKS_LIB, "watch")


class Watcher(watch.Watcher):
    """Tasks' inotify watch, on every folder under the root, added as they come and dropped as they go."""

    def setup(self):
        if not os.path.isdir(self.root):
            return super().setup()
        for wd, path in list(self.dirs.items()):
            if path != self.root and not path.startswith(self.root + os.sep):
                watch.libc.inotify_rm_watch(self.fd, wd)
                del self.dirs[wd]
        known = set(self.dirs.values())
        for d, dirs, _ in os.walk(self.root):
            dirs[:] = [x for x in dirs if not x.startswith(".") and not os.path.islink(os.path.join(d, x))]
            if d not in known:
                self.add(d)
        return True


class FolderWatcher(watch.Watcher):
    """The root alone, none of the folders in it: a collection whose files sit among another program's (Rule.flat,
    Snippets' in ~/.config/nightdrive), whose folders' changes are nothing to it."""

    def setup(self):
        if not os.path.isdir(self.root):
            return super().setup()
        for wd, path in list(self.dirs.items()):
            if path != self.root:
                watch.libc.inotify_rm_watch(self.fd, wd)
                del self.dirs[wd]
        self.add(self.root)
        return True
