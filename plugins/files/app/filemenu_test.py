#!/usr/bin/env python3
"""Which rows Files' right-click menu offers (FileMenu.js, #4324): `.github/ci/check.py --test
plugins/files/app/filemenu_test.py`. A file, a folder, several, an archive, the trash, an archive's inside and the
picker each get only the rows that apply; the free space gets New File, Paste only with files on the clipboard, the
order and Hidden Files. Every row's id is one FileMenu.qml runs.

The .js is QML's JavaScript, so it runs in Quickshell (offscreen), as the kit's printable_test.py does."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
JS = HERE / "FileMenu.js"
QML = HERE / "FileMenu.qml"

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Rows
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const cases = %s, out = {}
            for (const k in cases) {
                const c = cases[k]
                out[k] = c.space ? Rows.space(c.at) : Rows.files(c.rows, c.at)
            }
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

AT = {"trash": False, "archive": False, "searching": False, "picker": False, "clipFiles": False, "bookmarked": False, "backup": False,
      "sortBy": "name", "reversed": False, "hidden": False, "empty": False}
PDF = {"name": "report.pdf"}
DIR = {"name": "Projects", "dir": True}
ZIP = {"name": "backup.zip"}
SONG = {"name": "song.mp3"}


def at(**kw):
    return dict(AT, **kw)


CASES = {
    "file": {"rows": [PDF], "at": at()},
    "folder": {"rows": [DIR], "at": at()},
    "folderClip": {"rows": [DIR], "at": at(clipFiles=True, bookmarked=True)},
    "three": {"rows": [PDF, SONG, DIR], "at": at()},
    "folders": {"rows": [DIR, {"name": "Music", "dir": True}], "at": at()},
    "archive": {"rows": [ZIP], "at": at()},
    "song": {"rows": [SONG], "at": at()},
    "trash": {"rows": [PDF, SONG], "at": at(trash=True)},
    "inside": {"rows": [PDF], "at": at(archive=True)},
    "picker": {"rows": [PDF], "at": at(picker=True)},
    "space": {"space": True, "at": at()},
    "spaceClip": {"space": True, "at": at(clipFiles=True, sortBy="size", reversed=True, hidden=True)},
    "spaceSearch": {"space": True, "at": at(searching=True, clipFiles=True)},
    "spaceInside": {"space": True, "at": at(archive=True)},
    "spaceTrash": {"space": True, "at": at(trash=True)},
    "spaceTrashEmpty": {"space": True, "at": at(trash=True, empty=True)},
    "fileBackup": {"rows": [PDF], "at": at(backup=True)},
    "threeBackup": {"rows": [PDF, SONG, DIR], "at": at(backup=True)},
    "trashBackup": {"rows": [PDF], "at": at(trash=True, backup=True)},
    "insideBackup": {"rows": [PDF], "at": at(archive=True, backup=True)},
    "spaceBackup": {"space": True, "at": at(backup=True)},
    "spacePicker": {"space": True, "at": at(picker=True, clipFiles=True)},
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class FileMenu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % (JS.as_uri(), json.dumps(CASES)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("FileMenu.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def ids(self, case):
        return [r["id"] for r in self.out[case]]

    def test_a_file(self):
        self.assertEqual(self.ids("file"), ["open", "openWith", "quickLook", "copy", "cut", "rename", "compress", "mail",
                                            "print", "copyPath", "info", "trash"])

    def test_a_folder_has_no_mail_or_print_but_a_bookmark(self):
        ids = self.ids("folder")
        self.assertIn("bookmark", ids)
        for no in ("mail", "print", "pasteInto", "extract"):
            self.assertNotIn(no, ids)
        self.assertEqual(self.out["folder"][ids.index("bookmark")]["text"], "Bookmark")

    def test_paste_into_a_folder_only_with_files_on_the_clipboard(self):
        ids = self.ids("folderClip")
        self.assertIn("pasteInto", ids)
        self.assertEqual(self.out["folderClip"][ids.index("bookmark")]["text"], "Remove Bookmark")

    def test_several_leave_out_what_takes_one(self):
        ids = self.ids("three")
        for no in ("open", "rename", "quickLook", "info", "bookmark"):
            self.assertNotIn(no, ids)
        for yes in ("openWith", "copy", "compress", "mail", "print", "trash"):
            self.assertIn(yes, ids)
        self.assertEqual(self.out["three"][ids.index("copyPath")]["text"], "Copy Paths")

    def test_folders_alone_cant_be_mailed_or_printed(self):
        ids = self.ids("folders")
        self.assertNotIn("mail", ids)
        self.assertNotIn("print", ids)

    def test_an_archive_opens_in_its_app_and_extracts(self):
        ids = self.ids("archive")
        self.assertEqual(ids[:3], ["openApp", "extract", "look"])
        self.assertNotIn("open", ids)
        self.assertNotIn("print", ids)

    def test_a_sound_isnt_printed(self):
        self.assertNotIn("print", self.ids("song"))

    def test_the_trash(self):
        self.assertEqual(self.ids("trash"), ["restore", "delete"])
        self.assertEqual(self.out["trash"][1]["text"], "Delete 2 Items for Good")

    def test_an_archives_inside_changes_nothing(self):
        self.assertEqual(self.ids("inside"), ["quickLook", "copy"])

    def test_the_picker_offers_a_new_folder_alone(self):
        self.assertEqual(self.ids("picker"), ["newFolder"])
        self.assertEqual(self.ids("spacePicker"), ["newFolder"])

    def test_previous_versions_only_with_a_backup_and_of_one(self):
        self.assertNotIn("versions", self.ids("file"))
        self.assertIn("versions", self.ids("fileBackup"))
        self.assertIn("folderVersions", self.ids("spaceBackup"))
        for case in ("threeBackup", "trashBackup", "insideBackup"):
            self.assertNotIn("versions", self.ids(case), case)

    def test_the_free_space(self):
        self.assertEqual(self.ids("space"), ["newFile", "newFolder", "terminal", "sort:name", "sort:modified",
                                             "sort:size", "sort:type", "hidden"])
        rows = {r["id"]: r for r in self.out["space"]}
        self.assertEqual(rows["sort:name"].get("detail"), "↑")
        self.assertIsNone(rows["sort:size"].get("detail"))
        self.assertIs(rows["hidden"]["checked"], False)

    def test_paste_the_order_and_hidden_as_they_stand(self):
        ids = self.ids("spaceClip")
        self.assertEqual(ids[:3], ["newFile", "newFolder", "paste"])
        rows = {r["id"]: r for r in self.out["spaceClip"]}
        self.assertEqual(rows["sort:size"]["detail"], "↓")
        self.assertIs(rows["hidden"]["checked"], True)

    def test_a_search_and_an_archive_make_nothing(self):
        for case in ("spaceSearch", "spaceInside"):
            ids = self.ids(case)
            for no in ("newFile", "newFolder", "paste"):
                self.assertNotIn(no, ids, case)
            self.assertIn("terminal", ids)

    def test_the_trash_space_empties_it_when_it_has_something(self):
        self.assertEqual(self.ids("spaceTrash"), ["empty"])
        self.assertEqual(self.ids("spaceTrashEmpty"), [])

    def test_lines_part_the_kinds_and_set_the_trash_apart(self):
        lined = lambda case: [r["id"] for r in self.out[case] if r.get("line")]
        self.assertEqual(lined("file"), ["copy", "info", "trash"])
        self.assertEqual(lined("trash"), ["delete"])
        self.assertEqual(lined("space"), ["terminal"])
        self.assertEqual(lined("picker"), [])

    def test_every_row_has_its_action_and_a_key_where_one_exists(self):
        src = QML.read_text()
        handled = set(re.findall(r'case "(\w+)":', src))
        for case, rows in self.out.items():
            for r in rows:
                if r["id"].startswith("sort:"):
                    continue
                self.assertIn(r["id"], handled, case)
        keyless = {"copyPath", "pasteInto", "hidden", "folderVersions"}
        for rows in self.out.values():
            for r in rows:
                if not r["id"].startswith("sort:") and r["id"] not in keyless:
                    self.assertTrue(r["keys"], r["id"])


if __name__ == "__main__":
    unittest.main()
