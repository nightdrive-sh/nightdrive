"""Notes' rule for the Hub (apps.py, #3399): ~/Notes (NOTES_DIR), its notes (.md) and the pictures in them, in folders
of any depth. What is a note, its title and the copy's name are Notes' own (plugins/notes/lib/hub_rules.py).

- A note edited on two computers can't be merged line by line safely, so both are kept: the Hub's in its place, this
  computer's beside it as "Title (laptop).md".
- A rename (the file follows the title) is a new file and a deletion on the Hub. Known again by its content
  (hub_rules.same), it doesn't bring the old name back when the other side edited the note meanwhile: the edit goes
  into the new name. An unchanged note renamed elsewhere just goes here, without a copy in the trash.
- A note deleted on another computer goes to the trash Files and Notes use (freedesktop.org's, restore puts it back).
"""
import os
from pathlib import Path

import apps
import settings

REPO = Path(__file__).resolve().parents[3]       # resolve(): ~/.config/hub is a link
NOTES_LIB = REPO / "plugins/notes/lib"
FILES_LIB = REPO / "plugins/files/lib"
TASKS_LIB = REPO / "plugins/tasks/lib"
# The plugins the desktop has on, one id a line (bin/nightdrive.d/plugins.sh › plugins_installed)
PLUGINS_ON = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/plugins"

hub_rules = apps.plugin_module(NOTES_LIB, "hub_rules")
store = hub_rules.store
trash = apps.plugin_module(FILES_LIB, "trash")
watch = apps.plugin_module(TASKS_LIB, "watch")


def wanted():
    """Whether this computer syncs Notes: the plugin is on; on a computer without the desktop's list (a test's home),
    whether there is a notes folder."""
    try:
        return "notes" in PLUGINS_ON.read_text().split()
    except OSError:
        return store.ROOT.is_dir()


class Watcher(watch.Watcher):
    """Tasks' inotify watch, on every folder of the notes at any depth (Tasks' lists are one level)."""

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


class NotesRule(apps.Rule):
    name = "notes"

    def root(self):
        return str(store.ROOT)

    def accept(self, path):
        return hub_rules.accept(path)

    def keeps_base(self, path):
        # A note's agreed text, for knowing it again after a rename (moved, carry); notes are small. Pictures aren't
        # kept: an unchanged one is known by its own bytes.
        return hub_rules.is_note(path)

    def watcher(self):
        return Watcher(self.root())

    def read(self, path):
        with open(self.full(path), "rb") as f:
            return f.read()

    def keep_both(self, path, data):
        return hub_rules.copy(self.root(), path, data, apps.host())

    def moved(self, path, old, candidates):
        if old is None:
            return None
        return hub_rules.moved(path, old, [c for c in candidates if self.accept(c)], self.read)

    def carry(self, path, to, edit, old):
        try:
            now = self.read(to)
        except OSError:
            return False
        out = hub_rules.carried(path, old, now, edit)
        if out is None:
            return False
        if out != now:
            settings.write_atomic(self.full(to), out)
        return True

    def moved_away(self, path, to):
        # Its content is in `to`: nothing to keep in the trash
        hub_rules.remove(self.root(), path)

    def put_away(self, path):
        try:
            trash.trash_one(self.full(path))
        except trash.Refused:
            return super().put_away(path)       # the hub's own trash folder, as any app's
        self.tidy(path)
