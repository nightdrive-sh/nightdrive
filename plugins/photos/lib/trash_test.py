"""Photos' Trash (trash.py): what goes there, back, and for good after 30 days, with the clock where the test puts it"""
import errno
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case import Case
import acts
import index
import query
import thumbs
import trash

DAY = 86400
NOW = 1_800_000_000


class Trash(Case):
    def at(self, days):
        return mock.patch.object(trash.time, "time", return_value=NOW + days * DAY)

    def there(self):
        d = self.top / ".photos-trash/files"
        return sorted(os.listdir(d)) if d.is_dir() else []

    def infos(self):
        return sorted(os.listdir(self.top / ".photos-trash/info"))

    def library(self):
        return sorted(str(p.relative_to(self.top)) for p in self.top.rglob("*")
                      if p.is_file() and ".photos-trash" not in p.parts)

    def test_there_and_back(self):
        db = self.open()
        p = self.add("Norway/a.jpg", mtime=1_600_000_000)
        was, st = p.read_bytes(), p.stat()
        index.scan(db, self.source)
        with self.at(0):
            got = acts.put(db, self.source, ["Norway/a.jpg"])
            self.assertEqual(got, {"done": [["Norway/a.jpg", ".photos-trash/files/a.jpg"]], "failed": []})
            [one] = query.trashed(db, self.source)["photos"]
        self.assertEqual((one["file"], one["from"], one["left"], one["taken"]),
                         (".photos-trash/files/a.jpg", "Norway/a.jpg", 30, "2024-06-15T12:00:00"))
        self.assertEqual(self.library(), [])
        self.assertEqual(query.months(db, self.source)["count"], 0)
        self.assertEqual([f["folder"] for f in query.folders(db)], ["Norway", "Screenshots", "Wallpapers"])
        self.assertEqual(query.in_trash(db), 1)
        # The index had it right without reading anything: a scan finds nothing to do
        self.assertFalse(any(index.scan(db, self.source).values()))
        os.rmdir(self.top / "Norway")
        got = acts.restore(db, self.source, [one["file"]])
        self.assertEqual(got["done"], [[".photos-trash/files/a.jpg", "Norway/a.jpg"]])
        self.assertEqual((p.read_bytes(), p.stat().st_mtime_ns), (was, st.st_mtime_ns))
        self.assertEqual((self.there(), self.infos()), ([], []))
        self.assertEqual(query.months(db, self.source)["count"], 1)

    def test_thirty_days_from_the_deleting_not_the_photos_own_date(self):
        db = self.open()
        self.add("old.jpg", data=b"1", taken="1999:01:01 00:00:00", mtime=915_148_800)
        self.add("new.jpg", data=b"2")
        index.scan(db, self.source)
        thumbs.fill(db, self.source)
        with self.at(0):
            acts.put(db, self.source, ["old.jpg"])
            self.assertEqual(acts.purge(db, self.source)["done"], [])
        with self.at(1):
            acts.put(db, self.source, ["new.jpg"])
        with self.at(29.99):
            self.assertEqual(acts.purge(db, self.source)["done"], [])
            self.assertEqual([p["left"] for p in query.trashed(db, self.source)["photos"]], [2, 1])
        with self.at(30):       # exactly 30 days ago, or earlier
            self.assertEqual(acts.purge(db, self.source)["done"], [[".photos-trash/files/old.jpg", ""]])
        self.assertEqual((self.there(), self.infos()), (["new.jpg"], ["new.jpg.json"]))
        self.assertEqual(len(thumbs.made(self.source)), 1)      # its pictures in the cache went with it
        with self.at(300):
            self.assertEqual(len(acts.purge(db, self.source)["done"]), 1)
        self.assertEqual((self.there(), self.infos(), query.in_trash(db)), ([], [], 0))

    def test_the_command_the_timer_runs(self):
        self.add("a.jpg"), self.add("b.jpg", data=b"2"), self.add("stays.jpg", data=b"3")
        self.photos("trash", "a.jpg", "b.jpg")
        p = self.top / ".photos-trash/info/a.jpg.json"
        p.write_text(json.dumps({"from": "a.jpg", "deleted": "2020-01-01T00:00:00Z"}))
        r = self.run_photos("purge")
        self.assertEqual((r.returncode, r.stdout), (0, "1 photo deleted for good\n"))
        self.assertEqual((self.there(), self.library()), (["b.jpg"], ["stays.jpg"]))
        self.assertEqual(self.run_photos("purge").returncode, 0)

    def test_a_twin_keeps_its_thumbnail(self):
        db = self.open()
        self.add("a.jpg"), self.add("Copy/a.jpg")
        index.scan(db, self.source)
        thumbs.fill(db, self.source)
        acts.put(db, self.source, ["a.jpg"])
        acts.delete(db, self.source, ["a.jpg"])
        self.assertEqual(len(thumbs.made(self.source)), 1)

    def test_names_taken(self):
        db = self.open()
        a, b = self.add("A/x.jpg", data=b"1"), self.add("B/x.jpg", data=b"2")
        one, two = a.read_bytes(), b.read_bytes()
        got = acts.put(db, self.source, ["A/x.jpg", "B/x.jpg"])
        self.assertEqual(self.there(), ["x (2).jpg", "x.jpg"])
        self.add("A/x.jpg", data=b"3")                      # another came in its place meanwhile
        got = acts.restore(db, self.source, [now for _, now in got["done"]])
        self.assertEqual([now for _, now in got["done"]], ["A/x (2).jpg", "B/x.jpg"])
        self.assertEqual(((self.top / "A/x (2).jpg").read_bytes(), b.read_bytes()), (one, two))

    def test_a_name_as_long_as_can_be(self):
        db = self.open()
        name = "ä" * 125 + ".jpg"
        p = self.add(name)
        was = p.read_bytes()
        got = acts.put(db, self.source, [name])
        self.assertEqual(got["failed"], [])
        acts.restore(db, self.source, [got["done"][0][1]])
        self.assertEqual(p.read_bytes(), was)

    def test_an_info_that_lies(self):
        db = self.open()
        d = self.top / ".photos-trash"
        for i, origin in enumerate(("../../out.jpg", "/etc/out.jpg", ".hidden/x.jpg", "a//b.jpg", "", 5)):
            self.add(f"{i}.jpg", data=b"%d" % i)
            acts.put(db, self.source, [f"{i}.jpg"])
            (d / f"info/{i}.jpg.json").write_text(json.dumps({"from": origin, "deleted": "2026-12-01T00:00:00Z"}))
            acts.restore(db, self.source, [f".photos-trash/files/{i}.jpg"])
        self.assertIn("0.jpg", self.library())
        self.assertFalse((self.home / "out.jpg").exists())
        self.assertEqual(len(self.library()), 6)
        self.assertTrue(all("/" not in f for f in self.library()))

    def test_one_that_nothing_tells_of_starts_its_days(self):
        db = self.open()
        self.add("a.jpg"), self.add("b.jpg", data=b"2")
        acts.put(db, self.source, ["a.jpg", "b.jpg"])
        (self.top / ".photos-trash/info/a.jpg.json").unlink()
        (self.top / ".photos-trash/info/b.jpg.json").write_text("{")
        with self.at(0):
            self.assertEqual(acts.purge(db, self.source)["done"], [])
        with self.at(29):
            self.assertEqual(acts.purge(db, self.source)["done"], [])
        with self.at(31):
            self.assertEqual(len(acts.purge(db, self.source)["done"]), 2)

    def test_infos_of_nothing_go_later(self):
        db = self.open()
        self.add("a.jpg")
        acts.put(db, self.source, ["a.jpg"])
        (self.top / ".photos-trash/files/a.jpg").unlink()
        acts.purge(db, self.source)
        self.assertEqual(self.infos(), ["a.jpg.json"])          # its photo may be on its way
        os.utime(self.top / ".photos-trash/info/a.jpg.json", (1, 1))
        acts.purge(db, self.source)
        self.assertEqual(self.infos(), [])

    def test_what_isnt_a_photo_of_the_library_stays(self):
        db = self.open()
        (self.home / "out.jpg").write_bytes(b"x")
        (self.top / "notes.txt").write_text("x")
        (self.top / "Dir.jpg").mkdir()
        got = acts.put(db, self.source, ["../out.jpg", str(self.home / "out.jpg"), "notes.txt", "Dir.jpg", "gone.jpg", ""])
        self.assertEqual((got["done"], len(got["failed"])), ([], 6))
        self.assertEqual(got["failed"][4]["why"], "it isn't there any more")
        self.assertTrue((self.home / "out.jpg").exists())
        # and only what is in the Trash is deleted for good
        self.add("a.jpg")
        got = acts.delete(db, self.source, ["../../a.jpg", "a.jpg", ".photos-trash/files/../../a.jpg"])
        self.assertEqual((got["done"], self.library()), ([], ["a.jpg", "notes.txt"]))

    def test_a_folder_that_cant_be_written_keeps_its_photo(self):
        if os.geteuid() == 0:
            self.skipTest("root writes everywhere")
        db = self.open()
        self.add("Locked/a.jpg")
        os.chmod(self.top / "Locked", 0o500)
        self.addCleanup(os.chmod, self.top / "Locked", 0o700)
        got = acts.put(db, self.source, ["Locked/a.jpg"])
        self.assertEqual((len(got["failed"]), self.library(), self.infos()), (1, ["Locked/a.jpg"], []))

    def outside(self, name="thesis.odt", data="years of work"):
        """A file of the user's elsewhere, old enough for any clean-up to take"""
        p = self.home / "Documents" / name
        p.parent.mkdir(exist_ok=True)
        p.write_text(data)
        os.utime(p, (1, 1))
        return p

    def test_a_trash_that_leads_elsewhere_is_left_alone(self):
        """Links come with a synced or unpacked ~/Pictures: the clean-up would delete what is where they lead"""
        db = self.open()
        d = self.top / ".photos-trash"
        old = json.dumps({"from": "a.jpg", "deleted": "2000-01-01T00:00:00Z"})
        for link in ("info", "files", ""):
            with self.subTest(link=link):
                shutil.rmtree(self.home / "Documents", True)
                papers = [self.outside(), self.outside("a.jpg"), self.outside("files/a.jpg"), self.outside("info/x.json")] \
                    if not link else [self.outside(), self.outside("a.jpg")]
                if link:
                    d.mkdir()
                    os.symlink("../../Documents", d / link)
                    other = d / ("info" if link == "files" else "files")
                    other.mkdir()
                    if link == "files":
                        (other / "a.jpg.json").write_text(old)
                else:
                    os.symlink("../Documents", d)
                    (self.home / "Documents/info/a.jpg.json").write_text(old)
                self.add("b.jpg")
                index.scan(db, self.source)
                self.assertEqual(query.in_trash(db), 0)     # nor shown, where Empty would take it
                got = acts.purge(db, self.source)
                self.assertEqual((got["done"], len(got["failed"])), ([], 1))
                for act, file in ((acts.delete, ".photos-trash/files/a.jpg"), (acts.restore, ".photos-trash/files/a.jpg"),
                                  (acts.put, "b.jpg")):
                    self.assertEqual((act(db, self.source, [file])["done"], self.library()), ([], ["b.jpg"]))
                self.assertTrue(all(p.exists() for p in papers))
                shutil.rmtree(d) if link else d.unlink()

    def test_an_info_that_is_a_link(self):
        db = self.open()
        self.add("a.jpg")
        acts.put(db, self.source, ["a.jpg"])
        rc = self.outside(".bashrc", "alias ll=ls")
        info = self.top / ".photos-trash/info/a.jpg.json"
        info.unlink()
        os.symlink("../../../Documents/.bashrc", info)
        self.assertEqual(acts.purge(db, self.source), {"done": [], "failed": []})
        self.assertEqual(rc.read_text(), "alias ll=ls")
        self.assertFalse(info.is_symlink())                     # its days are told of in a file of its own
        self.assertEqual(json.loads(info.read_text())["from"], "")

    def test_a_folder_that_becomes_a_link_meanwhile(self):
        """The clean-up goes on in the folders it opened, not where a link put in their place leads"""
        for swapped in ("info", "files"):
            with self.subTest(swapped=swapped):
                shutil.rmtree(self.home / "Documents", True)
                shutil.rmtree(self.top / ".photos-trash", True)
                db = self.open()
                self.add("a.jpg")
                acts.put(db, self.source, ["a.jpg"])
                (self.top / ".photos-trash/files/.x").write_text("cut short")
                papers = [self.outside("mail.json"), self.outside(".x"), self.outside("a.jpg")]
                d, real, swaps = self.top / ".photos-trash", trash._load, []

                def load(root, name):
                    if not swaps:
                        swaps.append((d / swapped).rename(d / "was"))
                        os.symlink("../../Documents", d / swapped)
                    return real(root, name)
                with mock.patch.object(trash, "_load", load), \
                        mock.patch.object(trash, "now", lambda: time.time() + 40 * DAY):
                    trash.purge(str(self.top))
                self.assertEqual((len(swaps), [p.name for p in papers if not p.exists()]), (1, []))

    def test_an_info_that_cant_be_read_now_is_kept(self):
        """It says where the photo was: a new one in its place wouldn't"""
        db = self.open()
        self.add("Norway/a.jpg")
        acts.put(db, self.source, ["Norway/a.jpg"])
        real = os.open

        def broken(path, *a, **k):
            if str(path).endswith("a.jpg.json"):
                raise OSError(errno.EIO, "Input/output error")
            return real(path, *a, **k)
        with mock.patch.object(os, "open", broken):
            self.assertEqual(trash.purge(str(self.top)), ([], [("a.jpg", "Input/output error")]))
        self.assertEqual(trash.read(str(self.top), "a.jpg")[0], "Norway/a.jpg")

    def test_never_back_out_of_the_library(self):
        """x leads to the folder the library is in: what is put there isn't shown as the library's"""
        db = self.open()
        self.add("a.jpg")
        acts.put(db, self.source, ["a.jpg"])
        os.symlink("..", self.top / "x")
        info = self.top / ".photos-trash/info/a.jpg.json"
        info.write_text(json.dumps({**json.loads(info.read_text()), "from": "x/Elsewhere/new/a.jpg"}))
        self.assertEqual(trash.restore(str(self.top), "a.jpg"), "a.jpg")
        self.assertFalse((self.home / "Elsewhere").exists())

    def test_back_into_a_folder_linked_in(self):
        disk = self.home / "Disk"
        disk.mkdir()
        os.symlink("../Disk", self.top / "nas")
        db = self.open()
        self.add("nas/2020/a.jpg")
        index.scan(db, self.source)
        acts.put(db, self.source, ["nas/2020/a.jpg"])
        shutil.rmtree(disk / "2020")
        self.assertEqual(trash.restore(str(self.top), "a.jpg"), "nas/2020/a.jpg")
        self.assertTrue((disk / "2020/a.jpg").is_file())

    def test_only_infos_are_cleaned_up(self):
        db = self.open()
        self.add("a.jpg")
        acts.put(db, self.source, ["a.jpg"])
        other = self.top / ".photos-trash/info/notes.txt"
        other.write_text("x")
        os.utime(other, (1, 1))
        acts.purge(db, self.source)
        self.assertTrue(other.exists())

    def test_a_photo_comes_back_as_a_photo(self):
        """An info naming another kind of file would plant it in a folder that is linked in"""
        db = self.open()
        (self.home / "autostart").mkdir()
        os.symlink("../autostart", self.top / "x")
        self.add("cat.jpg")
        acts.put(db, self.source, ["cat.jpg"])
        (self.top / ".photos-trash/info/cat.jpg.json").write_text(
            json.dumps({"from": "x/evil.desktop", "deleted": "2026-12-01T00:00:00Z"}))
        self.assertEqual(acts.restore(db, self.source, [".photos-trash/files/cat.jpg"])["done"],
                         [[".photos-trash/files/cat.jpg", "cat.jpg"]])
        self.assertEqual(os.listdir(self.home / "autostart"), [])

    def test_an_info_of_another_photo(self):
        """Two machines' Trashes synced into one: the other's old info on this one's new photo of the same name"""
        db = self.open()
        self.add("a.jpg")
        acts.put(db, self.source, ["a.jpg"])
        info = self.top / ".photos-trash/info/a.jpg.json"
        info.write_text(json.dumps({"from": "a.jpg", "deleted": "2000-01-01T00:00:00Z", "size": 5}))
        self.assertEqual(acts.purge(db, self.source)["done"], [])
        self.assertEqual(self.there(), ["a.jpg"])

    def test_from_another_disk_the_name_is_on_the_disk_first(self):
        import moves
        db, order = self.open(), []
        self.add("a.jpg")
        unlink, fsync = os.unlink, os.fsync

        def synced(fd):
            order.append("folder" if stat.S_ISDIR(os.fstat(fd).st_mode) else "file")
            fsync(fd)

        def gone(path, *a, **k):
            if str(path) == str(self.top / "a.jpg"):
                order.append("gone")
            unlink(path, *a, **k)
        real = moves.noreplace.rename_noreplace

        def rename(src, dst):
            if not os.path.basename(src).startswith(".photos-"):
                raise OSError(errno.EXDEV, "another disk")
            real(src, dst)
        with mock.patch.object(moves.noreplace, "rename_noreplace", rename), mock.patch.object(os, "fsync", synced), \
                mock.patch.object(os, "unlink", gone):
            self.assertEqual(acts.put(db, self.source, ["a.jpg"])["failed"], [])
        self.assertEqual(order[-2:], ["folder", "gone"])

    def test_from_another_disk_no_copy_is_left_of_a_failed_move(self):
        import moves
        db = self.open()
        self.add("a.jpg")
        fsync, real = os.fsync, moves.noreplace.rename_noreplace

        def broken(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError(errno.EIO, "Input/output error")
            fsync(fd)

        def rename(src, dst):
            if not os.path.basename(src).startswith(".photos-"):
                raise OSError(errno.EXDEV, "another disk")
            real(src, dst)
        with mock.patch.object(moves.noreplace, "rename_noreplace", rename), mock.patch.object(os, "fsync", broken):
            self.assertEqual(acts.put(db, self.source, ["a.jpg"])["done"], [])
        self.assertEqual((self.library(), self.there(), self.infos()), (["a.jpg"], [], []))

    def test_the_sample_library_never_goes_over_a_real_one(self):
        p = self.add("IMG_9999.jpg")
        was = p.read_bytes()
        r = subprocess.run([sys.executable, "-I", str(Path(trash.__file__).with_name("sample.py")), str(self.top), "3"],
                           capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual((p.read_bytes(), self.library()), (was, ["IMG_9999.jpg"]))

    def test_a_linked_photo(self):
        db = self.open()
        real = self.add("a.jpg").rename(self.home / "real.jpg")
        (self.top / "In").mkdir()
        os.symlink("../../real.jpg", self.top / "In/link.jpg")
        index.scan(db, self.source)
        [[_, now]] = acts.put(db, self.source, ["In/link.jpg"])["done"]
        self.assertTrue((self.top / now).is_file())             # leads where it did from there too
        acts.restore(db, self.source, [now])
        self.assertTrue((self.top / "In/link.jpg").is_file())
        acts.put(db, self.source, ["In/link.jpg"])
        acts.delete(db, self.source, ["link.jpg"])
        self.assertTrue(real.exists())


if __name__ == "__main__":
    unittest.main()
