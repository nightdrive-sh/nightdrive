#!/usr/bin/env python3
"""A save to Drafts that Mail doesn't hear the end of (#5049): Quickshell's reload, or Mail killed, while notmuch is
still filing the copy. One message has one draft all the same, and one sent has none. Mail itself, offscreen, with a
made-up account and server (writing_app.py). Run it with `.github/ci/check.py --test`."""

import fcntl
import json
import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from writing_app import Mail, waituntil  # noqa: E402

NEW = 'win.compose("new", null, {to: "a@example.com", subject: "Hi"}); composeWin.composer.bodyEdit.text = "First"; 0'
SEND = "composeWin.composer.send(composeWin.composer.fields()); 0"
SAVE = "composeWin.autosave.save(); 0"
KEEP = "composeWin.composer.save(composeWin.composer.fields(), false); 0"       # ⌘S
THROW = "composeWin.composer.escPressed(); composeWin.composer.escPressed(); 0"
IDLE = "!composeWin.autosave.busy"


@unittest.skipUnless(all(map(shutil.which, ("qs", "notmuch", "openssl", "jq"))), "needs qs, notmuch, openssl and jq")
class CutOff(unittest.TestCase):
    def setUp(self):
        self.m = Mail()
        self.addCleanup(self.m.close)
        # Says that the filing has begun, once it knows how long it is held back: said before, quick() could take the
        # time away first on a slow machine, and nothing was held (#6214)
        self.m.stub("notmuch", '#!/bin/bash\nheld=$(cat "$(dirname "$0")/$1.slow" 2>/dev/null)\n'
                    f'echo "$1" >> {self.m.dir}/ran\nsleep "${{held:-0}}"\nexec {shutil.which("notmuch")} "$@"\n')
        self.m.start()
        self.m.js(NEW)

    def begun(self, save=SAVE, seconds=3.5):
        """A save whose filing takes a while, and is under way"""
        self.m.slow("insert", seconds)
        before = self.inserts()
        self.m.js(save)
        self.m.wait(lambda: self.inserts() > before, "not begun")
        self.m.quick()

    def inserts(self):
        ran = self.m.dir / "ran"
        return ran.read_text().split("\n").count("insert") if ran.exists() else 0

    def write(self, text):
        self.m.js(f"composeWin.composer.bodyEdit.text = {json.dumps(text)}; 0")

    def saved(self, save=SAVE):
        self.m.js(save)
        self.m.until(IDLE + " && composeWin.composer.draftId !== ''")

    def reload(self):
        self.m.js("Qt.callLater(() => Quickshell.reload(false)); 0")
        time.sleep(1.5)
        self.m.until("composeWin.visible && win.accounts.length === 2")

    def kill(self):
        self.m.proc.kill()
        self.m.proc.wait()

    def rests(self):
        """Nothing is being filed (a save goes on without its Mail, and holds the lock on Drafts until the copies before
        it are gone: filing.py), and a Mail that runs has nothing under way"""
        try:
            with open(self.m.home / ".local/state/nightdrive/mail-drafts.lock") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        except FileNotFoundError:
            pass
        if self.m.proc.poll() is not None:
            return True
        try:
            return self.m.js("composeWin.autosave.idle && !outbox.jobs.length && !writer.throwing.length")
        except AssertionError:          # in the middle of a reload
            return False

    def drafts(self, *bodies):
        """What is in Drafts once everything under way has ended, and nothing more has begun for a while"""
        end = time.monotonic() + waituntil.HANG
        still = time.monotonic()
        while time.monotonic() - still < 2.5:
            if not self.rests():
                still = time.monotonic()
            self.assertLess(time.monotonic(), end, "it never rested\n" + self.m.tail())
            time.sleep(0.1)
        self.assertEqual([b.strip() for b in self.m.bodies("Drafts")], list(bodies))

    def test_reload_during_the_first_save(self):
        self.begun()
        self.reload()
        self.write("Second")
        self.m.js(SAVE)
        self.m.until(IDLE)
        self.drafts("Second")

    def test_reload_during_a_later_save(self):
        """The copy before is still there too, as the save that was to take it away was cut off."""
        self.saved()
        self.write("Second")
        self.begun()
        self.reload()
        self.write("Third")
        self.m.js(SAVE)
        self.m.until(IDLE)
        self.assertFalse(self.m.js("composeWin.autosave.gone"))
        self.drafts("Third")

    def test_written_back_after_the_reload(self):
        """The text is again what was last known saved, but the copy cut off has another."""
        self.saved()
        self.write("Second")
        self.begun()
        self.reload()
        self.write("First")
        self.m.js("composeWin.visible = false; 0")
        self.m.until("outbox.jobs.length === 0")
        self.drafts("First")

    def test_reload_and_sent(self):
        self.begun()
        self.reload()
        self.m.js(SEND)
        self.m.wait(lambda: self.m.smtp.got, "it never went")
        self.drafts()
        self.assertEqual(self.m.smtp.began, 1)

    def test_reload_and_thrown_away(self):
        self.begun()
        self.reload()
        self.m.js(THROW)
        self.drafts()

    def test_saved_by_the_user_and_thrown_away(self):
        """⌘S keeps its copy, over a reload too."""
        self.begun(KEEP)
        self.reload()
        self.m.js(THROW)
        self.drafts("First")

    def test_thrown_away_during_a_save_and_reload(self):
        self.saved()
        self.write("Second")
        self.begun()
        self.m.js(THROW.replace("; 0", "; Qt.callLater(() => Quickshell.reload(false)); 0"))
        self.drafts()
        self.m.until("writer.throwing.length === 0")

    def test_saved_by_the_user_and_thrown_away_during_the_next_save(self):
        """The save while writing has replaced ⌘S's copy: it stays in its place."""
        self.begun(KEEP, 3)
        self.reload()
        self.write("First, and more")
        self.begun(SAVE, 3)
        self.m.js(THROW)
        self.drafts("First, and more")

    def test_esc_twice_on_a_saved_message(self):
        """Esc closes and saves one the user has saved. The second of two pressed while Mail was busy comes to the window
        already closed, and saved it again beside the first (#6214): in CI, where AutoSave got in before the test."""
        self.saved(KEEP)
        self.write("First, and more")
        self.begun(SAVE, 3)
        self.m.js(THROW)
        self.drafts("First, and more")

    def test_sent_twice(self):
        """Ctrl+Enter pressed twice while Mail was busy sends one message."""
        self.m.js(SEND.replace("; 0", "; ") + SEND)
        self.m.wait(lambda: self.m.smtp.got, "it never went")
        self.drafts()
        self.assertEqual(self.m.smtp.began, 1)

    def test_reload_during_a_save_and_killed(self):
        """The save goes on over both, so nobody is needed to take the copy before away."""
        self.saved()
        self.write("Second")
        self.begun()
        self.reload()
        self.kill()
        self.drafts("Second")

    def test_sent_during_a_save_and_killed(self):
        self.begun()
        self.m.js(SEND)
        self.kill()
        self.m.start()
        self.m.wait(lambda: self.m.smtp.got, "it never went")
        self.drafts()
        self.assertEqual(self.m.smtp.began, 1)

    def test_closed_during_a_save_and_killed(self):
        self.begun()
        self.write("Second")
        self.m.js("composeWin.visible = false; 0")
        self.kill()
        self.m.start()
        self.m.until("outbox.jobs.length === 0")
        self.drafts("Second")

    def test_a_save_after_a_failed_one(self):
        """Without a reload nothing is left to look for: a save that answered is done with."""
        real = (self.m.bin / "notmuch").read_text()
        self.m.stub("notmuch", "#!/bin/bash\n[[ $1 == insert ]] && exit 1\nexec %s \"$@\"\n" % shutil.which("notmuch"))
        self.m.js(SAVE)
        self.m.until(IDLE)
        self.assertEqual(self.m.js("composeWin.composer.copies.length"), 0)
        self.m.stub("notmuch", real)
        self.saved()
        self.assertEqual(self.m.js("composeWin.composer.copies.length"), 0)
        self.drafts("First")


if __name__ == "__main__":
    unittest.main()
