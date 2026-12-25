#!/usr/bin/env python3
"""Disk Usage's place over a crash, a restart and the user's close (DiskKeep.qml, #5906; kit/placeapp.py runs it): a chosen
folder's scan, two folders down, an entry picked in its middle and the list scrolled. Made-up folders, and Clean up's
helper is a stand-in: nothing is emptied."""
import json
import os
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402

SCAN = """import json, os, runpy, sys
with open(os.path.expanduser("~/asked"), "a") as f:
    f.write(" ".join(sys.argv[1:3]) + "\\n")
if sys.argv[1] == "scan" and len(sys.argv) == 3:
    sys.argv.append("20000000")     # the total to expect: else the disk's, where these small files are all one
if sys.argv[1] == "places":
    print(json.dumps([{"name": "Home", "path": os.path.expanduser("~"), "glyph": "house"}] + [
        {"name": "Chosen", "path": p, "glyph": "folder", "chosen": True} for p in [os.path.expanduser("~/Chosen")] if os.path.isdir(p)]))
else:
    runpy.run_path(%r, run_name="__main__")
"""


class DiskUsage(placeapp.Case):
    name = "disk-usage"
    fields = """
            function read(): string {
                const v = folder.listView, r = win.rows[win.current]
                return JSON.stringify({ ready: !!win.scan && !scanner.busy && diskKeep.kept === null, place: win.placePath.split("/").pop(), folders: win.trail.slice(1).map(n => n.n),
                    entry: r ? r.n : "", at: win.current, top: v.indexAt(100, Math.max(3, v.contentY + 3)), sidebar: win.sidebarShown })
            }
            function go(): void { win.sidebarChoice = false; win.openPath("%s"); goer.start() }
            function shut(): void { win.closed() }"""

    def make(self):
        top = self.plugin("disk-usage")
        home = self.root / "home"
        self.folder = home / "Chosen"
        self.fields = self.fields % self.folder
        self.probe()
        self.put_in("shell.qml", "        IpcHandler {\n            id: probe", """
        Timer {
            id: goer; interval: 50; repeat: true
            onTriggered: {
                if (!win.scan || scanner.busy) return
                stop()
                for (const n of ["One", "Two"]) win.enter(win.rows.findIndex(r => r.n === n))
                win.pick(30)
                Qt.callLater(() => folder.listView.positionViewAtIndex(25, ListView.Beginning))
            }
        }
""")
        (top / "lib").unlink()
        (top / "lib").mkdir()
        (top / "lib/scan.py").write_text(SCAN % str(ROOT / "plugins/disk-usage/lib/scan.py"))
        (top / "lib/clean.py").write_text("print('[]')\n")
        self.env["XDG_CACHE_HOME"] = str(home / ".cache")
        for folder, n in (("One/Two", 60), ("One/Other", 1), ("Three", 3)):
            (self.folder / folder).mkdir(parents=True)
            for i in range(n):
                (self.folder / folder / f"file{i:02}").write_bytes(b"x" * (400_000 - 4096 * i))

    def there(self, now):
        return now["folders"] == ["One", "Two"] and (now["at"], now["top"], now["place"]) == (30, 25, "Chosen")

    def rest(self, now):
        return (now["place"], now["folders"], now["entry"], now["top"]) == ("Chosen", [], "One", 0)

    def scans(self):
        return (self.root / "home/asked").read_text().count("scan ")

    def test_it_opens_on_the_last_scan(self):
        self.went()
        self.restart()
        before = self.scans()
        self.start()
        self.assertTrue(self.there(self.still()))
        self.assertEqual(self.scans(), before)

    def test_a_folder_that_the_place_scan_folded_away(self):
        """Seen only in a closer look at the folder it is in: that is taken again"""
        was = self.went()
        self.restart()
        for f in (self.root / "home/.cache/nightdrive/disk-usage").iterdir():
            d = json.loads(f.read_text())
            if d["path"] == str(self.folder):
                one = next(k for k in d["tree"]["c"] if k["n"] == "One")
                one["c"] = [{"n": "", "k": "o", "s": one["s"], "i": 5}]
                f.write_text(json.dumps(d))
        self.back(was)

    def test_what_is_gone(self):
        self.went()
        self.restart()
        shutil.rmtree(self.folder / "One/Two")
        for f in (self.root / "home/.cache/nightdrive/disk-usage").iterdir():
            os.unlink(f)
        self.start()
        now = self.still()
        self.assertEqual((now["place"], now["folders"]), ("Chosen", ["One"]))
        self.restart()
        shutil.rmtree(self.folder)
        self.start()
        self.assertEqual((self.still()["place"], self.read()["folders"]), ("home", []))


if __name__ == "__main__":
    unittest.main()
