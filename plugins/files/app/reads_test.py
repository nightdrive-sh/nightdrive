#!/usr/bin/env python3
"""What Files reads, and when (#5778): `.github/ci/check.py --test plugins/files/app/reads_test.py`.
A folder's rows are built once as it is entered, and a filter or an order works on the rows already read; the preview
reads a file again only when its size or time changed, or on ⌘R; the columns read no folder while the list or the grid
shows; and one findmnt tells every window's sidebar of a mount, one that comes during a read too.

The parts run in Quickshell (offscreen), from links to the app's files beside a test shell, with a made-up window, a
helper and a findmnt that write down their calls."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

HELPER = '''
import json, sys, time
with open(%(log)r, "a") as f:
    f.write(sys.argv[-1] + "\\n")
if sys.argv[-1] == "places":
    time.sleep(1.5)
    print(json.dumps({"pinned": [], "bookmarks": [], "devices": [], "trash": 0, "downloads": "", "standard": []}))
else:
    print(json.dumps({"path": sys.argv[-1], "kind": "File", "modified": "2025-01-02T03:04:05"}))
'''
# A mount told at 2.0 s (the first reads are over) and another at 3.5 s, in the middle of the reads the first one set off
FINDMNT = "#!/bin/sh\necho findmnt >> '%(log)s'\nsleep 2.2\necho mount\nsleep 1.5\necho mount\nexec sleep 20\n"

RUNNER = """
import QtQuick
import Quickshell
import qs
import qs.kit
ShellRoot {
    id: shell
    property var out: ({})
    AppLook { id: look }
    QtObject {
        id: win
        property string helper: "%(helper)s"
        property string home: "%(dir)s"
        property bool active: true
        property string path: "%(dir)s"
        property var picked: null
        property bool loading: false
        property bool fresh: true
        property var rows: []
        property int current: -1
        property var marks: ({})
        property var marked: []
        property real markedSize: 0
        property string filter: ""
        property bool searching: false
        property bool trashShown: false
        property bool inArchive: false
        property bool showHidden: false
        property string sortBy: "name"
        property bool reversed: false
        property bool previewShown: true
        property var archive: ({ file: "", loading: false, error: "" })
        property var quick: ({ open: false })
        function tilde(p) { return p }
    }
    function file(name, size, time) { return { name: name, path: "/made/" + name, dir: false, size: size, modified: new Date(time) } }
    function dir(name) { return { name: name, path: "%(dir)s/" + name, dir: true, size: 0, modified: new Date(1) } }

    Folder {
        id: folder
        path: "%(dir)s"
        property int built: 0
        onRebuilt: built++
    }
    FloatingWindow {        // an item is only visible in one
        Preview { id: preview; c: look; app: win; file: null; visible: false }
        ColumnView { id: columns; c: look; app: win; width: 1000; height: 600; visible: false }
    }
    Places { id: one; app: win }
    Places { id: two; app: win }

    readonly property var steps: [
        () => { preview.visible = true; preview.file = file("a", 1, 1000); win.picked = dir("sub") },
        () => {
            out.entered = folder.built
            const all = folder.all
            folder.filter = "B"; out.filtered = folder.rows.map(r => r.name)
            folder.reversed = true; out.reversed = folder.rows.map(r => r.name)
            folder.filter = ""; out.whole = folder.rows.map(r => r.name)
            folder.reversed = false
            out.kept = folder.all.length === all.length && folder.all.every(r => all.indexOf(r) >= 0)
            out.hidden = columns.peek
            preview.file = file("a", 1, 1000)            // the rows came anew, the file as it was
        },
        () => { preview.file = file("a", 2, 1000) },     // grown
        () => { preview.file = file("a", 2, 2000) },     // touched
        () => { preview.again() },                       // ⌘R
        () => {
            columns.visible = true; out.shown = columns.peek
            columns.visible = false; out.hiddenAgain = columns.peek
            win.picked = dir("two")
            columns.visible = true; out.shownAgain = columns.peek
            columns.visible = false
        }
    ]
    property int at: 0
    Timer {
        running: true; repeat: true; interval: 700
        onTriggered: if (shell.at < shell.steps.length) shell.steps[shell.at++]()
    }
    Timer { running: true; interval: 8500; onTriggered: { console.warn("RESULT " + JSON.stringify(shell.out)); Qt.quit() } }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class Reads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            made, app, bin_, log = tmp / "d", tmp / "app", tmp / "bin", tmp / "log"
            for d in (made / "sub", made / "two", app, bin_):
                d.mkdir(parents=True)
            for name in ("b1.txt", "b10.txt", "b2.txt", "c.txt"):
                (made / name).write_text("x")
            for f in HERE.iterdir():
                if f.name not in ("shell.qml", "picker.qml") and f.suffix != ".py":
                    (app / f.name).symlink_to(f.resolve())
            (tmp / "lib").symlink_to(HERE.parent / "lib")        # Folder's listing.py
            (tmp / "helper.py").write_text(HELPER % {"log": str(log)})
            (bin_ / "findmnt").write_text(FINDMNT % {"log": log})
            (bin_ / "findmnt").chmod(0o755)
            (app / "shell.qml").write_text(RUNNER % {"helper": tmp / "helper.py", "dir": made})
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_CACHE_HOME=str(tmp / "cache"),
                       PATH=f"{bin_}:{os.environ['PATH']}")
            run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
            text = run.stdout + run.stderr
            line = next((x for x in text.splitlines() if "RESULT " in x), None)
            if line is None:
                raise AssertionError("no result from qs:\n" + text)
            cls.out = json.loads(line.split("RESULT ", 1)[1])
            cls.dir, cls.calls, cls.text = str(made), log.read_text().splitlines(), text

    def test_a_folder_entered_is_built_once(self):
        self.assertEqual(self.out["entered"], 1, self.text)

    def test_filter_and_order_work_on_the_rows_read(self):
        self.assertEqual(self.out["filtered"], ["sub", "b1.txt", "b2.txt", "b10.txt"])
        self.assertEqual(self.out["reversed"], ["sub", "b10.txt", "b2.txt", "b1.txt"])
        self.assertEqual(self.out["whole"], ["two", "sub", "c.txt", "b10.txt", "b2.txt", "b1.txt"])
        self.assertTrue(self.out["kept"])

    def test_the_preview_reads_a_changed_file_and_on_reload(self):
        # The first, grown, touched, ⌘R: not the same file in new rows
        self.assertEqual(self.calls.count("/made/a"), 4, self.calls)

    def test_hidden_columns_read_nothing(self):
        self.assertEqual((self.out["hidden"], self.out["hiddenAgain"]), ("", ""))
        self.assertEqual((self.out["shown"], self.out["shownAgain"]), (self.dir + "/sub", self.dir + "/two"))

    def test_one_findmnt_tells_all_and_no_mount_is_missed(self):
        self.assertEqual(self.calls.count("findmnt"), 1)
        # Two windows: at the start, after the first mount, and after the second, which came during that read
        self.assertEqual(self.calls.count("places"), 6, self.calls)


if __name__ == "__main__":
    unittest.main()
