#!/usr/bin/env python3
"""Where a drag over Files' sidebar lands (SidebarDrop.js, #4569): `.github/ci/check.py --test
plugins/files/app/sidebardrop_test.py`. A folder on a row's middle goes into it, on its edges and in the gaps it is kept
there, on the free space it is the last bookmark; a file only ever goes into a row; a sidebar row only changes places.

The .js is QML's JavaScript, so it runs in Quickshell (offscreen), as filemenu_test.py does."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

JS = Path(__file__).resolve().parent / "SidebarDrop.js"

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Where
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            const out = %s.map(c => Where.at(c[0], c[1], c[2]))
            const room = [[50, 100, 200, 40], [100, 100, 200, 40], [239, 100, 200, 40], [240, 100, 200, 40]].map(a => Where.roomFor(...a))
            console.warn("RESULT " + JSON.stringify({ at: out, room: room }))
            Qt.quit()
        }
    }
}
"""


def row(kind, path, top, group=None):
    return {"kind": kind, "path": path, "top": top, "bottom": top + 36, **({"group": group} if group else {})}


# 36 px rows 2 px apart, 16 between the groups, as the sidebar lays them out
P1, P2 = row("place", "/h", 8), row("place", "/h/Docs", 46)          # -44, -82
B1, B2 = row("bookmark", "/w", 98), row("bookmark", "/x", 136)       # -134, -172
DISK, USB, TRASH = row("device", "/", 188), row("device", "", 226), row("trash", "", 278)
ROWS = [P1, P2, B1, B2, DISK, USB, TRASH]
SLOT = row("slot", "", 174, "bookmarks")
SLOTTED = [P1, P2, B1, B2, SLOT, row("device", "/", 226), row("trash", "", 278)]
BARE = [P1, P2, row("trash", "", 98)]                                 # no bookmarks


def how(folders=True, own=False, paths=("/new",)):
    return {"folders": folders, "own": own, "paths": list(paths)}


def keep(group, before, line, slot=False):
    return {"group": group, "before": before, "line": line, "slot": slot}


def into(r):
    return {"kind": r["kind"], "path": r["path"]}


ONE = how(own=True, paths=["/w"])
CASES = {
    "a row's middle: into it": (64, ROWS, how(), into(P2)),
    "its upper third: before it": (57, ROWS, how(), keep("places", "/h/Docs", 44)),
    "its lower third: before the next": (33, ROWS, how(), keep("places", "/h/Docs", 44)),
    "the last one's: the group's end": (80, ROWS, how(), keep("places", "", 82)),
    "between two rows": (135, ROWS, how(), keep("bookmarks", "/x", 134)),
    "the gap, nearer the first group": (86, ROWS, how(), keep("places", "", 82)),
    "the gap, nearer the bookmarks": (94, ROWS, how(), keep("bookmarks", "/w", 96)),
    "above all": (2, ROWS, how(), keep("places", "/h", 6)),
    "under the bookmarks": (185, ROWS, how(), keep("bookmarks", "", 172)),
    "a disk's edge: into it all the same": (189, ROWS, how(), into(DISK)),
    "a disk not mounted": (240, ROWS, how(), None),
    "between the disks and the trash": (270, ROWS, how(), None),
    "the trash": (300, ROWS, how(), into(TRASH)),
    "the free space": (500, ROWS, how(), keep("bookmarks", "", 172)),
    "the slot": (190, SLOTTED, how(), keep("bookmarks", "", 210, True)),
    "the free space with the slot open": (500, SLOTTED, how(), keep("bookmarks", "", 210, True)),
    "the last bookmark's edge with the slot open": (170, SLOTTED, how(), keep("bookmarks", "", 172)),
    "no bookmarks, near the first group": (84, BARE, how(), keep("places", "", 82)),
    "no bookmarks, further down": (95, BARE, how(), keep("bookmarks", "", 90)),
    "a file on a row's edge: into it": (47, ROWS, how(False), into(P2)),
    "a file between rows": (135, ROWS, how(False), None),
    "a file on the free space": (500, ROWS, how(False), None),
    "not known yet, an edge": (47, ROWS, how(None), None),
    "not known yet, the middle": (64, ROWS, how(None), into(P2)),
    "not known yet, the free space": (500, ROWS, how(None), None),
    "a folder on its own row": (116, ROWS, how(paths=["/w"]), None),
    "a sidebar row, another's upper half": (63, ROWS, ONE, keep("places", "/h/Docs", 44)),
    "a sidebar row, another's lower half": (65, ROWS, ONE, keep("places", "", 82)),
    "a sidebar row on itself": (100, ROWS, ONE, None),
    "a sidebar row on a disk": (200, ROWS, ONE, None),
    "a sidebar row on the trash": (300, ROWS, ONE, None),
    "a sidebar row on the free space": (500, ROWS, ONE, None),
}


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class SidebarDrop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "shell.qml").write_text(RUNNER % (JS.as_uri(), json.dumps([c[:3] for c in CASES.values()])))
            r = subprocess.run(["qs", "-p", tmp], capture_output=True, text=True, timeout=60,
                               env={**os.environ, "QT_QPA_PLATFORM": "offscreen", "NO_COLOR": "1"})
        line = next((x for x in (r.stdout + r.stderr).splitlines() if "RESULT " in x), None)
        if not line:
            raise AssertionError(r.stdout + r.stderr)
        cls.out = json.loads(line.split("RESULT ", 1)[1])

    def test_where_it_lands(self):
        for (name, case), got in zip(CASES.items(), self.out["at"]):
            with self.subTest(name):
                self.assertEqual(got, case[3])

    def test_the_slot_opens_only_where_no_row_moves_under_the_pointer(self):
        self.assertEqual(self.out["room"], [True, False, False, True])


if __name__ == "__main__":
    unittest.main()
