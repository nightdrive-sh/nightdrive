#!/usr/bin/env python3
"""Your own folders' channels (#3733, #3824): `.github/ci/check.py --test plugins/mail/lib/isync_test.py`. An account
that syncs every folder needs nothing; one that syncs a channel per folder (Gmail) gets a channel for the new folder in
Mail's own file, never in isyncrc, and loses only that one when the folder is deleted. mbsync gets the two joined."""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import isync  # noqa: E402

RC = """IMAPAccount runbox
Host mail.runbox.com
User me@runbox.example
PassCmd "secret-tool lookup x y"

IMAPStore runbox-remote
Account runbox

MaildirStore runbox-local
Path {root}/home/
Inbox {root}/home/INBOX
SubFolders Verbatim

Channel runbox
Far :runbox-remote:
Near :runbox-local:
Patterns *
Create Both
Expunge Both
SyncState *

IMAPAccount gmail
Host imap.gmail.com
User me@gmail.example

IMAPStore gmail-remote
Account gmail

MaildirStore gmail-local
Path {root}/work/
Inbox {root}/work/INBOX

Channel gmail-inbox
Far :gmail-remote:INBOX
Near :gmail-local:INBOX
Create Near
Expunge Both
SyncState *

Channel gmail-trash
Far ":gmail-remote:[Gmail]/Trash"
Near :gmail-local:Trash
Create Near
SyncState *
"""


class Channels(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="nightmail-isync-"))
        self.addCleanup(shutil.rmtree, self.dir)
        self.root = str(self.dir / "Mail")
        self.rc = self.dir / "isyncrc"
        self.rc.write_text(RC.format(root=self.root))
        self.folders = Path(isync.folders_of(str(self.rc)))

    def test_patterns_need_nothing(self):
        self.assertEqual(isync.channel_for("home", "Offers", str(self.rc), self.root), "runbox:Offers")
        self.assertEqual(isync.channel_for("home", "INBOX", str(self.rc), self.root), "runbox:INBOX")
        before = self.rc.read_text()
        self.assertIsNone(isync.ensure("home", "Offers", str(self.rc), self.root))
        self.assertEqual(self.rc.read_text(), before)
        box, account = isync.far_box("home", "Offers", str(self.rc), self.root)
        self.assertEqual((box, account["host"]), ("Offers", "mail.runbox.com"))

    def test_a_channel_per_folder(self):
        before = self.rc.read_text()
        self.assertEqual(isync.channel_for("work", "INBOX", str(self.rc), self.root), "gmail-inbox")
        self.assertIsNone(isync.channel_for("work", "Big Offers", str(self.rc), self.root))
        self.assertEqual(isync.ensure("work", "Big Offers", str(self.rc), self.root), "gmail-big-offers")
        self.assertEqual(isync.channel_for("work", "Big Offers", str(self.rc), self.root), "gmail-big-offers")
        self.assertIn('Far ":gmail-remote:Big Offers"', self.folders.read_text())
        self.assertEqual(self.rc.read_text(), before)
        box, account = isync.far_box("work", "Big Offers", str(self.rc), self.root)
        self.assertEqual((box, account["name"]), ("Big Offers", "gmail"))
        # Made again: no second channel
        self.assertIsNone(isync.ensure("work", "Big Offers", str(self.rc), self.root))
        self.assertTrue(isync.remove("work", "Big Offers", str(self.rc)))
        self.assertEqual(self.rc.read_text(), before)
        self.assertEqual(self.folders.read_text().strip(), "")
        self.assertFalse(isync.remove("work", "Big Offers", str(self.rc)))

    def test_rename(self):
        before = self.rc.read_text()
        isync.ensure("work", "Offers", str(self.rc), self.root)
        isync.check_rename("work", "Offers", str(self.rc), self.root)
        self.assertEqual(isync.rename("work", "Offers", "Big Deals", str(self.rc), self.root), "gmail-big-deals")
        self.assertEqual(self.rc.read_text(), before)
        text = self.folders.read_text()
        self.assertNotIn("Offers", text)
        self.assertIn('Far ":gmail-remote:Big Deals"', text)
        self.assertTrue(isync.remove("work", "Big Deals", str(self.rc)))
        self.assertEqual(self.rc.read_text(), before)
        # Patterns * takes the new name by itself
        self.assertIsNone(isync.rename("home", "Offers", "Deals", str(self.rc), self.root))
        self.assertEqual(self.rc.read_text(), before)
        # A channel of your own isn't Mail's to change
        with self.assertRaises(ValueError):
            isync.check_rename("work", "Trash", str(self.rc), self.root)

    def test_joined_for_mbsync(self):
        joined = self.dir / "cache" / "mbsyncrc"
        # Nothing of Mail's: mbsync reads isyncrc itself
        self.assertEqual(isync.config(str(self.rc), str(joined)), str(self.rc))
        self.assertFalse(joined.exists())
        isync.ensure("work", "Offers", str(self.rc), self.root)
        self.assertEqual(isync.config(str(self.rc), str(joined)), str(joined))
        text = joined.read_text()
        self.assertIn(self.rc.read_text(), text)
        self.assertIn("Channel gmail-offers\n", text)
        self.assertEqual(joined.stat().st_mode & 0o777, 0o600)
        # Back to isyncrc alone once the folder is gone
        isync.remove("work", "Offers", str(self.rc))
        self.assertEqual(isync.config(str(self.rc), str(joined)), str(self.rc))

    def test_earlier_channels_move_out_of_isyncrc(self):
        before = self.rc.read_text()
        old = (f"\n{isync.MARK}work/Offers (Mail added it; deleting the folder in Mail removes it)\n"
               'Channel gmail-offers\nFar ":gmail-remote:Offers"\nNear ":gmail-local:Offers"\n'
               "Create Both\nExpunge Both\nSyncState *\n")
        self.rc.write_text(before + old)
        joined = self.dir / "cache" / "mbsyncrc"
        self.assertEqual(isync.config(str(self.rc), str(joined)), str(joined))
        self.assertEqual(self.rc.read_text(), before)
        self.assertEqual(self.folders.read_text(), old)
        self.assertEqual(isync.channel_for("work", "Offers", str(self.rc), self.root), "gmail-offers")
        self.assertEqual(joined.read_text().count("Channel gmail-offers\n"), 1)
        # Mail's still to rename and delete
        self.assertEqual(isync.rename("work", "Offers", "Deals", str(self.rc), self.root), "gmail-deals")
        self.assertTrue(isync.remove("work", "Deals", str(self.rc)))
        self.assertEqual(self.rc.read_text(), before)

    def test_no_isyncrc(self):
        self.rc.unlink()
        self.assertIsNone(isync.channel_for("home", "Offers", str(self.rc), self.root))
        self.assertIsNone(isync.ensure("home", "Offers", str(self.rc), self.root))


if __name__ == "__main__":
    unittest.main()
