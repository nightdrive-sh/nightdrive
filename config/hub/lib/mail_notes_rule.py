"""Mail's notes' rule for the Hub (apps.py, #5672): ~/.local/share/nightdrive/mail-notes, your own notes on messages
(plugins/mail/lib/notestore.py), a file each, kept by the message's Message-ID, so a note shows under its message on
every computer that has the mail.

- Notes written on two computers are two files, on the same message too: only one note edited on both meets here.
  When only one side changed its text, that text stays. Two different texts are both kept, as Mail does when a note
  was changed while you edited it (mailnotes.change): the Hub's in its place, this computer's as a note of its own
  under the same message. The copy's id comes from the note and the text, so a sync that broke off and is made again
  doesn't leave a second one.
- The sync reads and writes under Mail's own lock, and the files are private (mode 600), as Mail writes them.
- A file that isn't a note (cut off, edited by hand) is neither sent nor taken: `nightdrive hub status` says so.
- A note deleted on another computer goes to the Hub's trash here (the default). The last one deleted empties the
  folder on purpose, so that isn't held.
- Synced where Mail is on, or once the folder is there. The Hub's Ask copy doesn't sync it (apps.ONLY_APPS).
"""
import hashlib
import os
from datetime import datetime
from pathlib import Path

import apps
import tree_watch

REPO = Path(__file__).resolve().parents[3]       # resolve(): ~/.config/hub is a link
# The plugins the desktop has on, one id a line (bin/nightdrive.d/plugins.sh › plugins_installed)
PLUGINS_ON = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/plugins"

store = apps.plugin_module(REPO / "plugins/mail/lib", "notestore")
file_lock = apps.plugin_module(REPO / "plugins/tasks/lib", "file_lock")


def wanted():
    try:
        if "mail" in PLUGINS_ON.read_text().split():
            return True
    except OSError:
        pass
    return store.root().is_dir()


def note_of(path):
    return path.removesuffix(".json")


def newest(a, b):
    """(the older, the newer) by when they were edited; the same moment: as given"""
    return (b, a) if datetime.fromisoformat(a["updated"]) > datetime.fromisoformat(b["updated"]) else (a, b)


class MailNotesRule(apps.Rule):
    name = "mail-notes"
    merges_without_base = True      # the same text on both sides needs no agreed version
    holds_emptied = False
    flat = True
    private = True

    def root(self):
        return str(store.root())

    def accept(self, path):
        return path.endswith(".json") and bool(store.NOTE_ID.fullmatch(note_of(path)))

    def keeps_base(self, path):
        return self.accept(path)

    def merge(self, path, base, mine, theirs):
        m, t = store.parse(mine, note_of(path)), store.parse(theirs, note_of(path))
        b = store.parse(base, note_of(path)) if base is not None else None
        if m and not t:
            return mine     # the Hub's isn't a note (refuses): this side's goes over it, as the Hub keeps every version
        if not m:
            return None
        if m["text"] == t["text"]:
            older, newer = newest(m, t)
        elif b and m["text"] == b["text"]:
            older, newer = m, t
        elif b and t["text"] == b["text"]:
            older, newer = t, m
        else:
            return None
        both = {**older, **newer}       # a field only one side's version of Mail knows stays
        return theirs if both == t else store.dump(both).encode("utf-8")

    def keep_both(self, path, data):
        note = store.parse(data, note_of(path))
        if not note:
            return super().keep_both(path, data)
        with self.locked():
            n = 0
            while True:
                mark = hashlib.sha256(("%s\0%s\0%d" % (note["id"], note["text"], n)).encode("utf-8")).hexdigest()[:8]
                copy = {**note, "id": note["id"][:-8] + mark}
                place = store.place(copy["id"])
                if not place.exists():
                    store.write(copy)
                    break
                there = store.read(place)
                if there and there["text"] == note["text"]:
                    break       # kept already, by a sync that broke off
                n += 1          # that copy was edited since: this text needs one of its own
        return copy["id"] + ".json"

    def refuses(self, path, data):
        return None if store.parse(data, note_of(path)) else "it isn't a note Mail can read"

    def locked(self):
        # Mail's own flock (notestore.locked), here counted when taken again inside. The folder first, as Mail makes
        # it: the lock would make it open to others
        store.root().mkdir(parents=True, exist_ok=True, mode=0o700)
        return file_lock.hold(store.root() / store.LOCK, busy="Mail's notes are being changed: try again.")

    def watcher(self):
        return tree_watch.FolderWatcher(self.root())
