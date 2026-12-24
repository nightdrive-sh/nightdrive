"""What changes the library (acts.py): photos to another folder and back, new and hidden folders, wallpapers. The disk is
looked at each time, and that the index says the same."""
import errno
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case import GdkPixbuf, LIB, Case
import acts
import index
import library
import moves
import query


class Acts(Case):
    def library(self):
        return sorted(str(p.relative_to(self.top)) for p in self.top.rglob("*")
                      if p.is_file() and ".photos-trash" not in p.parts)

    def same(self, db):
        """The index says what the disk has, and knew it before a scan"""
        self.assertFalse(any(index.scan(db, self.source).values()))
        self.assertEqual(sorted(os.fsdecode(f) for (f,) in db.execute("SELECT file FROM photos")), self.library())

    def test_into_a_folder_and_back(self):
        db = self.open()
        self.add("a.jpg", data=b"1"), self.add("Trip/a.jpg", data=b"2"), self.add("Trip/In/b.jpg", data=b"3")
        index.scan(db, self.source)
        got = acts.move(db, self.source, ["a.jpg", "Trip/In/b.jpg", "Trip/a.jpg"], "Trip")
        self.assertEqual(got["done"], [["a.jpg", "Trip/a (2).jpg"], ["Trip/In/b.jpg", "Trip/b.jpg"]])   # one was there
        self.assertEqual(self.library(), ["Trip/a (2).jpg", "Trip/a.jpg", "Trip/b.jpg"])
        self.same(db)
        os.rmdir(self.top / "Trip/In")
        got = acts.back(db, self.source, [(now, was) for was, now in got["done"]])
        self.assertEqual(got["failed"], [])
        self.assertEqual(self.library(), ["Trip/In/b.jpg", "Trip/a.jpg", "a.jpg"])
        self.assertTrue((self.top / "a.jpg").read_bytes().endswith(b"1"))
        index.scan(db, self.source)
        self.same(db)
        acts.move(db, self.source, ["Trip/a.jpg"], "")
        self.assertEqual(self.library(), ["Trip/In/b.jpg", "a (2).jpg", "a.jpg"])

    def test_a_new_folder(self):
        db = self.open()
        self.add("a.jpg")
        index.scan(db, self.source)
        self.assertEqual(acts.new_folder(db, self.source, " Trips / Norway "), "Trips/Norway")
        self.assertTrue((self.top / "Trips/Norway").is_dir())
        self.assertIn("Trips/Norway", [f["folder"] for f in query.folders(db)])
        for no in ("", "/", ".hidden", "../out", "a/.b", "Trips/Norway", "a.jpg"):
            with self.assertRaises(library.LibraryError, msg=no):
                acts.new_folder(db, self.source, no)
        self.assertFalse((self.home / "out").exists())
        with self.assertRaises(library.LibraryError):
            acts.move(db, self.source, ["a.jpg"], "Nowhere")
        acts.move(db, self.source, ["a.jpg"], "Somewhere", new=True)
        self.assertEqual(self.library(), ["Somewhere/a.jpg"])
        self.same(db)

    def test_another_disk(self):
        db = self.open()
        p = self.add("a.jpg", mtime=1_600_000_000)
        was = p.read_bytes()
        (self.top / "Disk").mkdir()
        index.scan(db, self.source)
        rename = moves.noreplace.rename_noreplace

        def across(src, dst):
            if os.path.dirname(src) != os.path.dirname(dst):
                raise OSError(errno.EXDEV, "another disk")
            rename(src, dst)
        with mock.patch.object(moves.noreplace, "rename_noreplace", across):
            acts.move(db, self.source, ["a.jpg"], "Disk")
            now = self.top / "Disk/a.jpg"
            self.assertEqual((now.read_bytes(), now.stat().st_mtime, self.library()), (was, 1_600_000_000, ["Disk/a.jpg"]))
            self.same(db)
            # The original can't go: the photo is there once, where it was
            with mock.patch.object(moves.os, "unlink", side_effect=lambda f, real=os.unlink: self.refuse(f, now, real)):
                got = acts.move(db, self.source, ["Disk/a.jpg"], "")
            self.assertEqual((got["done"], len(got["failed"]), self.library()), ([], 1, ["Disk/a.jpg"]))
        self.assertEqual(os.listdir(self.top / "Disk"), ["a.jpg"])      # no half a copy

    @staticmethod
    def refuse(f, file, real):
        if str(f) == str(file):
            raise PermissionError(errno.EROFS, "Read-only file system")
        real(f)

    def test_hidden_folders(self):
        db = self.open()
        self.add("Shots/In/x.jpg"), self.add("a.jpg", data=b"1")
        index.scan(db, self.source)
        self.photos("hide", "Shots")
        self.assertEqual(self.files(self.photos("timeline")), ["a.jpg"])
        by = {f["folder"]: (f["hidden"], f["hiddenBy"]) for f in self.photos("folders")["folders"]}
        self.assertEqual((by["Shots/In"], by["Wallpapers"]), ((True, "Shots"), (False, "")))
        r = self.run_photos("unhide", "Shots/In")
        self.assertEqual((r.returncode, r.stderr), (1, "photos: Shots/In is still hidden, as Shots is.\n"))
        self.photos("unhide", "Shots")
        self.assertEqual(self.photos("timeline")["count"], 2)
        for no in ("Screenshots", "Nowhere"):
            self.assertEqual(self.run_photos("hide", no).returncode, 1)

    def test_a_wallpaper_is_a_copy(self):
        db = self.open()
        self.add("Norway/a.jpg", mtime=1_600_000_000), self.add("Garden/a.jpg", data=b"2")
        (self.top / "really.heic").write_bytes((self.top / "Norway/a.jpg").read_bytes() + b"3")
        index.scan(db, self.source)
        got = acts.wallpaper(db, self.source, ["Norway/a.jpg", "Garden/a.jpg", "Norway/a.jpg", "really.heic"])
        self.assertEqual([now for _, now in got["done"]], ["Wallpapers/a.jpg", "Wallpapers/a (2).jpg", "Wallpapers/really.jpg"])
        self.assertEqual((self.top / "Wallpapers/a.jpg").read_bytes(), (self.top / "Norway/a.jpg").read_bytes())
        self.assertGreater((self.top / "Wallpapers/a.jpg").stat().st_mtime, 1_700_000_000)
        index.scan(db, self.source)
        self.assertEqual(query.months(db, self.source)["count"], 3)         # still on the timeline

    @unittest.skipUnless(GdkPixbuf and any(f.get_name() == "tiff" and f.is_writable() for f in GdkPixbuf.Pixbuf.get_formats()),
                         "gdk-pixbuf writes no TIFF here")
    def test_a_wallpaper_of_a_kind_the_desktop_cant_show(self):
        db = self.open()
        pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 90, 60)
        pb.fill(0x336699FF)
        pb.savev(str(self.top / "scan.tiff"), "tiff", [], [])
        (self.top / "broken.tiff").write_bytes(b"II*\0junk")
        index.scan(db, self.source)
        got = acts.wallpaper(db, self.source, ["scan.tiff", "broken.tiff"])
        self.assertEqual((got["done"], len(got["failed"])), ([["scan.tiff", "Wallpapers/scan.jpg"]], 1))
        self.assertTrue((self.top / "Wallpapers/scan.jpg").read_bytes().startswith(b"\xff\xd8\xff"))

    def test_as_the_window_asks(self):
        self.photos("sync")
        name = os.fsdecode(b"100% \xe4\n.jpg")
        self.add(name)
        say = lambda *args, stdin: json.loads(subprocess.run(       # noqa: E731
            [LIB.parent / "bin/photos", *args, "--stdin", "--json", "--cached"], input=stdin, capture_output=True, check=True).stdout)
        got = say("move", "--to", "Trip", "--new", stdin=b"100%25 %E4\n.jpg\0gone.jpg")
        self.assertEqual((got["done"], got["folder"], len(got["failed"])), ([[name, f"Trip/{name}"]], "Trip", 1))
        got = say("move", "--back", stdin=b"Trip/100%25 %E4\n.jpg\x00100%25 %E4\n.jpg")
        self.assertEqual((len(got["done"]), self.library()), (1, [name]))
        self.assertEqual(say("trash", stdin=b""), {"done": [], "failed": []})       # nothing asked: not the listing
        self.assertEqual(self.photos("trash")["count"], 0)

    def test_in_a_terminal(self):
        self.add("Trip/a.jpg")
        there = {"cwd": self.top / "Trip"}
        r = self.run_photos("trash", "a.jpg", "b.jpg", **there)
        self.assertEqual((r.returncode, r.stdout), (1, "1 photo moved to the Trash\n"))
        self.assertIn("a.jpg  (Trip/a.jpg)", self.run_photos("trash").stdout)
        r = self.run_photos("restore", "a.jpg", **there)
        self.assertEqual((r.returncode, r.stdout), (0, "Trip/a.jpg\n"))
        self.assertEqual(self.run_photos("move", "--to", ".", "Trip/a.jpg").stdout, "1 photo moved to the library, in no folder\n")
        self.assertEqual(self.run_photos("restore").returncode, 1)

    def test_a_path_is_never_the_trash_s_of_the_same_name(self):
        self.add("Shots/x.jpg", data=b"1")
        self.photos("trash", "Shots/x.jpg")
        self.add("x.jpg", data=b"2")
        kept = self.top / ".photos-trash/files/x.jpg"
        for path in (str(self.top / "x.jpg"), "./x.jpg", "/mnt/none/.photos-trash/files/x.jpg"):
            for command in ("delete", "restore"):
                self.assertEqual(self.run_photos(command, path).returncode, 1, (command, path))
        for act in (acts.delete, acts.restore):
            self.assertEqual(act(self.open(), self.source, ["x.jpg"])["done"], [])
        self.assertTrue(kept.exists() and (self.top / "x.jpg").exists())
        self.assertEqual(self.run_photos("delete", str(kept)).returncode, 0)
        self.assertFalse(kept.exists())
        self.assertTrue((self.top / "x.jpg").exists())


if __name__ == "__main__":
    unittest.main()
