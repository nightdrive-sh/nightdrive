#!/usr/bin/env python3
"""What Files and Viewer offer to print (Printable.js, #3689): `.github/ci/check.py --test config/quickshell/kit/printable_test.py`.
PDFs, pictures and texts go as they are, Office documents only with LibreOffice there, folders and what isn't a
document (a sound, an archive) never; a name without an ending is left to `nightdrive printers print`, which looks at
its content. The Office endings must be the ones the command turns into PDFs (config/printers/send.py).

The .js is QML's JavaScript, so it runs in Quickshell (offscreen), as settle_test.py does."""

import ast
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
JS = HERE / "Printable.js"
SEND = HERE.parents[2] / "config" / "printers" / "send.py"

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Printable
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const names = %s, rows = %s
            const out = { kind: {}, pages: {}, office: Printable.OFFICE }
            for (const n of names) out.kind[n] = Printable.kind(n)
            for (const p of %s) out.pages[p] = Printable.pagesOk(p)
            const w = Printable.split(rows, true), wo = Printable.split(rows, false)
            out.with = w.ok.map(r => r.name); out.without = wo.ok.map(r => r.name); out.left = wo.left.map(r => r.name)
            console.warn("RESULT " + JSON.stringify(out))
            Qt.quit()
        }
    }
}
"""

NAMES = ["report.pdf", "Photo.JPG", "notes.txt", "README", "letter.docx", "budget.ods", "song.mp3", "backup.zip",
         "film.mkv", ".bashrc", "script.py", "IMG_1.HEIC", "IMG_2.heif", "pic.avif"]
ROWS = [{"name": "report.pdf"}, {"name": "letter.docx"}, {"name": "Projects", "dir": True}, {"name": "song.mp3"}]
PAGES = ["", "1-3,5", "1-3, 5", "8-", "2", "a", "1--3", "-3"]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Printable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % (JS.as_uri(), json.dumps(NAMES), json.dumps(ROWS), json.dumps(PAGES)))
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=30)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        if not found:
            raise AssertionError("Printable.js didn't run:\n" + log)
        cls.out = json.loads(found.group(1))

    def test_documents_pictures_and_texts_print_as_they_are(self):
        for n in ("report.pdf", "Photo.JPG", "notes.txt", "script.py", "IMG_1.HEIC", "IMG_2.heif", "pic.avif"):
            self.assertEqual(self.out["kind"][n], "direct", n)

    def test_office_documents_go_through_libreoffice(self):
        self.assertEqual(self.out["kind"]["letter.docx"], "office")
        self.assertEqual(self.out["kind"]["budget.ods"], "office")

    def test_sounds_archives_and_videos_are_not_offered(self):
        for n in ("song.mp3", "backup.zip", "film.mkv"):
            self.assertEqual(self.out["kind"][n], "", n)

    def test_a_name_without_an_ending_is_left_to_the_command(self):
        self.assertEqual(self.out["kind"]["README"], "direct")
        self.assertEqual(self.out["kind"][".bashrc"], "direct")

    def test_office_documents_only_with_libreoffice_and_never_folders(self):
        self.assertEqual(self.out["with"], ["report.pdf", "letter.docx"])
        self.assertEqual(self.out["without"], ["report.pdf"])
        self.assertEqual(self.out["left"], ["letter.docx", "Projects", "song.mp3"])

    def test_pages_as_lp_takes_them(self):
        ok = {p for p, v in self.out["pages"].items() if v}
        self.assertEqual(ok, {"", "1-3,5", "1-3, 5", "8-", "2"})

    def test_the_office_endings_are_the_commands(self):
        tree = ast.parse(SEND.read_text())
        office = next(ast.literal_eval(n.value) for n in ast.walk(tree)
                      if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "OFFICE_EXT")
        self.assertEqual({"." + e for e in self.out["office"]}, office)


if __name__ == "__main__":
    unittest.main()
