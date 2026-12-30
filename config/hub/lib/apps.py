"""The collections this client syncs, and each one's rule for what the sync can't settle by itself.

The Hub only carries files and refuses a write made without seeing the latest version (protocol.md); what to do then
is the app's to say, because only the app knows its files (#3391 › Ristiriidat). A rule answers these:

- root(): the folder the collection is in on this computer;
- accept(path): which files under it belong to the collection;
- merge(path, base, mine, theirs): both sides edited the file since they last agreed (base): one file with both
  sides' changes, or None when the app can't merge it; keeps_base(path) says which files it merges, so the sync
  keeps their agreed version (bases.py). Without an agreed version (a first sync) it isn't asked, and both are kept,
  unless merges_without_base: then base is None (Deck: two shelves kept before joining become one);
- keep_both(path, data): an edit made here lost the race to the Hub's and couldn't be merged: keep this side too,
  so nothing is lost; keep_file(path) the same for a big file (sync_big.py), moved rather than read;
- put_away(path): the file was deleted on another device: move it out of the app's sight, never unlink it;
- moved(path, old, candidates), carry(path, to, edit, old), moved_away(path, to): a rename, which the Hub sees as a
  new file and a deletion (Notes: a note's file follows its title). moved finds the file whose content was `old` among
  the paths one side made since the last sync; carry puts the other side's edit of the old name there; moved_away lets
  the old name go once its content is in the new one. The default knows no renames (a task's name never changes);
- locked(): held while the sync looks at a file here and writes over it, so an app that reads a file, changes it and
  writes it back under the same lock (Tasks, #4691) neither loses the Hub's version nor has its own lost. Never held
  while the Hub is asked. Taken again inside it (the rule's own methods), it must not wait for itself. The default is none;
- begin(): run first in every sync. Returns the paths whose file was lost here and made anew since: what was agreed of
  them is forgotten, so the Hub's is merged in instead of written over (Podcasts' queue). The default: none;
- after_pull(paths): what to change in the files a sync just fetched before it sends this computer's changes (Tasks:
  a task's number, #4072); returns the paths it changed. The default changes nothing;
- nfc_names(paths), relink(moves): files whose names the Hub refuses for their spelling (macOS's NFD) get their NFC names
  before they are sent (nfc.py): what each is called then, and the new names written where the app names its files;
- sends_deletions: False for a folder whose files this computer never deletes on purpose (the settings' bundles: the
  other machines' own): a file gone here is fetched from the Hub again instead of deleted there; deletes(path) says it
  for one file (Podcasts: only what was unsubscribed from);
- holds_emptied: whether the sync holds the deletions of a folder left with none of its files (root_check.py): True
  for a folder the person chooses (a disk not mounted leaves an empty mount point), False for an app's own folder that
  the app itself empties (Tasks' last list deleted); item(path): what the person sees as one, for that count (the
  last one deleted is never held): a file by default, a recording with its transcript in Recorder;
- own_lock: True for a small folder that can't wait for the others' big uploads: `sync --only` of it runs beside a whole
  sync (cli.sync_beside);
- guards_deletions: whether many deletions at once (more than sync.DELETE_GUARD and half the files) wait for
  `--allow-deletes`: True for the person's files, False for a queue the app empties itself (the phone's recordings,
  taken in by Recorder, #5511);
- after_sync(): what to do once a sync went through (the phone's recordings that wait to be taken in). The default:
  nothing;
- watcher(): an inotify watch on the app's folder for `nightdrive hub live` (live.py), or None: then its changes go
  with the timer's sync; waiting(): whether the app has a change that isn't in the collection's folder yet, where the app
  keeps its files elsewhere and the sync brings them there (Reader). The default: never;
- flat: the collection's files are in its folder itself, and the folders under it are none of its business (Snippets'
  file among the desktop's own settings): the scan doesn't go into them;
- refuses(path, data): why a file's content mustn't go to the Hub or come from it (Snippets': a file the app can't
  read, which would leave every computer without its snippets), or None (the default): such a file is skipped and said
  so in the status, this computer's own staying as it is;
- private: its files may hold what others shouldn't read (Snippets'), so the sync writes them mode 600, here and in
  its own state folder.

Rule is the cautious default every app starts from: the other side of a conflict and a deleted file go to the state
folder (settings.kept_dir), where they wait for a person. An app with a better answer overrides it (tasks_rule.py).
"""
import contextlib
import importlib
import os
import shutil
import socket
import sys
import time

import client as hubclient
import nfc
import settings
import trouble

ONLY_APPS = "NIGHTDRIVE_HUB_APPS"     # space-separated collections: the most this computer syncs (rules)


def host():
    """This computer's short name, for a copy's name: which device's version it is."""
    # NIGHTDRIVE_HOST: the Hub's Ask Claude names its copy "hub" (config/hub/ask, #4421)
    return os.environ.get("NIGHTDRIVE_HOST") or socket.gethostname().split(".")[0] or "this computer"


def safe_path(path):
    """Whether a path from the Hub may name a file under a collection's folder: "/"-separated names, none empty, hidden
    (".", "..", ".bashrc") or with a NUL. The protocol refuses such names, so only a hostile or broken Hub sends one
    (#4347); a hidden one would be skipped by the scan anyway (manifest.scan)."""
    return isinstance(path, str) and all(s and not s.startswith(".") and "\0" not in s for s in path.split("/"))


def free_path(path):
    """path itself, or path with .2, .3 … before its suffix when that name is taken: a put-aside file never replaces
    another."""
    if not os.path.lexists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.lexists("%s.%d%s" % (stem, n, ext)):
        n += 1
    return "%s.%d%s" % (stem, n, ext)


class Rule:
    name = None
    merges_without_base = False
    holds_emptied = True
    sends_deletions = True
    guards_deletions = True
    flat = False
    private = False
    own_lock = False

    def root(self):
        raise NotImplementedError

    def accept(self, path):
        return True

    def keeps_base(self, path):
        return False

    def watcher(self):
        return None

    def waiting(self):
        return False

    def deletes(self, path):
        """Whether path, gone here, is deleted on the Hub; else it is fetched again (sends_deletions)."""
        return self.sends_deletions

    def item(self, path):
        return path

    def merge(self, path, base, mine, theirs):
        """bytes with both sides' changes, or None: then keep_both. The default merges nothing."""
        return None

    def forget(self):
        """Before the first sync with a Hub, under the collection's lock (own_lock only): what is here of another one goes."""

    def locked(self):
        return contextlib.nullcontext()

    def refuses(self, path, data):
        """Why data mustn't be sent as path or written there from the Hub, or None. The default takes anything."""
        return None

    def deletion_wins(self, path):
        """Whether path's deletion on one side wins over an edit of it on the other (the sync's rule is that an edit
        wins and brings the file back). The default: never."""
        return False

    def goes_with(self, path):
        """The path whose deletion here takes path with it (an Inbox message's file goes with its message.json), so a
        file new from elsewhere isn't fetched into what was deleted here; None: path goes on its own (the default)."""
        return None

    def begin(self):
        return []

    def after_pull(self, paths):
        return []

    def after_sync(self):
        pass

    def moved(self, path, old, candidates):
        """Of candidates (paths new on one side), the one that is path's content `old` under another name, or None."""
        return None

    def carry(self, path, to, edit, old):
        """Puts `edit`, the other side's edit of path made before it knew of the move, into `to`; False when `to` was
        changed too, and then both are kept as without a move."""
        return False

    def moved_away(self, path, to):
        """path, its content in `to` now (moved there), goes here. The default puts it away as a deletion."""
        self.put_away(path)

    def nfc_names(self, paths):
        """{path: new path} for those of paths whose names aren't NFC; no new path is one that is there."""
        return nfc.names(self.root(), paths)

    def relink(self, moves):
        """The files were renamed ({old path: new path}): the app's own mentions of them follow. The default has none."""

    def full(self, path):
        """The file's place here. Every path the sync touches comes through this, so a name from the Hub that would leave
        the folder is never written there (#4347): a bad one (safe_path) stops the sync, and one that a link inside the
        folder leads out is skipped (trouble.Outside)."""
        root = self.root()
        if not safe_path(path):
            raise hubclient.protocol_error("%.80r isn't a path inside %s" % (path, self.name))
        full, real = os.path.join(root, *path.split("/")), os.path.realpath(root)
        if os.path.commonpath([real, os.path.realpath(full)]) != real:
            raise trouble.Outside("a link here leads it out of the folder")
        return full

    def keep_both(self, path, data):
        """Keeps `data` (this computer's side) in the state folder. Returns None: no new file in the collection to
        send, the Hub's side is the one in its place."""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = settings.kept_dir("conflicts", self.name) / ("%s (%s %s)" % (path, host(), stamp))
        settings.write_atomic(free_path(str(dest)), data, private=self.private)
        return None

    def ours(self, path):
        """Whether the file here is this computer's own, not agreed with the Hub: the sync puts its own answer here
        (Sync.ours). Recorder's transcript goes with its recording to a name of its own only then."""
        return True

    def keep_file(self, path):
        """keep_both for a big file (sync_big.py), which is moved rather than read: this side goes to the state
        folder, or under a name of its own in the collection (returned, to be sent). The Hub's then takes path."""
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = free_path(str(settings.kept_dir("conflicts", self.name) / ("%s (%s %s)" % (path, host(), stamp))))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.move(self.full(path), dest)
        return None

    def put_away(self, path):
        dest = free_path(str(settings.kept_dir("trash", self.name) / path))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.move(self.full(path), dest)
        self.tidy(path)

    def tidy(self, path):
        """Folders the file was in that are empty now go too (a list deleted elsewhere); the root stays."""
        root = os.path.realpath(self.root())
        d = os.path.dirname(os.path.realpath(self.full(path)))
        while d != root and d.startswith(root + os.sep):
            try:
                os.rmdir(d)
            except OSError:
                return      # not empty (or not ours to remove)
            d = os.path.dirname(d)


def plugin_module(lib, name):
    """Imports `name` from a plugin's lib folder with that folder's own modules. Tasks, Notes and Files each have
    modules of the same names (store.py, trash.py), which one process can't hold under one name: the folder's are taken
    out of sys.modules again once imported, so the next plugin's `import store` finds its own, and the module keeps the
    ones it imported. So such a module mustn't import its own folder's modules later, inside a function."""
    lib = str(lib)
    own = {f[:-3] for f in os.listdir(lib) if f.endswith(".py")}
    saved = {k: sys.modules.pop(k) for k in own if k in sys.modules}
    sys.path.insert(0, lib)
    try:
        return importlib.import_module(name)
    finally:
        sys.path.remove(lib)
        for k in own:
            sys.modules.pop(k, None)
        sys.modules.update(saved)


def rules():
    """{collection: rule} of the apps this computer has: Tasks (#3395) and Snippets (#4575) always, Notes (#3399), Inbox
    (#3513), Recorder (#3400) with the phone's recordings (#5511) and Deck (#3412) where they are on, the settings'
    bundles once `nightdrive sync join` ran (#3359), Chat's shared files once Chat made their folder (#5164), Studio's songs
    for listening (#5328), Mail's notes (#5672), Podcasts (#5739), Maps' favourites (#5932) and Reader (#6375). The reminders for the phone always, though nothing
    is in them until `hub setup … rules on` (#5733)."""
    import chat_rule
    import deck_rule
    import inbox_rule
    import mail_notes_rule
    import maps_rule
    import notes_rule
    import podcasts_rule
    import reader_rule
    import recorder_in_rule
    import recorder_rule
    import remind_rule
    import settings_rule
    import snippets_rule
    import studio_rule
    import tasks_rule
    found = [tasks_rule.TasksRule(), snippets_rule.SnippetsRule(), remind_rule.RemindRule()]
    for mod, cls in ((notes_rule, "NotesRule"), (inbox_rule, "InboxRule"), (recorder_rule, "RecorderRule"),
                     (recorder_in_rule, "RecorderInRule"), (deck_rule, "DeckRule"), (settings_rule, "SettingsRule"),
                     (chat_rule, "ChatRule"), (studio_rule, "StudioRule"), (mail_notes_rule, "MailNotesRule"),
                     (podcasts_rule, "PodcastsRule"), (maps_rule, "MapsRule"),
                     (reader_rule, "ReaderRule")):
        if mod.wanted():
            found.append(getattr(mod, cls)())
    # A copy that isn't a person's computer names the apps it syncs at most (the Hub's Ask: config/hub/ask/turn.py):
    # Snippets, which every desktop has, would otherwise go to it too, and so would anything it wrote there
    only = os.environ.get(ONLY_APPS)
    if only is not None:
        found = [r for r in found if r.name in only.split()]
    return {r.name: r for r in found}
