#!/usr/bin/env python3
"""Nothing written in Mail is lost (#4711): the app itself, offscreen (writing_app.py), through the steps that once
lost a message or put one in another's place. Run it with `.github/ci/check.py --test`. NIGHTMAIL_TEST_REPO=CHECKOUT
runs the same steps on another checkout's Mail."""

import shutil
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from writing_app import Mail  # noqa: E402

THEIRS = ("From: Liisa <liisa@example.com>\nTo: {acc}@example.org\nSubject: Question\nMessage-ID: <q@example.com>\n"
          "Date: Mon, 07 Dec 2026 10:00:00 +0200\n\nWhat do you think?\n")
NEW = 'win.compose("new", null, {to: "a@example.com", subject: "%s"}); composeWin.composer.bodyEdit.text = "%s"; 0'
SEND = "composeWin.composer.send(composeWin.composer.fields()); 0"
SHUT = "composeWin.visible = false; 0"
CLOSE_MAIN = "win.visible = false; win.closed(); 0"


@unittest.skipUnless(all(map(shutil.which, ("qs", "notmuch", "openssl", "jq"))), "needs qs, notmuch, openssl and jq")
class Base(unittest.TestCase):
    def setUp(self):
        self.m = Mail()
        self.addCleanup(self.m.close)

    def write(self, subject="Hi", body="All I wrote"):
        self.m.js(NEW % (subject, body))

    def drafts(self, n=1):
        self.m.wait(lambda: len(self.m.mail("Drafts")) >= n, f"{len(self.m.mail('Drafts'))} drafts")
        time.sleep(0.5)     # a save still replacing an earlier copy
        self.assertEqual(len(self.m.mail("Drafts")), n, self.m.bodies("Drafts"))
        return self.m.bodies("Drafts")

    def gone_once(self):
        self.m.wait(lambda: self.m.smtp.got, "it never went")
        time.sleep(0.5)
        self.assertEqual(self.m.smtp.began, 1)


class Leaving(Base):
    def test_reload_while_sending(self):
        self.m.smtp.hold = 2
        self.m.start()
        self.write()
        self.m.js(SEND)
        self.m.wait(lambda: self.m.smtp.began, "not begun")
        self.m.js("Qt.callLater(() => Quickshell.reload(false)); 0")
        self.gone_once()
        self.m.until("win.accounts.length === 2 && outbox.jobs.length === 0")

    def test_reload_right_after_send(self):
        self.m.start()
        self.write()
        self.m.js(SEND.replace("; 0", "; Qt.callLater(() => Quickshell.reload(false)); 0"))
        self.gone_once()

    def test_restart_while_sending_fails(self):
        """Refused once Mail has restarted: the new one says so, and the message is in Drafts."""
        # Refused only once the new Mail is there. It was 13 s, past the 9 s `quit` gives Mail to end by itself, but
        # `nightmail quit` took longer on a busy machine (GitHub's CI, #5061): the old Mail got the refusal itself
        self.m.smtp.gate, self.m.smtp.refuse = threading.Event(), True
        self.addCleanup(self.m.smtp.gate.set)
        self.m.start()
        self.write()
        self.m.js(SEND)
        self.m.wait(lambda: self.m.smtp.began, "not begun")
        self.m.nightmail("quit")
        self.m.ended()
        self.m.start()
        self.m.smtp.gate.set()
        self.m.until('outbox.failedJob !== null && outbox.failedJob.kept')
        self.assertIn("All I wrote", self.drafts()[0])

    def test_killed_and_it_fails(self):
        """No Mail is left to say so: a notification does."""
        self.m.smtp.hold, self.m.smtp.refuse = 1, True
        self.m.start()
        self.write()
        self.m.js(SEND)
        self.m.wait(lambda: self.m.smtp.began, "not begun")
        self.m.proc.kill()
        self.assertIn("All I wrote", self.drafts()[0])
        self.m.wait(lambda: "Not sent: Hi" in self.m.notices(), "no notification")
        self.assertIn("kept in Drafts", self.m.notices())

    def test_a_mail_gone_is_said_at_once(self):
        """The harness's own: a wait on a Mail that has died fails now, naming how (#5655), not after its 20 s as a
        condition never met. SIGKILL stands in for a crash's SIGSEGV, which a desktop's crash reporter would tell of."""
        self.m.start()
        self.m.proc.kill()
        self.m.proc.wait()
        began = time.monotonic()
        with self.assertRaisesRegex(AssertionError, "Mail killed by SIGKILL"):
            self.m.until("win.threads.length === 99")
        self.assertLess(time.monotonic() - began, 10)

    def test_ctrl_q_while_writing(self):
        self.m.start()
        self.write()
        self.m.js("writer.quit(false); 0")
        self.m.ended()
        self.assertIn("All I wrote", self.drafts()[0])

    def test_restart_while_writing(self):
        self.m.start()
        self.write()
        self.m.nightmail("quit")
        self.m.ended()
        self.assertIn("All I wrote", self.drafts()[0])

    def test_both_windows_closed(self):
        self.m.start()
        self.write()
        self.m.js(SHUT.replace("0", "") + CLOSE_MAIN)
        self.m.ended()
        self.assertIn("All I wrote", self.drafts()[0])

    def test_both_closed_during_a_save(self):
        """With a slow index, the save under way and the closing one leave one draft."""
        self.m.start()
        self.write()
        self.m.slow("insert", 1)
        self.m.js("composeWin.autosave.save(); composeWin.composer.bodyEdit.text = 'All of it'; composeWin.visible = false; "
                  + CLOSE_MAIN)
        self.m.ended()
        self.assertIn("All of it", self.drafts()[0])


class Failing(Base):
    def unsaved(self):
        self.m.stub("notmuch", "#!/bin/bash\n[[ $1 == insert ]] && exit 1\nexec %s \"$@\"\n" % shutil.which("notmuch"))

    def test_not_in_drafts_is_not_said_to_be(self):
        self.m.smtp.refuse = True
        self.m.start()
        real = (self.m.bin / "notmuch").read_text()
        self.unsaved()
        self.write()
        self.m.js(SEND)
        self.m.until('outbox.failedJob !== null')
        self.assertFalse(self.m.js("outbox.failedJob.kept"))
        self.assertNotIn("is kept in Drafts", self.m.js("outbox.where(outbox.failedJob)"))
        # Closed and opened again, it is still there; opened, it is saved
        self.m.js(CLOSE_MAIN)
        self.m.ended()
        self.m.stub("notmuch", real)
        self.m.start()
        self.m.until('outbox.failedJob !== null')
        self.m.js("outbox.open(outbox.failedJob); 0")
        self.assertIn("All I wrote", self.m.js("composeWin.composer.bodyEdit.text"))
        self.m.js(SHUT)
        self.assertIn("All I wrote", self.drafts()[0])

    def test_closing_save_fails(self):
        """The window comes back with the message."""
        self.m.start()
        self.write()
        self.unsaved()
        self.m.js(SHUT)
        self.m.until("composeWin.visible")
        self.assertIn("All I wrote", self.m.js("composeWin.composer.bodyEdit.text"))

    def test_attachment_gone(self):
        self.m.start()
        self.write()
        f = self.m.dir / "a.txt"
        f.write_text("x")
        self.m.js(f"composeWin.composer.attach(['{f}', '{self.m.home}']); 0")
        f.unlink()
        self.m.js(SEND)
        self.m.until('outbox.failedJob !== null && outbox.failedJob.kept')
        self.assertIn("a.txt", self.m.js("outbox.failedJob.error"))
        self.assertIn("All I wrote", self.drafts()[0])

    def test_drop_takes_only_files(self):
        self.m.start()
        self.write()
        f = self.m.dir / "ä 100%.txt"
        f.write_text("x")
        self.m.js(f"composeWin.composer.pasteFiles.drop('{f.as_uri()}\\r\\n{self.m.home.as_uri()}\\r\\n'); 0")
        self.m.until("composeWin.composer.attachments.length > 0")
        self.assertEqual(self.m.js("composeWin.composer.attachments"), [str(f)])
        self.assertIn("folder", self.m.js("composeWin.composer.status"))

    def test_try_again_twice(self):
        self.m.smtp.refuse = True
        self.m.start()
        self.write()
        self.m.js(SEND)
        self.m.until('outbox.failedJob !== null')
        self.m.smtp.refuse, self.m.smtp.began, self.m.smtp.hold = False, 0, 1
        self.m.js("const j = outbox.failedJob; outbox.retry(j); outbox.retry(j); outbox.open(j); 0")
        self.assertFalse(self.m.js("composeWin.visible"))
        self.gone_once()


class Late(Base):
    def test_reply_comes_after_a_new_message(self):
        self.m.insert("two/INBOX", THEIRS.format(acc="two"), "+inbox")
        self.m.start()
        self.m.until("win.messages.length === 1")
        self.m.slow("reply", 1)
        self.m.js('win.compose("all"); 0')
        self.write("Mine", "My own text")
        time.sleep(2)
        self.assertEqual(self.m.js("composeWin.composer.bodyEdit.text"), "My own text")
        self.assertEqual(self.m.js("composeWin.composer.subject.text"), "Mine")

    def test_save_answers_into_the_next_message(self):
        self.m.start()
        self.write("A", "Message A")
        self.m.slow("insert", 1)
        self.m.js("const c = composeWin.composer; c.save(c.fields(), false); c.escPressed(); c.escPressed(); 0")
        self.write("B", "Message B")
        time.sleep(2.5)
        self.m.quick()
        self.assertEqual(self.m.js("composeWin.composer.draftId"), "")
        self.m.js("composeWin.autosave.save(); 0")
        self.assertEqual(sorted(b.strip() for b in self.drafts(2)), ["Message A", "Message B"])

    def test_files_picked_for_a_closed_message(self):
        f = self.m.dir / "secret.txt"
        f.write_text("x")
        (self.m.dir / "picked").write_text(str(f) + "\n")
        self.m.start()
        self.write("A", "Message A")
        self.m.js("composeWin.composer.pickFiles(); composeWin.visible = false; 0")
        self.write("B", "Message B")
        time.sleep(2)
        self.assertEqual(self.m.js("composeWin.composer.attachments"), [])


class Bcc(Base):
    DRAFT = ("From: two@example.org\nTo: a@example.com\nBcc: hidden@example.com\nSubject: Elsewhere\nX-Other: yes\n"
             "Message-ID: <d@example.com>\nDate: Mon, 07 Dec 2026 10:00:00 +0200\n\nFrom my phone\n")

    def setUp(self):
        super().setUp()
        self.m.insert("two/Drafts", self.DRAFT, "+draft")
        self.m.start()
        self.m.js('win.compose("resume", [{ id: "d@example.com", draft: true }], { id: "d@example.com" }); 0')
        self.m.until("composeWin.visible")

    def test_closed_unchanged(self):
        self.m.js("composeWin.composer.escPressed(); 0")
        time.sleep(1.5)
        [(_, d)] = self.m.mail("Drafts")
        self.assertEqual((d["Message-ID"], d["Bcc"], d["X-Other"]), ("<d@example.com>", "hidden@example.com", "yes"))

    def test_changed_and_sent(self):
        self.assertTrue(self.m.js("composeWin.composer.showBcc"))
        self.m.js("composeWin.composer.bodyEdit.text = 'More'; composeWin.composer.save(composeWin.composer.fields(), false); 0")
        self.m.until('composeWin.composer.status === "Saved in Drafts"')
        self.assertEqual(self.m.mail("Drafts")[0][1]["Bcc"], "hidden@example.com")
        self.m.js(SEND)
        self.gone_once()
        msg, rcpts = self.m.smtp.got[0]
        self.assertEqual(sorted(rcpts), ["a@example.com", "hidden@example.com"])
        self.assertIsNone(msg["Bcc"])


class Asked(Base):
    def test_started_for_a_link(self):
        """Asked before the accounts are read: from the account in use, with its signature."""
        self.m.start(compose_only=True)
        self.m.ipc("mail", "mailto", "mailto:a@example.com?subject=100%")
        self.m.until("composeWin.visible")
        self.assertEqual(self.m.js("composeWin.composer.fields().account"), "two")
        self.assertIn("Me of two", self.m.js("composeWin.composer.bodyEdit.text"))
        self.assertEqual(self.m.js("composeWin.composer.subject.text"), "100%")

    def test_link_while_writing(self):
        self.m.start()
        self.write()
        self.m.ipc("mail", "mailto", "mailto:b@example.com")
        self.assertIn("one message at a time", self.m.js("composeWin.composer.status"))
        self.assertEqual(self.m.js("composeWin.composer.bodyEdit.text"), "All I wrote")


if __name__ == "__main__":
    unittest.main()
