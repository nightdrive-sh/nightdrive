"""Photos Cloud when all goes well: sending, moves, changed photos, and what isn't taken for deleted"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import library  # noqa: E402
from cloud import run  # noqa: E402
from cloud_case import Case  # noqa: E402


class Upload(Case):
    def test_sends_the_library_and_reads_it_back(self):
        self.add("Norway/a.jpg")
        self.add("Norway/Lofoten/ö #1 [x] {y}.jpg")
        self.add("clip.mov")                    # not on the timeline, but the cloud is the whole library
        self.add(".hidden/no.jpg")
        self.set_up()
        got = self.photos("upload")
        self.assertEqual((got["uploaded"], got["failed"], got["error"]), (3, [], None))
        self.assertEqual(set(self.cloud()), {"Norway/a.jpg", "Norway/Lofoten/ö #1 [x] {y}.jpg", "clip.mov"})
        self.assertEqual({r[0] for r in self.rows().values()}, {"verified"})
        self.assertEqual(self.photos("upload")["uploaded"], 0)

    def test_a_folder_linked_in_goes_too(self):
        out = self.home / "disk"
        out.mkdir()
        (out / "far.jpg").write_bytes(b"far")
        (self.top / "Disk").symlink_to(out)
        self.set_up()
        self.photos("upload")
        self.assertEqual(self.cloud(), {"Disk/far.jpg": b"far"})
        out.rename(self.home / "unplugged")         # its photos aren't gone, only away
        self.add("b.jpg")
        got = self.photos("upload")
        self.assertEqual((got["uploaded"], got["trashed"]), (1, 0))
        self.assertIn("Disk/far.jpg", self.cloud())

    def test_moves_and_renames_without_sending(self):
        for n in range(5):
            self.add(f"Old/{n}.jpg")
        self.add("top.jpg")
        self.set_up()
        self.photos("upload")
        (self.top / "Old").rename(self.top / "New")
        (self.top / "New/0.jpg").rename(self.top / "zero.jpg")
        (self.top / "New/1.jpg").rename(self.top / "1.jpg")
        (self.top / "top.jpg").rename(self.top / "New/0.jpg")       # to a place that another one leaves
        self.fault.write_text("copy down\n")        # any copy would fail, and take this away
        got = self.photos("upload")
        self.assertTrue(self.fault.exists(), "something was sent again")
        self.assertEqual((got["moved"], got["uploaded"], got["trashed"]), (6, 0, 0))
        self.assertMirrored()

    def test_a_move_to_where_the_same_photo_is(self):
        a = self.add("a.jpg")
        self.add("c.jpg")
        self.set_up()
        self.photos("upload")
        a.rename(self.top / "b.jpg")
        (self.box / "b.jpg").write_bytes((self.box / "a.jpg").read_bytes())
        self.assertEqual(self.photos("upload")["failed"], [])
        self.photos("upload")
        self.assertMirrored()

    def test_names_with_line_ends_of_other_kinds(self):
        for c in "\u2028\x85\x0b\x0c\x1c":
            self.add(f"a{c}b.jpg")
        self.set_up()
        # Control characters among them come back from rclone as others, so a photo of such a name couldn't be fetched
        got = self.photos("upload")
        self.assertEqual((got["uploaded"], sorted(f["file"] for f in got["failed"])), (2, ["a\x0bb.jpg", "a\x0cb.jpg", "a\x1cb.jpg"]))

    def test_folders_moved_into_themselves(self):
        """What rclone calls overlapping remotes"""
        for n in range(3):
            self.add(f"2024/{n}.jpg")
            self.add(f"Trip/Trip/{n}.jpg", f"trip {n}".encode())
        self.set_up()
        self.photos("upload")
        (self.top / "2024").rename(self.top / "x")
        (self.top / "2024").mkdir()
        (self.top / "x").rename(self.top / "2024/2024")
        (self.top / "Trip/Trip").rename(self.top / "x")
        (self.top / "Trip").rmdir()
        (self.top / "x").rename(self.top / "Trip")
        got = self.photos("upload")
        self.assertEqual((got["moved"], got["uploaded"], got["failed"]), (6, 0, []))
        self.assertMirrored()

    def test_another_file_where_a_photo_moves(self):
        a = self.add("a.jpg")
        self.add("c.jpg")
        self.set_up()
        self.photos("upload")
        a.rename(self.top / "b.jpg")
        (self.box / "b.jpg").write_bytes(b"theirs")
        self.had.add(b"theirs")
        got = self.photos("upload")
        self.assertEqual(([f["file"] for f in got["failed"]], got["moved"]), (["b.jpg"], 0))
        self.assertEqual((self.cloud()["b.jpg"], len(self.cloud())), (b"theirs", 3))
        # One that comes there just before the move, after the look
        (self.top / "b.jpg").rename(self.top / "d.jpg")
        real = run.remote.Remote.move

        def move(there, pairs):
            (self.box / "d.jpg").write_bytes(b"theirs too")
            self.had.add(b"theirs too")
            real(there, pairs)
        with mock.patch.object(run.remote.Remote, "move", move):
            got, _ = run.upload(library.DiskSource(self.top))
        self.assertEqual(([f["file"] for f in got["failed"]], got["trashed"]), (["d.jpg"], 0))
        self.assertSafe()
        self.photos("upload")
        self.assertEqual((self.cloud()["d.jpg"], len(self.cloud())), (b"theirs too", 4))

    def test_two_that_change_places(self):
        a, b = self.add("a.jpg"), self.add("b.jpg")
        self.set_up()
        self.photos("upload")
        a.rename(self.top / "c")
        b.rename(a)
        (self.top / "c").rename(b)
        self.photos("upload")
        self.photos("upload")
        self.assertMirrored()

    def test_photos_trash_and_back(self):
        self.add("b.jpg")
        self.add("Norway/a.jpg")
        self.set_up()
        self.photos("upload")
        self.assertEqual(self.run_photos("trash", self.top / "Norway/a.jpg").returncode, 0)
        self.assertEqual(self.photos("upload")["moved"], 1)
        self.assertIn(".photos-trash/files/a.jpg", self.cloud())
        self.run_photos("restore", "a.jpg")
        self.assertEqual(self.photos("upload")["moved"], 1)
        self.run_photos("trash", self.top / "Norway/a.jpg")
        self.run_photos("delete", "a.jpg")
        self.assertEqual(self.photos("upload")["trashed"], 1)
        self.assertEqual(set(self.cloud()), {"b.jpg"})
        self.assertEqual(len(self.trashed()), 1)

    def test_a_changed_photo_keeps_its_old_version(self):
        p = self.add("a.jpg", b"first one")
        self.set_up()
        self.photos("upload")
        was = os.stat(p)
        p.write_bytes(b"other one")
        os.utime(p, ns=(was.st_atime_ns, was.st_mtime_ns))      # the size and the time tell nothing
        self.photos("upload")
        self.assertEqual(self.cloud(), {"a.jpg": b"other one"})
        self.assertEqual(self.trashed(), [("a.jpg", b"first one")])

    def test_touched_only(self):
        p = self.add("a.jpg")
        self.set_up()
        self.photos("upload")
        os.utime(p, (1, 1))
        got = self.photos("upload")
        self.assertEqual((got["uploaded"], got["trashed"]), (0, 0))
        self.assertEqual(self.photos("status")["waiting"]["count"], 0)

    def test_many_gone_are_asked_about(self):
        for n in range(60):
            self.add(f"Album/{n}.jpg")
        self.add("a.jpg")
        self.set_up()
        self.photos("upload")
        for n in range(60):
            (self.top / f"Album/{n}.jpg").unlink()
        self.add("new.jpg")
        got = self.photos("upload")
        self.assertEqual((got["held"], got["trashed"], got["uploaded"]), (60, 0, 1))
        self.assertEqual(len(self.cloud()), 62)
        self.assertEqual(self.photos("upload", "--deleted")["trashed"], 60)
        self.assertMirrored()

    def test_an_empty_library_deletes_nothing(self):
        self.add("a.jpg")
        self.add("b.jpg")
        self.run_photos("trash", self.top / "b.jpg")
        self.set_up()
        self.photos("upload")
        self.top.rename(self.home / "away")
        self.top.mkdir()
        self.assertEqual(self.photos("upload")["held"], 2)
        self.top.rmdir()
        self.assertEqual(self.run_photos("cloud", "upload").returncode, 1)
        self.assertSafe()
        self.assertIn("a.jpg", self.cloud())

    def test_names_that_cannot_go(self):
        self.add("a\nb.jpg")
        self.add("ok.jpg")
        (self.top / os.fsdecode(b"\xff.jpg")).write_bytes(b"x")
        self.set_up()
        got = self.photos("upload")
        self.assertEqual((got["uploaded"], len(got["failed"])), (1, 2))

    def test_rclones_own_settings_change_nothing(self):
        self.add("a.jpg")
        self.set_up()
        with mock.patch.dict(os.environ, RCLONE_DRY_RUN="true", RCLONE_EXCLUDE="*.jpg"):
            self.assertEqual(self.photos("upload")["uploaded"], 1)
        self.assertMirrored()


if __name__ == "__main__":
    unittest.main()
