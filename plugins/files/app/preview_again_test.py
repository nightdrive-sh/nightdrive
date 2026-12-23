#!/usr/bin/env python3
"""The preview in Files' own window reads its file again when its size and time can't tell (#5778, found in review):
`.github/ci/check.py --test plugins/files/app/preview_again_test.py`. Made a program (chmod), the picked file says so;
and a file in an archive is taken out again after the archive was left and its copies deleted, though the pane was
hidden meanwhile. And the findmnt that Mounts runs ends with Files when that is killed."""

import json
import os
import signal
import sys
import time
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
sys.path.insert(0, str(ROOT / "plugins/files/app"))
import appkeys  # noqa: E402
import appkeys_test  # noqa: E402

APP = "plugins/files/app/"
PROBE = """
    IpcHandler {
        target: "probe"
        function go(path: string, file: string): void { win.go(path, file) }
        function look(zip: string, file: string): void { win.archive.look(zip); win.go(zip, file) }
        function picked(): string { return win.picked ? win.picked.path : "" }
        function pane(on: bool): void { win.previewChoice = on }
        function info(): string { return JSON.stringify(preview.fresh ? preview.info : null) }
    }
"""
FINDMNT = "#!/bin/sh\necho $$ > \"$HOME/findmnt.pid\"\nexec sleep 60\n"


def fill(home, env):
    appkeys_test.Files.fill(home, env)
    (home / "a #1").mkdir()
    for folder in ("Work", "a #1"):
        (home / folder / "run.sh").write_text("echo hi\n")
    with zipfile.ZipFile(home / "Work/pack.zip", "w") as z:
        z.writestr("a.txt", "from the archive\n")


@unittest.skipUnless(appkeys.available(), "needs Quickshell (qs)")
class Again(unittest.TestCase):
    def setUp(self):
        window = (ROOT / APP / "FilesWindow.qml").read_text()
        self.assertIn("    AppTestKeys {}", window)
        self.app = appkeys.App(APP.rstrip("/"), fill, stubs={**appkeys_test.Files.STUBS, "findmnt": FINDMNT},
                               stays=appkeys_test.Files.STAYS,
                               stand_ins={**appkeys_test.Files.STAND_INS,
                                          APP + "FilesWindow.qml": window.replace("    AppTestKeys {}", PROBE + "    AppTestKeys {}", 1)})
        self.addCleanup(self.app.close)
        self.work = self.app.home / "Work"

    def info(self, wanted, seconds=15):
        """The preview's facts once they are as wanted, or the last ones"""
        end = time.monotonic() + seconds
        while True:
            d = json.loads(self.app.call("probe", "info") or "null")
            if (d and wanted(d)) or time.monotonic() > end:
                return d
            time.sleep(0.1)

    def test_made_a_program(self):
        self.made_a_program(self.work)

    def test_made_a_program_where_listing_py_reads(self):
        """A folder Qt's model can't read, for the # in its name (#5823)"""
        self.made_a_program(self.app.home / "a #1")

    def made_a_program(self, folder):
        self.app.call("probe", "pane", "true")
        self.app.call("probe", "go", folder, folder / "run.sh")
        self.assertEqual(self.info(lambda d: d["path"].endswith("run.sh"))["executable"], False)
        (folder / "run.sh").chmod(0o755)
        self.assertTrue(self.info(lambda d: d["executable"])["executable"])

    def test_an_archive_left_and_entered_again(self):
        def there(d):
            return bool(d.get("file")) and Path(d["file"]).exists()
        pack = self.work / "pack.zip"
        self.app.call("probe", "pane", "true")
        self.app.call("probe", "look", pack, pack / "a.txt")
        first = self.info(there)
        self.assertTrue(there(first), first)
        self.app.call("probe", "pane", "false")
        self.app.call("probe", "go", self.work, "")
        end = time.monotonic() + 10
        while Path(first["file"]).exists() and time.monotonic() < end:
            time.sleep(0.05)
        self.assertFalse(Path(first["file"]).exists())
        self.app.call("probe", "look", pack, pack / "a.txt")
        # Picked before the pane shows: a pane with nothing to show forgets the file by itself
        end = time.monotonic() + 10
        while self.app.call("probe", "picked") != str(pack / "a.txt") and time.monotonic() < end:
            time.sleep(0.05)
        self.app.call("probe", "pane", "true")
        again = self.info(there)
        self.assertTrue(there(again), again)

    def test_findmnt_ends_with_files(self):
        pidfile, end = self.app.home / "findmnt.pid", time.monotonic() + 15
        while not (pidfile.exists() and pidfile.read_text().strip()) and time.monotonic() < end:
            time.sleep(0.05)
        pid = int(pidfile.read_text())
        os.kill(self.app.proc.pid, signal.SIGKILL)
        end = time.monotonic() + 5
        while time.monotonic() < end:
            try:
                if Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z":
                    return
            except OSError:
                return
            time.sleep(0.05)
        os.kill(pid, signal.SIGKILL)
        self.fail("findmnt went on alone")


if __name__ == "__main__":
    unittest.main()
