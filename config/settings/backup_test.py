#!/usr/bin/env python3
"""Settings' Backup & Hub (#5876): a backup started, its daily switch and the lists under it, also when it fails or
nothing is set up; the rest of the page is in hub_test.py. Every status is made up (testbackup.py)."""
# verify-scans: config/settings/*.qml config/settings/*.js config/settings/testbackup.py config/settings/pages/*.json config/quickshell/prefs/*
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import testbackup as made  # noqa: E402
from moved_test import Window, appkeys  # noqa: E402

ACTS = "grep -v status ~/nightdrive.asked | tail -1"
TERMINAL = "tail -1 ~/.config/hypr/scripts/terminal.asked"


def names(s):
    return [r["text"].split(" | ")[0] for r in s["rows"]]


class Page(unittest.TestCase):
    def window(self, **files):
        w = Window(self)
        for name, data in files.items():
            made.put(w.app.home, name, data)
        w.go("backup")
        return w

    def row(self, w, name, text=""):
        """The row by that name, once it says text."""
        def there(s):
            return [r["text"] for r in s["rows"] if r["text"].split(" | ")[0] == name and text in r["text"]]
        s = w.app.until(there, 9) or w.app.state()
        self.assertTrue(there(s), "%s: %s not in %s" % (name, text, s["rows"]))
        return there(s)[0]

    def inside(self, w, row, name):
        w.go("backup", row)
        w.app.press("Return")
        self.row(w, name)
        return w.app.state(200)

    def to(self, w, name):
        w.app.press("g", "g")
        for _ in range(20):
            if name in w.picked(w.app.state()).split(" | ")[0]:
                return
            w.app.press("j")
        self.fail("no row " + name)


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Backup(Page):
    def test_backing_up(self):
        whole = made.backup()
        w = self.window(backup=whole)
        self.row(w, "Back up now", "360 219 files, 2.2 GB new")
        self.row(w, "Backup location", "71.1 GB · Checked")
        self.assertEqual(len(w.app.state()["rows"]), 9)
        w.go("backup", "back-up")
        w.app.press("Return")
        self.row(w, "Back up now", "Going through 4.2 GB of 10.0 GB")
        self.row(w, "Back up now", "42 %")
        w.app.press("Return")                                   # one runs: no other
        w.says("grep -c 'backup run --background' ~/nightdrive.asked", "1")
        w.go("backup", "daily-backup")
        w.app.press("Return")
        self.row(w, "Daily backup", "Off: backups only when you start one")
        w.says("jq -r .timer ~/backup.json", "off by you")
        w.sh("echo 'No such unit' > ~/refuse")
        w.app.press("Return")
        self.row(w, "Daily backup", "No such unit")             # on its own row, as the run has the other
        self.row(w, "Back up now", "Going through")
        made.put(w.app.home, "backup", whole)
        self.row(w, "Back up now", "360 219 files")
        self.row(w, "Daily backup", "No such unit")             # the run's end doesn't take it
        w.sh("rm ~/refuse")
        w.go("backup", "daily-backup")
        w.app.press("Return")
        self.row(w, "Daily backup", "Off: ")
        w.app.press("Return")
        self.row(w, "Daily backup", "Next: ")
        w.go("backup", "back-up")
        w.sh("echo 'Another one runs' > ~/refuse")
        w.app.press("Return")
        self.row(w, "Back up now", "Another one runs")
        made.put(w.app.home, "backup", made.backup(last_try=made.ago(60), last_ok=made.ago(60)))
        self.row(w, "Back up now", "360 219 files")             # one since: what was said is old
        w.go("backup", "backup-excludes")
        w.app.press("Return")
        w.says("cat ~/opened", str(w.app.home / "excludes.txt"))
        w.go("backup", "backup-place")
        w.app.press("Return")
        w.says("cat ~/copied", "sftp:backup-box:/laptop")

    def test_a_row_found_before_the_page_is_read(self):
        """Its ⏎ is for that row, never for the first one, which backs up."""
        w = Window(self)
        w.sh("touch ~/hold")            # the page isn't read until the key has come, however busy the machine is (#5998)
        w.app.call("settings", "openAt", "backup", "backup-unread")
        w.app.ask({"keys": ["Return"], "quiet": 60})
        w.sh("rm ~/hold")
        self.row(w, "Files that couldn’t be read", "2")
        w.shows("Files that couldn’t be read")
        w.app.press("Return")
        self.row(w, "mysql")
        made.put(w.app.home, "backup", made.NO_BACKUP)
        w.go("region")
        w.go("backup")
        self.row(w, "Set up backup…")
        w.go("backup", "backup-unread")                         # not there at all: nothing is picked
        self.assertEqual(w.picked(w.app.press("Return")), "")
        self.assertEqual(w.sh("grep -c 'backup run' ~/nightdrive.asked"), "0")
        self.assertEqual(w.sh("ls ~/.config/hypr/scripts/terminal.asked 2>/dev/null"), "")

    def test_lists(self):
        w = self.window()
        s = self.inside(w, "kept-backups", "And 1 backup of other computers")
        self.assertTrue(names(s)[0].startswith("Yesterday") and "bbbbbbbb" in s["rows"][0]["text"], s["rows"])
        s = w.app.press("Return", quiet=300)
        self.assertIn("The backup’s id copied", s["texts"])
        w.says("cat ~/copied", "bbbbbbbb")
        s = self.inside(w, "backup-unread", "mysql")
        self.assertEqual(names(s), ["Not in the backup", "mysql", "gone.txt", "And 1 more"])
        w.app.press("j", "Return")
        w.says("cat ~/copied", "/home/me/data/mysql")
        w.sh("echo 'The place is out of reach' > ~/refuse")
        self.inside(w, "kept-backups", "The list didn’t come")
        self.row(w, "The list didn’t come", "The place is out of reach")

    def test_a_backup_that_fails(self):
        w = self.window(backup=made.backup(state="error", problem={"kind": "failed", "alert": True, "text": "The last try failed: disk full.", "advice": "Make room there"}))
        text = self.row(w, "Back up now", "Failed")
        self.assertRegex(text, r"The last try failed: disk full \(.*\)\. Make room there\. Last backup: ")
        w.sh("touch ~/silent")                                  # no answer: what was read stays
        w.app.state(6000)
        self.row(w, "Back up now", "Failed")

    def test_nothing_set_up(self):
        w = self.window(backup=made.NO_BACKUP, hub={"joined": False, "url": None, "state": None, "lines": {"tasks": "not synced yet"}}, sync={"joined": False})
        self.row(w, "Set up backup…")
        self.row(w, "Hub", "Not joined")
        self.row(w, "Sync settings", "Needs a Hub")
        self.assertEqual(names(w.app.state()), ["Set up backup…", "Hub", "Sync settings", "Companion"])
        w.go("backup", "back-up")
        w.app.press("Return")
        w.says(TERMINAL + " | grep -c 'nightdrive backup setup$'", "1")
        w.go("backup", "sync-settings")
        w.app.press("Return")
        self.assertEqual(len(w.app.state()["rows"]), 4)         # nowhere to go yet
        self.assertEqual(names(self.inside(w, "hub", "Join a Hub…")), ["Set up a Hub…", "Join a Hub…"])
        w.app.press("Return")
        w.says(TERMINAL + " | grep -c 'nightdrive hub setup$'", "1")
        w.app.press("j", "Return")
        w.says(TERMINAL + " | grep -c 'nightdrive hub join$'", "1")
        made.put(w.app.home, "hub", made.hub())                 # joined in the terminal
        self.row(w, "Sync now", "5 min ago")

    def test_an_act_outlives_the_window(self):
        w = self.window()
        w.sh("touch ~/slow")
        w.go("backup", "daily-backup")
        self.assertIn("Next", self.row(w, "Daily backup", "Next"))
        w.app.ask({"keys": ["Return"], "quiet": 100})
        w.app.ask({"keys": ["ctrl+q"], "quiet": 0})
        w.app.proc.wait(5)
        timer, end = "jq -r .timer ~/backup.json", time.monotonic() + 15
        self.assertEqual(w.sh(timer), "on", "closed before it was written")
        while w.sh(timer) == "on" and time.monotonic() < end:
            time.sleep(0.2)
        self.assertEqual(w.sh(timer), "off by you")


if __name__ == "__main__":
    unittest.main()
