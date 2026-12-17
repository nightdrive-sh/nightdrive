#!/usr/bin/env python3
"""A message that couldn't be sent nor saved in Drafts, opened in the writing window again (#5047): the outbox's file is
its only copy until it is saved, so Mail killed meanwhile must not lose it, nor send it twice. Mail itself, offscreen,
with a made-up account and server (writing_app.py). Run it with `.github/ci/check.py --test`."""

import json
import shutil
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from writing_app import Mail  # noqa: E402

NEW = 'win.compose("new", null, {to: "a@example.com", subject: "Hi"}); composeWin.composer.bodyEdit.text = "All I wrote"; 0'
SEND = "composeWin.composer.send(composeWin.composer.fields()); 0"
OPEN = "outbox.open(outbox.failedJob)"
BODY = "composeWin.composer.bodyEdit.text"


@unittest.skipUnless(all(map(shutil.which, ("qs", "notmuch", "openssl", "jq"))), "needs qs, notmuch, openssl and jq")
class Reopened(unittest.TestCase):
    def setUp(self):
        self.m = Mail()
        self.addCleanup(self.m.close)
        self.box = self.m.home / ".local/state/nightdrive/mail-outbox"
        self.real = (self.m.bin / "notmuch").read_text()
        self.m.start()

    def drafts_work(self, yes):
        self.m.stub("notmuch", self.real if yes else
                    "#!/bin/bash\n[[ $1 == insert ]] && exit 1\nexec %s \"$@\"\n" % shutil.which("notmuch"))

    def refused(self):
        """Sent, refused, and not saved in Drafts either"""
        self.m.smtp.refuse = True
        self.drafts_work(False)
        self.m.js(NEW)
        self.m.js(SEND)
        self.m.until("outbox.failedJob !== null")
        self.assertFalse(self.m.js("outbox.failedJob.kept"))
        self.assertEqual(self.m.smtp.began, 1)
        self.m.smtp.refuse = False

    def refused_over_a_draft(self):
        """The same, with an older version of it in Drafts; Drafts work again"""
        self.m.js(NEW.replace("All I wrote", "Old"))
        self.m.js("composeWin.autosave.save(); 0")
        self.m.until("composeWin.composer.draftId !== '' && !composeWin.autosave.busy")
        self.m.smtp.refuse = True
        self.drafts_work(False)
        self.write("Newer")
        self.m.js(SEND)
        self.m.until("outbox.failedJob !== null")
        self.drafts_work(True)

    def kill(self):
        self.m.proc.kill()
        self.m.proc.wait()

    def again(self):
        """The next Mail, once it has read what the outbox holds"""
        self.m.start()
        time.sleep(2)

    def found(self, text):
        self.again()
        self.assertEqual(self.m.js("outbox.jobs.length"), 1)
        self.assertEqual(self.m.js("outbox.failedJob && outbox.failedJob.f.body"), text)

    def nothing_left(self):
        self.m.wait(lambda: not list(self.box.iterdir()), "the outbox still has it")
        self.kill()
        self.again()
        self.assertEqual(self.m.js("outbox.jobs.length"), 0)

    def write(self, text):
        self.m.js(f"{BODY} = {json.dumps(text)}; 0")

    def test_killed_as_it_opens(self):
        self.refused()
        self.drafts_work(True)
        self.assertTrue(self.m.js(OPEN))
        self.kill()
        self.found("All I wrote")
        self.assertEqual((self.m.smtp.began, self.m.mail("Drafts")), (1, []))

    def test_killed_while_written_on(self):
        """Drafts still can't be written: what is written goes to the outbox's file, and nothing of it is sent."""
        self.refused()
        self.m.js(OPEN)
        self.write("All I wrote, and more")
        self.m.js("composeWin.autosave.save(); 0")
        self.m.until("!composeWin.autosave.busy")
        self.kill()
        self.found("All I wrote, and more")
        self.assertIn("open for writing", self.m.js("outbox.failedJob.error"))
        # Once more: opened, killed, still there, and sent once from the window
        self.m.js(OPEN)
        self.kill()
        self.found("All I wrote, and more")
        self.assertEqual(self.m.js("outbox.failedJob.error.split('open for writing').length"), 2)
        self.assertEqual(self.m.smtp.began, 1)
        self.drafts_work(True)
        self.m.js(OPEN)
        self.m.js(SEND)
        self.m.wait(lambda: self.m.smtp.got, "it never went")
        self.nothing_left()
        self.assertEqual((len(self.m.smtp.got), self.m.smtp.began), (1, 2))

    def test_saves_by_itself(self):
        """In Drafts, it leaves the outbox, and the window writes on."""
        self.refused()
        self.drafts_work(True)
        self.m.js(OPEN)
        self.m.wait(lambda: self.m.mail("Drafts"), "never saved")
        self.nothing_left()
        self.assertIn("All I wrote", self.m.bodies("Drafts")[0])
        self.assertEqual(len(self.m.mail("Drafts")), 1)

    def test_killed_as_it_is_saved(self):
        """The save goes on without Mail: then it is in Drafts alone, not in the outbox too."""
        self.refused()
        self.drafts_work(True)
        self.m.slow("insert", 1)
        self.m.js(OPEN)
        self.m.js("composeWin.autosave.save(); 0")
        time.sleep(0.5)
        self.kill()
        self.m.wait(lambda: self.m.mail("Drafts"), "never saved")
        self.nothing_left()
        self.assertEqual(len(self.m.mail("Drafts")), 1)

    def test_written_on_during_a_save(self):
        """Saved, it doesn't come back for what was written while the save was under way."""
        self.refused_over_a_draft()
        self.m.slow("new", 4)       # removing the old draft: the new one is in Drafts, and its save not done yet
        self.m.js(OPEN)
        self.m.js("composeWin.autosave.save(); 0")
        self.m.wait(lambda: not list(self.box.iterdir()), "the outbox still has it")
        self.write("More meanwhile")
        self.m.js("composeWin.autosave.save(); 0")
        self.assertTrue(self.m.js("composeWin.autosave.busy"))
        self.assertEqual(list(self.box.iterdir()), [])

    def test_next_mail_waits_for_the_save(self):
        """Killed during a slow save: the next Mail doesn't offer the message, which is in Drafts a moment later."""
        self.refused()
        self.drafts_work(True)
        self.m.slow("insert", 6)
        self.m.js(OPEN)
        self.m.js("composeWin.autosave.save(); 0")
        self.m.wait(lambda: list(self.box.glob("*.saving")), "not begun")
        self.kill()
        self.again()
        self.assertEqual((self.m.js("outbox.jobs.length"), self.m.mail("Drafts")), (0, []))
        self.m.wait(lambda: self.m.mail("Drafts"), "never saved")
        self.nothing_left()
        self.assertEqual((len(self.m.mail("Drafts")), self.m.smtp.began), (1, 1))

    def test_over_an_older_draft(self):
        """The draft from before has the old text: the newer one isn't lost, and replaces it once saved."""
        self.refused_over_a_draft()
        self.m.js(OPEN)
        self.kill()
        self.assertEqual([b.strip() for b in self.m.bodies("Drafts")], ["Old"])
        self.found("Newer")
        self.m.js(OPEN)
        self.m.js("composeWin.composer.save(composeWin.composer.fields(), false); 0")
        self.m.until("!composeWin.autosave.busy")
        self.nothing_left()
        self.assertEqual([b.strip() for b in self.m.bodies("Drafts")], ["Newer"])

    def test_thrown_away(self):
        self.refused()
        self.m.js(OPEN)
        self.m.js("composeWin.composer.escPressed(); composeWin.composer.escPressed(); 0")
        self.assertFalse(self.m.js("composeWin.visible"))
        self.nothing_left()
        self.assertEqual(self.m.mail("Drafts"), [])

    def test_killed_as_it_is_sent_again(self):
        """The outbox has the old job and the new one: only the new one counts, and it goes once."""
        self.refused()
        self.drafts_work(True)
        self.m.smtp.began, self.m.smtp.hold = 0, 2
        self.m.js(OPEN)
        self.m.js(SEND)
        self.m.wait(lambda: self.m.smtp.began, "not begun")
        self.kill()
        self.again()
        self.m.until("outbox.jobs.length === 0")
        self.nothing_left()
        self.assertEqual((len(self.m.smtp.got), self.m.smtp.began), (1, 1))

    def test_closed_unsaved(self):
        """Closed, it can't be saved again: the window has it back, and so has the outbox, once."""
        self.refused()
        self.m.js(OPEN)
        self.write("Closed with this")
        self.m.js("composeWin.visible = false; 0")
        self.m.until("composeWin.visible")
        self.assertEqual(self.m.js(BODY), "Closed with this")
        self.kill()
        self.found("Closed with this")

    def test_reload(self):
        """Quickshell's reload brings the window back with it: the outbox doesn't offer it a second time."""
        self.refused()
        self.m.js(OPEN)
        self.write("Over the reload")
        self.m.js("Qt.callLater(() => Quickshell.reload(false)); 0")
        time.sleep(3)
        self.m.until("composeWin.visible && win.accounts.length === 2")
        self.assertEqual((self.m.js(BODY), self.m.js("outbox.jobs.length")), ("Over the reload", 0))
        self.drafts_work(True)
        self.m.js("composeWin.autosave.save(); 0")
        self.m.wait(lambda: self.m.mail("Drafts"), "never saved")
        self.nothing_left()


if __name__ == "__main__":
    unittest.main()
