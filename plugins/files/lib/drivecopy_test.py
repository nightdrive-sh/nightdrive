#!/usr/bin/env python3
"""Files' copies and moves onto a network drive (#6171): `.github/ci/check.py --test plugins/files/lib/drivecopy_test.py`.
A made-up drive (netdrive's mounttest.py: `rclone serve sftp` here, mounted with the drives' own flags) uploads while
the copy still writes, as a big folder does. Afterwards the server itself has every file under the folder's own name,
whole, and no .part or .partial; a move's original goes only then, and stays when a file is missing. A stop leaves
nothing of the copy and takes nothing of another's. A folder whose files still upload isn't renamed: rclone would
leave some of them under the old name (test_rclone_splits shows it, so that we hear when it no longer does)."""
import os
import subprocess
import sys
import tarfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fsops  # noqa: E402
import rclonefs  # noqa: E402
import state  # noqa: E402
import trash  # noqa: E402
import unpack  # noqa: E402
from mounttest import NEEDS, NEEDS_FUSE, Mounted  # noqa: E402

FILES = 1500                                   # enough that uploads run while the copy, or a rename, does
OLD = 1_600_000_000                            # the files' time: kept on the server


@NEEDS
@NEEDS_FUSE
class DriveCopy(Mounted):
    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, fsops, "_stop", False)

    def folder(self, n=FILES):
        src = self.tmp / "Album"
        for i in range(n):
            d = src / f"d{i // 100}"
            d.mkdir(parents=True, exist_ok=True)
            f = d / f"f{i}.bin"
            f.write_bytes(os.urandom(2_000_000 if i % 100 == 0 else 3000) if i % 7 else b"")
            os.utime(f, (OLD, OLD))
        (src / "empty").mkdir()
        return src

    def files(self, top):
        return {str(p.relative_to(top)): (p.stat().st_size, int(p.stat().st_mtime))
                for p in Path(top).rglob("*") if p.is_file()}

    def uploaded(self):
        """Until the drive has nothing left to upload, twice in a row"""
        quiet = []

        def done():
            quiet.append(self.queue() == 0)
            return quiet[-3:] == [True] * 3
        self.wait(done, 120, "the drive never finished uploading")

    def queue(self):
        s = state.rc(self.drive, "vfs/stats")["diskCache"]
        return s["uploadsInProgress"] + s["uploadsQueued"]

    def slowly(self, seconds=2.5):
        """The copy takes this much longer, spread over its files, so the first ones upload (write-back 1 s) under it"""
        plain, pause = fsops._copy_file, seconds / FILES

        def copy(*a, **k):
            time.sleep(pause)
            return plain(*a, **k)
        return mock.patch.object(fsops, "_copy_file", copy)

    def leftovers(self):
        return [str(p) for p in self.served.rglob("*") if p.name.endswith((".part", ".partial"))]

    def test_copy_arrives_whole(self):
        src = self.folder()
        want = self.files(src)
        with self.slowly():
            made = fsops.copy([src], self.mnt)["made"]
        self.assertEqual(made, [str(self.mnt / "Album")])
        self.uploaded()
        self.assertEqual(self.files(self.served / "Album"), want)
        self.assertTrue((self.served / "Album/empty").is_dir())
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(self.files(src), want)

    def test_move_arrives_whole_then_the_original_goes(self):
        src = self.folder()
        want = self.files(src)
        with self.slowly():
            moved = fsops.move([src], self.mnt)["moved"]
        self.assertEqual(moved, [[str(self.mnt / "Album"), str(src)]])
        self.assertFalse(src.exists())
        self.uploaded()
        self.assertEqual(self.files(self.served / "Album"), want)
        self.assertEqual(self.leftovers(), [])

    def test_missing_file_is_said_and_the_original_stays(self):
        src = self.folder(30)
        want = self.files(src)
        plain = fsops._arrived

        def lose(files, *a):
            os.unlink(files[3][0])
            plain(files, *a)
        with mock.patch.object(fsops, "_arrived", lose), self.assertRaises(fsops.Refused) as e:
            fsops.move([src], self.mnt)
        self.assertIn("1 of 30 files didn't arrive in mnt", str(e.exception))
        self.assertEqual(self.files(src), want)
        self.assertFalse((self.mnt / "Album").exists())

    def test_stop_takes_only_its_own(self):
        src = self.folder()

        def report(done, total, name):
            if done > total / 2 and not fsops._stop:
                (self.mnt / "Album/theirs.txt").write_text("another program's\n")
                fsops._stop = True
        with self.slowly(), self.assertRaises(fsops.Refused) as e:
            fsops.copy([src], self.mnt, report)
        self.assertIn("couldn't be removed", str(e.exception))
        self.uploaded()
        self.assertEqual(list(self.files(self.served / "Album")), ["theirs.txt"])

    def test_stop_leaves_nothing(self):
        src = self.folder()

        def report(done, total, name):
            fsops._stop = done > total / 2
        with self.slowly():
            self.assertEqual(fsops.copy([src], self.mnt, report), {"made": [], "stopped": True})
        self.uploaded()
        self.assertFalse((self.served / "Album").exists())
        self.assertEqual(self.leftovers(), [])

    def test_one_file_and_a_taken_name(self):
        one = self.tmp / "seen.txt"
        one.write_text("new\n")
        os.utime(one, (OLD, OLD))
        self.assertEqual(fsops.copy([one], self.mnt)["made"], [str(self.mnt / "seen (2).txt")])
        self.uploaded()
        self.assertEqual((self.served / "seen (2).txt").read_text(), "new\n")
        self.assertEqual(int((self.served / "seen (2).txt").stat().st_mtime), OLD)
        self.assertEqual((self.served / "seen.txt").read_text(), "listed but never opened\n")

    def test_uploading_folder_keeps_its_name(self):
        src = self.folder()
        made = fsops.copy([src], self.mnt)["made"][0]
        with mock.patch.object(rclonefs.settle, "__defaults__", (0, lambda: False)):
            for change in (lambda: fsops.rename(made, "Other"), lambda: fsops.move([made], self.mnt / "folder"),
                           lambda: trash.trash([made])):
                with self.assertRaises(fsops.Refused) as e:
                    change()
                self.assertRegex(str(e.exception), r"^Album is still uploading to mnt \(\d+ files left\)")
            self.assertEqual(fsops.move_back([[made, str(self.mnt / "Back")]])["left"], ["Album"])
        self.assertEqual(rclonefs.pending(str(self.mnt / "folder"), rclonefs.rclone_mount(self.mnt / "folder")), 0)
        fsops.rename(str(self.mnt / "folder"), "Renamed")       # nothing in this one uploads
        self.uploaded()
        fsops.rename(made, "Other")
        self.assertEqual(len(self.files(self.served / "Other")), FILES)

    def test_archive_unpacks_whole(self):
        """Unpacked on this disk first: a hidden folder on the drive would be renamed while it uploads"""
        src = self.folder(300)
        want = self.files(src)
        with tarfile.open(self.tmp / "album.tar", "w") as tf:
            tf.add(src, "Album")
        made = unpack.extract(self.tmp / "album.tar", self.mnt)["made"]
        self.assertEqual(made, [str(self.mnt / "Album")])
        self.uploaded()
        self.assertEqual(self.files(self.served / "Album"), want)
        self.assertEqual(list((self.tmp / "cache/nightdrive/files").iterdir()), [])

    def test_rclone_splits(self):
        """Why: a plain rename of the same folder, its files uploading"""
        src = self.folder(FILES * 2)
        subprocess.run(["cp", "-r", str(src), str(self.mnt / ".Album.part")], check=True)
        time.sleep(1.5)
        os.rename(self.mnt / ".Album.part", self.mnt / "Album")
        self.uploaded()
        self.assertLess(len(self.files(self.served / "Album")), FILES * 2,
                        "rclone renamed a folder being uploaded whole: rclonefs.settle may no longer be needed")


if __name__ == "__main__":
    unittest.main()
