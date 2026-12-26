"""Reminders' rule for the Hub (apps.py, #5733): ~/.local/share/nightdrive/remind-hub, what the reminders' service on
the Hub's machine (config/hub/rules) needs to tell them on the phone while this computer is off. The files, and who
writes which, are config/signals/remind_hub.py's.

- Always synced, as there is nothing in it until `nightdrive hub setup … rules on` puts service.json there, which is how
  the other computers hear of it: each then writes its own waiting reminders and phones (after_pull, in the same sync).
- Every file has one writer, so the cautious default is enough for a conflict that can't happen; a file deleted
  elsewhere just goes: none is the only copy of anything. Reminders go in and out all day, so neither an emptied
  folder nor many deletions are held.
- Push keys and the reminders' text: written mode 600 (private).
- A lock of its own (own_lock): a recording's upload holds the others' for minutes, and by then the Hub has told what
  this computer told already.
- after_sync does the phone's answers here (`remind answers`), and its arrivals and leavings (`places phone hub`,
  #5790), each in a process of its own, as their modules are the desktop's, not the Hub client's.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import apps
import manifest as mf
import tree_watch

CONFIG = Path(__file__).resolve().parents[2]
REMIND = CONFIG / "hypr/scripts/remind"
PLACES = CONFIG / "hypr/scripts/places"
NAME = r"[A-Za-z0-9_-]{1,64}"           # phones.HOST, phones.REMIND_ID
FILES = re.compile(r"service\.json|(push|came)/%s\.json|(waiting|sent|answers|places|rules|ran)/%s/%s\.json" % (NAME, NAME, NAME))
TIMEOUT = 60


def remind_hub():
    """The desktop's side of the folder, imported when used: its folder's modules stay last on the path."""
    signals = str(CONFIG / "signals")
    if signals not in sys.path:
        sys.path.append(signals)
    import remind_hub as r
    return r


class RemindRule(apps.Rule):
    name = "remind"
    private = True
    holds_emptied = False
    guards_deletions = False
    own_lock = True
    leaving = False         # cli.leave_reminders: nothing is put back in the folder

    def remind_hub(self):
        return remind_hub()

    def root(self):
        return remind_hub().folder()

    def accept(self, path):
        return bool(FILES.fullmatch(path))

    def watcher(self):
        return tree_watch.Watcher(self.root())

    def put_away(self, path):
        try:
            os.unlink(self.full(path))
        except FileNotFoundError:
            pass
        self.tidy(path)

    def forget(self):
        """The Hub left, or another one joined in its place (the caller has the lock): the folder goes with what was
        synced of it, all of it from that Hub or made anew from the rules. Kept, it would take the other computers'
        reminders to the next Hub, whose service then tells what they told or cancelled long ago. The manifest goes
        too, or joining the same Hub again would take what is gone here for deletions and turn the service off for
        every computer."""
        shutil.rmtree(self.root(), ignore_errors=True)
        mf.Manifest(self.name).path.unlink(missing_ok=True)

    def after_pull(self, paths):
        if "service.json" in paths and not self.leaving:
            remind_hub().refresh()
        return []

    def after_sync(self):
        if self.leaving:
            return
        r = remind_hub()
        r.refresh()
        if r.on() and r.ids("answers"):
            self.hand_on(REMIND, "answers")
        if r.ids("places"):         # after the answers: an arrival may bring a reminder one of them put off
            self.hand_on(PLACES, "phone", "hub")
        try:
            r.show_told()
        except Exception as e:      # noqa: BLE001: the sync itself went
            print("remind: %r" % e, file=sys.stderr, flush=True)

    @staticmethod
    def hand_on(script, *args):
        p = subprocess.run([str(script), *args], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           timeout=TIMEOUT)
        if p.returncode:
            print("%s %s: %s" % (script.name, args[0], p.stderr.strip()[-300:]), file=sys.stderr, flush=True)
