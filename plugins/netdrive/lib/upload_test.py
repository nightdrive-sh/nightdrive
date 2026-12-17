#!/usr/bin/env python3
"""Network Drives, saving offline: `python3 plugins/netdrive/lib/upload_test.py`. A file saved while the server doesn't
answer goes to the cache at once and is uploaded by itself once it answers again, also when the drive was mounted again
in between with another key (#4811) or by a version with another cache name. One the server refuses counts as failed,
one that only waits for the network doesn't. The mount and its relay are mounttest.py's."""
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cache  # noqa: E402
import mountcmd  # noqa: E402
import state  # noqa: E402
import uploads  # noqa: E402
from mounttest import LIMIT, NEEDS, NEEDS_FUSE, Mounted, timed  # noqa: E402

UPLOAD_AGAIN = 60  # s: rclone tries a failed upload again on its own, waiting 2, 4, 8 … s between tries


@NEEDS
@NEEDS_FUSE
class Upload(Mounted):
    def test_back(self):
        """Saved while dark, uploaded once the network is back, without anyone doing anything"""
        self.online()
        self.relay.dark()
        self.check({"save": timed(f"echo offline > '{self.mnt}/later.txt'", LIMIT * 3)}, ["save"])
        time.sleep(2)
        self.assertFalse((self.served / "later.txt").exists())
        self.relay.is_dark = False
        self.wait(lambda: (self.served / "later.txt").exists(), UPLOAD_AGAIN, "the file saved offline wasn't uploaded")
        self.assertEqual((self.served / "later.txt").read_text(), "offline\n")

    def test_another_key(self):
        """Saved offline, then the ssh options change (netdrive key, an update): the file is in the drive and arrives"""
        self.online()
        self.relay.dark()
        (self.mnt / "saved.txt").write_text("changed offline\n")
        self.assertIn(self.stop(), (0, 143), "the unit's SuccessExitStatus; rclone is at times done before its 143")
        self.assertEqual(cache.pending(self.drive), ["saved.txt"])
        self.assertEqual((self.served / "saved.txt").read_text(), "saved online\n")
        self.relay.is_dark = False
        self.clear_flag()
        self.start("-o", "Compression=yes")
        self.assertEqual((self.mnt / "saved.txt").read_text(), "changed offline\n")
        self.arrives("saved.txt", "changed offline\n")
        self.wait(lambda: not cache.pending(self.drive), 10, "still marked as not uploaded")

    def test_older_caches(self):
        """The caches of the version before, named by a hash: what waited in the last one arrives as itself, what an
        older one had left behind as a copy that overwrites nothing"""
        self.online()
        self.relay.dark()
        (self.mnt / "saved.txt").write_text("left behind\n")
        self.stop()
        base = mountcmd.cache_dir(self.drive)

        def old(name):
            for tree in ("vfs", "vfsMeta"):
                os.rename(f"{base}/{tree}/{mountcmd.REMOTE}", f"{base}/{tree}/:sftp{{{name}}}")
        old("AAAAA")
        self.relay.is_dark = False
        self.clear_flag()
        self.start()
        self.assertEqual((self.mnt / "saved.txt").read_text(), "saved online\n")
        self.relay.dark()
        (self.mnt / "last.txt").write_text("waiting in the last one\n")
        self.stop()
        old("BBBBB")
        cache.adopt(self.drive)
        self.assertEqual(os.listdir(f"{base}/vfs"), [mountcmd.REMOTE])
        self.assertEqual(len(cache.pending(self.drive)), 2)
        self.relay.is_dark = False
        self.clear_flag()
        self.start()
        self.arrives("last.txt", "waiting in the last one\n")
        self.wait(lambda: not cache.pending(self.drive), UPLOAD_AGAIN, "the copy wasn't uploaded")
        copy, = self.served.glob("saved (saved *).txt")
        self.assertEqual(copy.read_text(), "left behind\n")
        self.assertEqual((self.served / "saved.txt").read_text(), "saved online\n")

    def test_unmounted_by_another_program(self):
        """What Nautilus' Eject does: rclone ends well by itself, which cli.release knows it by"""
        subprocess.run(["fusermount3", "-u", str(self.mnt)], check=True)
        self.assertEqual(self.mount.wait(15), 0)

    @unittest.skipIf(os.getuid() == 0, "root may write anywhere: nothing is refused")
    def test_refused(self):
        """The server takes no file in the folder: failed after some tries; tries made offline don't count"""
        self.online()
        os.chmod(self.served / "folder", 0o555)
        (self.mnt / "folder" / "no.txt").write_text("x\n")
        self.wait(lambda: self.row()["uploads"] == 1, 10, "not queued")
        self.assertEqual(self.row()["failed_uploads"], 0)
        self.wait(lambda: self.row()["failed_uploads"] == 1, UPLOAD_AGAIN, "never failed")
        self.assertEqual(state.summary([self.row()])[2], "critical")
        os.chmod(self.served / "folder", 0o755)
        self.arrives("folder/no.txt", "x\n")

    def test_offline_is_not_failed(self):
        self.online()
        self.relay.refuse()
        self.relay.cut()
        (self.mnt / "later.txt").write_text("x\n")

        def tries():
            self.assertEqual(self.row()["failed_uploads"], 0)
            return max([q["tries"] for q in state.rc(self.drive, "vfs/queue")["queue"]] or [0])
        self.wait(lambda: tries() > uploads.TRIES, 90, "not tried")
        self.clear_flag()                      # the host answers again, before the next try
        self.assertEqual(self.row()["failed_uploads"], 0)

    def row(self):
        return state.describe(self.drive, {"ActiveState": "active", "UnitFileState": "enabled"}, state.mounts())

    def clear_flag(self):
        """The circuit breaker would hold the next connection back for 10 s"""
        try:
            os.unlink(mountcmd.breaker_flag(self.drive))
        except FileNotFoundError:
            pass

    def arrives(self, name, text):
        there = self.served / name
        self.wait(lambda: there.exists() and there.read_text() == text, UPLOAD_AGAIN, f"{name} wasn't uploaded")


if __name__ == "__main__":
    unittest.main()
