#!/usr/bin/env python3
"""Photos' place over a crash, a restart and the user's close (PhotosKeep.qml, #5906; kit/placeapp.py runs it): a folder's
photos scrolled, one picked and open. The library is made up, in the throwaway home."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(ROOT / "plugins/photos/lib")]
import case  # noqa: E402
import placeapp  # noqa: E402
import sample  # noqa: E402
from placeapp import until  # noqa: E402

PHOTOS = 160


@unittest.skipUnless(case.READY, "needs gdk-pixbuf2 and libgexiv2")
class Folder(placeapp.Case):
    name = "photos"
    fields = """
            function read(): string { return JSON.stringify({ ready: keep.live && store.ready && !store.reading, view: win.view, count: grid.count, file: grid.file,
                open: viewer.open ? viewer.photo.file : "", top: grid.atTop }) }
            function go(): void { win.show("Trip") }
            function scroll(i: int, y: int): void { grid.pick(i); grid.scrollTo(grid.lay.tiles[i].y - 200 + y) }
            function open(): void { viewer.show(grid.index) }
            function shut(): void { win.closed() }"""

    def make(self):
        self.plugin("photos")
        self.probe()
        self.env.update(PHOTOS_BACKGROUND="0")
        self.top = self.root / "home/Pictures"
        (self.top / "Trip").mkdir(parents=True)
        looks = [sample.picture(*s) for s in ((80, 60), (60, 80), (80, 80))]
        for i in range(PHOTOS):
            for folder in ("", "Trip/"):
                if folder or i < 5:
                    taken = f"2026:{12 - i // 28:02}:{28 - i % 28:02} 12:00:00"
                    (self.top / f"{folder}{i:03}.jpg").write_bytes(sample.with_exif(looks[i % 3], taken=taken) + f"{folder}{i}".encode())

    def there(self, now):
        return (now.get("view"), now.get("count")) == ("Trip", PHOTOS)

    def went(self):
        super().went()
        self.ipc("scroll", "90", "13")
        self.ipc("open")
        now = self.still()
        self.assertEqual((now["file"], now["open"]), ("Trip/090.jpg",) * 2)
        self.assertGreater(now["top"]["file"], "Trip/050.jpg")
        return now

    def rest(self, now):
        return (now["view"], now["count"], now["file"], now["open"], now["top"]) == ("Trip", PHOTOS, "Trip/000.jpg", "", None)

    def test_a_photo_gone_leaves_its_folder(self):
        was = self.went()
        self.restart()
        (self.top / "Trip/090.jpg").unlink()
        self.start()
        self.assertTrue(until(lambda: self.read()["count"] == PHOTOS - 1), self.read())
        now = self.still()
        self.assertEqual((now["view"], now["open"], now["top"]), ("Trip", "", was["top"]))

    def test_a_photo_gone_that_the_index_still_has(self):
        """A slow machine: the window opens on the index as it was, before the library is gone through (#5998)"""
        was = self.went()
        self.restart()
        (self.top / "Trip/090.jpg").unlink()
        commands, go = self.app.parent / "bin", self.root / "go"
        commands.unlink()
        commands.mkdir()
        (commands / "photos").write_text(f"""#!/bin/bash
[[ $1 == watch ]] && until [[ -e '{go}' ]]; do sleep 0.05; done
exec '{ROOT}/plugins/photos/bin/photos' "$@"
""")
        (commands / "photos").chmod(0o755)
        self.launch()
        self.assertTrue(until(lambda: self.read().get("open") == "Trip/090.jpg", 30), self.log())
        go.touch()
        self.assertTrue(until(lambda: self.read()["count"] == PHOTOS - 1, 30), self.read())
        now = self.still()
        self.assertEqual((now["view"], now["open"], now["top"]), ("Trip", "", was["top"]))

    def test_a_photo_gone_later_is_as_ever(self):
        """Put back open and still there; deleted on the disk while it is open, the next one shows, as for any other"""
        self.went()
        self.restart()
        self.start()
        self.assertEqual(self.still()["open"], "Trip/090.jpg")
        (self.top / "Trip/090.jpg").unlink()
        self.assertTrue(until(lambda: self.read()["count"] == PHOTOS - 1, 30), self.read())
        self.assertEqual(self.still()["open"], "Trip/091.jpg")

    def test_a_folder_gone_leaves_the_timeline(self):
        self.went()
        self.restart()
        (self.top / "Trip").rename(self.root / "home/away")
        self.start()
        self.assertTrue(until(lambda: self.read()["view"] == ""), self.log())
        now = self.still()
        self.assertEqual((now["count"], now["open"]), (5, ""))


if __name__ == "__main__":
    unittest.main()
