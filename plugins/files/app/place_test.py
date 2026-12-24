#!/usr/bin/env python3
"""Files' place over a crash, a restart and the user's close (WindowPlace.qml, #5905; kit/placeapp.py runs it): two
windows, each in its folder with its file picked and its scroll. The user's close of the last one leaves its place in
the sidebar; a folder or a file gone meanwhile leaves the folder it was in."""
import json
import os
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "config/quickshell/kit"), str(Path(__file__).resolve().parent)]
import appkeys_test  # noqa: E402
import placeapp  # noqa: E402
from placeapp import until  # noqa: E402

FILES = 80


class Files(placeapp.Case):
    name = "files"
    fields = """
            function read(): string {
                const all = instances.instances
                return JSON.stringify({ ready: place.live && all.length > 0 && all.every(w => w.path !== "" && !w.loading && w.fresh), windows: all.map(w => ({ path: w.path, trash: w.trashShown,
                    picked: w.picked ? w.picked.name : "", top: w.view.indexAt(20, w.view.contentY + 3), rows: w.rows.length, back: w.history.length })) })
            }
            function go(): void { instances.instances[0].go("%(home)s/Documents/Deep/Down", "%(home)s/Documents/Deep/Down/file 05") }
            function second(): void { shell.open("%(home)s/Documents", "") }
            function scroll(top: int): void { instances.instances[0].view.positionViewAtIndex(top, ListView.Beginning) }
            function odd(): void { const w = instances.instances[0]; w.go(w.rows.find(r => /[\\ud800-\\udfff]/.test(r.name)).path, "") }
            function trash(): void { instances.instances[0].showTrash() }
            function shut(): void { for (const w of Array.from(instances.instances).reverse()) w.closed() }"""

    def make(self):
        self.home = self.root / "home"
        self.fields = self.fields % {"home": self.home}
        self.plugin("files")
        self.probe()
        # The big preview is a layer over the screen, which offscreen has none of
        look = self.app / "QuickLook.qml"
        look.write_text(appkeys_test.look(look.read_text()))
        self.deep = self.home / "Documents/Deep/Down"
        self.deep.mkdir(parents=True)
        for i in range(FILES):
            (self.deep / f"file {i:02}").write_text("x")
        # The sidebar's own folders: home and Documents
        at = self.home / "config/nightdrive/files"
        at.mkdir(parents=True)
        (at / "places.json").write_text(json.dumps({"places": [str(self.home), str(self.home / "Documents")]}))
        self.env["XDG_CACHE_HOME"] = str(self.home / "cache")

    def first(self):
        return self.read()["windows"][0]

    def there(self, now):
        return bool(now.get("windows")) and now["windows"][0]["picked"] == "file 05"

    def went(self):
        super().went()
        self.ipc("scroll", "30")
        self.ipc("second")
        self.assertTrue(until(lambda: len(self.read()["windows"]) == 2 and self.read()["ready"]), self.read())
        now = self.still()
        self.assertEqual(now["windows"][0]["top"], 30)
        return now

    def same(self, now):
        # The window last active is opened last, and offscreen none is said to be
        return sorted(now.get("windows", []), key=lambda w: w["path"])

    def rest(self, now):
        return [(w["path"], w["top"] <= 0, w["back"]) for w in now["windows"]] == [(str(self.home / "Documents"), True, 0)]

    def deep_alone(self):
        super().went()
        self.ipc("scroll", "30")
        self.still()
        self.restart()

    def test_a_file_gone_leaves_its_folder(self):
        self.deep_alone()
        (self.deep / "file 05").unlink()
        self.start()
        self.still()
        now = self.first()
        self.assertEqual((now["path"], now["rows"]), (str(self.deep), FILES - 1))

    def test_a_folder_gone_leaves_the_one_above(self):
        self.deep_alone()
        shutil.rmtree(self.home / "Documents/Deep")
        self.start()
        self.assertTrue(until(lambda: self.first()["path"] == str(self.home / "Documents"), 5), f"{self.read()}\n{self.log()}")
        self.no_errors()

    def test_a_folder_whose_name_is_not_utf8(self):
        odd = bytes(self.home) + b"/k\xe4k"
        os.mkdir(odd)
        for i in range(3):
            (self.home / "x").write_text("x")
            os.rename(bytes(self.home / "x"), odd + b"/in it %d" % i)
        self.start()
        self.assertTrue(until(lambda: self.first()["rows"] > 1))
        self.ipc("odd")
        self.assertTrue(until(lambda: self.first()["rows"] == 3), self.read())
        self.still()
        self.restart()
        self.start()
        self.assertTrue(until(lambda: self.first()["rows"] == 3, 5), self.read())

    def test_a_folder_asked_for_as_files_starts_gets_a_window_of_its_own(self):
        self.deep_alone()
        self.start()
        self.ipc("openFolder", str(self.home), target="files")
        self.assertTrue(until(lambda: [w["path"] for w in self.read()["windows"]] == [str(self.deep), str(self.home)]), self.read())

    def test_the_trash_stays_after_the_users_close(self):
        self.start()
        self.ipc("trash")
        self.assertTrue(until(lambda: self.first()["trash"]))
        self.ipc("shut")
        self.ended()
        self.start()
        self.assertTrue(until(lambda: self.first()["trash"]), self.read())


if __name__ == "__main__":
    unittest.main()
