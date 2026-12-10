"""Snippets' rule for the Hub (apps.py, #4575): ~/.config/nightdrive/snippets.json, the launcher's snippets
(config/hypr/scripts/snippets), the same on every computer.

- The file sits among the desktop's other settings, which are this computer's own: the rule takes snippets.json alone,
  and looks at that folder only, not the ones under it (Rule.flat).
- Changed on two computers, it is merged snippet by snippet, by trigger (snippets_merge.py); on a first sync too
  (merges_without_base), so the snippets each computer had before joining are all kept. A trigger given two texts keeps
  the Hub's, and this computer's becomes "TRIGGER (host)".
- It may hold work details (a VAT number): written mode 600 by the sync too, as by the command (Rule.private); one
  deleted on another computer is moved to the Hub's trash here, its mode with it.
- The sync reads and writes it under the command's own lock (snippets.json.lock), so a snippet saved in the launcher
  meanwhile is neither lost nor writes over the Hub's.
- A snippets.json the command can't read, or with one trigger twice, is neither sent nor taken from the Hub
  (refuses): `nightdrive hub status` says why, and the other computers keep theirs.
- The Hub's Ask copy doesn't sync it (apps.ONLY_APPS): what it holds would be typed on every desktop.
- Auto-expand (`snippets enable`, a udev rule and a service) stays each computer's own choice. The daemon and the
  launcher read the file again when it changes, so what a sync brings expands at once.
"""
from pathlib import Path

import apps
import tree_watch

REPO = Path(__file__).resolve().parents[3]       # resolve(): ~/.config/hub is a link
SCRIPTS = REPO / "config/hypr/scripts"
TASKS_LIB = REPO / "plugins/tasks/lib"
NAME = "snippets.json"

snippets_merge = apps.plugin_module(SCRIPTS, "snippets_merge")
file_lock = apps.plugin_module(TASKS_LIB, "file_lock")


def folder():
    # The snippets command's place for it (FILE there): under the home, whatever XDG_CONFIG_HOME says
    return Path.home() / ".config/nightdrive"


class SnippetsRule(apps.Rule):
    name = "snippets"
    merges_without_base = True
    flat = True
    private = True
    # One file, which the person empties by removing its snippets, not by deleting it: nothing to hold
    holds_emptied = False

    def root(self):
        return str(folder())

    def accept(self, path):
        return path == NAME

    def keeps_base(self, path):
        return path == NAME

    def merge(self, path, base, mine, theirs):
        return snippets_merge.merge(base, mine, theirs, apps.host()) if path == NAME else None

    def refuses(self, path, data):
        # A file the command can't read (a hand edit gone wrong) would leave every computer without snippets, and set
        # and remove refusing there (#4749): it stays on the computer it was made on, said in `nightdrive hub status`
        return snippets_merge.problem(data) if path == NAME else None

    def locked(self):
        # The command's flock (snippets: editing()); counted when taken again inside, so the rule's own methods may
        return file_lock.hold(folder() / (NAME + ".lock"), busy="snippets.json is being changed: try again.")

    def watcher(self):
        return tree_watch.FolderWatcher(self.root())
