"""The rule for recordings made on the phone or tablet with Companion (apps.py, #5511): the Hub's `recorder-in`
collection, here ~/.local/state/recorder/incoming (Recorder's incoming.py), each device's DEVICE/NAME.m4a.

- Synced where Recorder is (recorder_rule.wanted): a computer with Recorder takes the phone's recordings in.
- A recording pulled here is taken into Recorder at once (after_pull starts `incoming.py import` on its own, so the
  sync doesn't wait for ffmpeg): NAME.wav in the recordings' folder, which the `recorder` collection carries to the
  others, and the m4a removed, which the next sync sends as a deletion. That deletion is what tells the phone its
  recording was taken.
- Of two computers that pulled it, one takes it in: the one whose claim (DEVICE/NAME.claim, recorder_claim.py,
  written by the import) the Hub took first. The other's m4a waits for that one's deletion. Claims aren't accepted
  here, so never pulled.
- One still waiting after a sync (ffmpeg missing then, an import cut off) is tried again every LEFT_EVERY.
- Nothing to merge: the phone writes each file once. One deleted elsewhere was taken in by another computer, so it is
  unlinked, not kept in the Hub's trash folder; the folder emptied by the import is the usual state, not held.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import apps
import recorder_rule
import tree_watch

REPO = Path(__file__).resolve().parents[3]       # resolve(): ~/.config/hub is a link
INCOMING_PY = REPO / "plugins/recorder/lib/incoming.py"
LOG = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "recorder/incoming.log"
FILES = re.compile(r"[^/.][^/]*/[^/.][^/]*\.m4a")
LEFT_EVERY = 15 * 60     # seconds: how often a recording still waiting after a sync (no ffmpeg then, an import cut
                         # off) is tried again without a new one coming


def root():
    state = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return Path(os.environ.get("RECORDER_INCOMING") or state / "recorder/incoming")


def wanted():
    return recorder_rule.wanted()


def start_import():
    """`incoming.py import` as a process of its own, its output in the log: ffmpeg and a transcription's start take
    seconds, which the sync (and the other apps behind it) shouldn't wait for."""
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as log:
        subprocess.Popen([sys.executable, str(INCOMING_PY), "import"], start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd="/")


class RecorderInRule(apps.Rule):
    name = "recorder-in"
    holds_emptied = False
    guards_deletions = False        # the import empties it: 21 taken in at once are no accident (#5511)

    def root(self):
        return str(root())

    def accept(self, path):
        return bool(FILES.fullmatch(path))

    def watcher(self):
        return tree_watch.Watcher(self.root())

    def after_pull(self, paths):
        if any(self.accept(p) for p in paths):
            self.start()
        return []

    def after_sync(self):
        """One left waiting (ffmpeg missing then, the computer shut down while it ran) is tried again now and then."""
        stamp = LOG.with_name("incoming.tried")
        try:
            if time.time() - stamp.stat().st_mtime < LEFT_EVERY:
                return
        except OSError:
            pass
        root_dir = root()
        if root_dir.is_dir() and any(self.accept(str(p.relative_to(root_dir))) for p in root_dir.glob("*/*.m4a")):
            self.start()
            try:
                stamp.touch()
            except OSError:
                pass

    def start(self):
        try:
            start_import()
        except OSError:
            pass        # the next sync, or Companion's next upload, starts it again

    def put_away(self, path):
        try:
            os.unlink(self.full(path))
        except FileNotFoundError:
            pass
        self.tidy(path)
