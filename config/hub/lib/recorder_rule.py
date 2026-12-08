"""Recorder's rule for the Hub (apps.py, #3400): its folder (~/Recordings, or the one Recorder's settings name), each
recording NAME.wav with its transcript NAME.txt beside it.

- A recording never changes once saved, and it is big: it goes in pieces and is fetched as it comes, going on after
  a break (sync_big.py, transfer.py). Only saved recordings are in the folder: one being made is pieces in
  ~/.local/state/recorder/session, and the WAV is written as NAME.wav.part and renamed when whole (wav.join), so a
  recording is never synced half made. Exports (.mp3, …) stay on their computer: they can be made again.
- Two different recordings of one name (made on two computers at the same minute under the same name): the Hub's
  takes the name, this computer's and its own transcript become "NAME (host)", whichever of the two comes first. A
  transcript made on both computers of the same recording: the Hub's in place, this one's in the Hub's conflicts
  folder.
- A recording deleted on another computer goes to the trash Files uses (freedesktop.org's, restore puts it back).
"""
import os
from pathlib import Path

import apps
import nfc
import settings
import tree_watch

REPO = Path(__file__).resolve().parents[3]       # resolve(): ~/.config/hub is a link
RECORDER_LIB = REPO / "plugins/recorder/lib"
FILES_LIB = REPO / "plugins/files/lib"
# The plugins the desktop has on, one id a line (bin/nightdrive.d/plugins.sh › plugins_installed)
PLUGINS_ON = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "nightdrive/plugins"
KINDS = (".wav", ".txt")

recordings = apps.plugin_module(RECORDER_LIB, "recordings")
trash = apps.plugin_module(FILES_LIB, "trash")


def wanted():
    """Whether this computer syncs Recorder: the plugin is on; on a computer without the desktop's list (a test's
    home), whether there is a recordings folder."""
    try:
        return "recorder" in PLUGINS_ON.read_text().split()
    except OSError:
        return recordings.settings.recordings_dir().is_dir()


class RecorderRule(apps.Rule):
    name = "recorder"

    def root(self):
        return str(recordings.settings.recordings_dir())

    def accept(self, path):
        # One folder, no deeper, as Recorder lists it; .wav.part (being written) and exports aren't recordings
        return "/" not in path and not path.startswith(".") and path.endswith(KINDS)

    def watcher(self):
        return tree_watch.Watcher(self.root())

    def item(self, path):
        # A recording and its transcript are one: deleting the last recording isn't a folder emptied (root_check.py)
        return os.path.splitext(path)[0]

    def keep_both(self, path, data):
        folder = Path(self.root())
        if path.endswith(".wav"):
            # A recording under the big file's size (a few minutes) gets the same as a big one: a name of its own
            return self.keep_file(path)
        stem = path[:-len(".txt")]
        if path.endswith(".txt") and (folder / (stem + ".wav")).exists() and self.ours(stem + ".wav"):
            # The transcript of a recording made here that the Hub doesn't know: the Hub has a recording of this name
            # too, whose transcript came first. This one waits under the name its recording gets (keep_file)
            new = self.copy_name(stem) + ".txt"
            settings.write_atomic(folder / new, data)
            return new
        return super().keep_both(path, data)

    def copy_name(self, stem):
        """"NAME (host)", or with (2) … after it: the first name no recording has. Its transcript may be there
        already, kept by keep_both before the recording's own conflict came."""
        folder = Path(self.root())
        base = "%s (%s)" % (stem, apps.host())
        name, n = base, 1
        while (folder / (name + ".wav")).exists():
            n += 1
            name = "%s (%d)" % (base, n)
        return name

    def keep_file(self, path):
        if not path.endswith(".wav"):
            return super().keep_file(path)
        folder = Path(self.root())
        stem = path[:-len(".wav")]
        new = self.copy_name(stem)
        os.rename(folder / path, folder / (new + ".wav"))
        txt = folder / (stem + ".txt")
        if txt.exists() and not (folder / (new + ".txt")).exists() and self.ours(stem + ".txt"):
            # Its transcript goes with it, unless it came from the Hub (the Hub's recording's own)
            os.rename(txt, folder / (new + ".txt"))
        return new + ".wav"

    def nfc_names(self, paths):
        # A recording's files are one by their name: the WAV, its transcript and its exports get the same new one
        folder, out = Path(self.root()), {}
        for stem in dict.fromkeys(os.path.splitext(p)[0] for p in paths if nfc.nfc(p) != p):
            exts = [e for e in KINDS + recordings.EXPORTS if (folder / (stem + e)).is_file()]
            # A transcript alone may go to the recording that has the NFC name already
            avoid = KINDS + recordings.EXPORTS if ".wav" in exts else exts
            base = new = nfc.nfc(stem)
            n = 1
            while any((folder / (new + e)).exists() or new + e in out.values() for e in avoid):
                n += 1
                new = "%s (%d)" % (base, n)
            out.update({stem + e: new + e for e in exts})
        return out

    def put_away(self, path):
        try:
            trash.trash_one(self.full(path))
        except (trash.Refused, OSError):        # OSError: a trash that can't be written (a long name fits, #4720)
            super().put_away(path)      # the Hub's own trash folder, as any app's
