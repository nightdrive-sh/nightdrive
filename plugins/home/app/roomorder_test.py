#!/usr/bin/env python3
"""Where a room goes in Home's sidebar (RoomOrder.js, #5085): `.github/ci/check.py --test
plugins/home/app/roomorder_test.py`. Dragged or with ⌘↑ ⌘↓, it takes the heading of the place it comes to, so a heading's
rooms are never cut in two.

The .js is QML's JavaScript, so it runs in Quickshell (offscreen), as Files' sidebardrop_test.py does."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

JS = Path(__file__).resolve().parent / "RoomOrder.js"

RUNNER = """
import QtQuick
import Quickshell
import "%s" as Order
ShellRoot {
    Timer {
        running: true; interval: 1
        onTriggered: {
            console.warn("RESULT " + JSON.stringify(%s.map(c => c[0] === "at" ? Order.at(c[1], c[2], c[3]) : Order.step(c[1], c[2], c[3]))))
            Qt.quit()
        }
    }
}
"""


def row(rid, group, top, over=0):
    return {"id": rid, "group": group, "head": top - over, "top": top, "bottom": top + 36}


# As the sidebar lays them out: 40 px headings, 36 px rows 2 px apart, 14 px before a room with no heading
KITCHEN, HALL = row("kitchen", "Down", 140, 40), row("hall", "Down", 178)        # heading 100–140, -176, -214
STUDY, ATTIC = row("study", "Up", 256, 40), row("attic", "Up", 294)              # heading 216–256, -292, -330
SHED = row("shed", "", 346, 14)                                                  # gap 332–346, -382
ROWS = [KITCHEN, HALL, STUDY, ATTIC, SHED]
GROUPED = ROWS[:4]


def to(index, group, line=None):
    return {"to": index, "group": group, **({} if line is None else {"line": line})}


AT = [
    ("on itself", (190, ROWS, "hall"), None),
    ("beside itself", (170, ROWS, "hall"), None),
    ("a row's upper half", (145, ROWS, "hall"), to(0, "Down", 138)),
    ("a row's lower half, under another heading", (285, ROWS, "kitchen"), to(2, "Up", 292)),
    ("a heading's lower half: first under it", (245, ROWS, "kitchen"), to(1, "Up", 254)),
    ("a heading's upper half: last of those above", (220, ROWS, "kitchen"), to(1, "Down", 214)),
    ("the same place under the next heading", (245, ROWS, "hall"), to(1, "Up", 254)),
    ("over the first heading: none", (105, ROWS, "hall"), to(0, "", 98)),
    ("over the sidebar's rows: the same", (20, ROWS, "shed"), to(0, "", 98)),
    ("the gap after a heading's rooms: theirs above, none below", (334, ROWS, "hall"), to(3, "Up", 330)),
    ("", (344, ROWS, "hall"), to(3, "", 344)),
    ("under the last, which has no heading", (600, ROWS, "study"), to(4, "", 382)),
    ("right under the last one: its heading", (338, GROUPED, "hall"), to(3, "Up", 330)),
    ("the free space: no heading", (600, GROUPED, "hall"), to(3, "", 344)),
    ("the last one out from under its heading", (600, GROUPED, "attic"), to(3, "", 344)),
    ("a room no longer there", (145, ROWS, "gone"), None),
]
STEP = [
    ("past a neighbour", (ROWS, "kitchen", 1), to(1, "Down")),
    ("under the next heading first", (ROWS, "hall", 1), to(1, "Up")),
    ("and the one above", (ROWS, "study", -1), to(2, "Down")),
    ("out from under the last", (ROWS, "attic", 1), to(3, "")),
    ("into it", (ROWS, "shed", -1), to(4, "Up")),
    ("out of the first", (ROWS, "kitchen", -1), to(0, "")),
    ("at the end", (ROWS, "shed", 1), None),
    ("no headings", ([{"id": "a"}, {"id": "b"}], "b", -1), to(0, "")),
]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell")
class RoomOrder(unittest.TestCase):
    def test_places(self):
        cases = [["at", *a] for _, a, _ in AT] + [["step", *a] for _, a, _ in STEP]
        with tempfile.TemporaryDirectory() as tmp:
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER % (JS.as_uri(), json.dumps(cases)))
            env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "XDG_RUNTIME_DIR": tmp}
            out = subprocess.run(["qs", "-p", str(shell), "--no-color"], env=env, capture_output=True, text=True, timeout=60)
        text = out.stdout + out.stderr
        line = next((ln for ln in text.splitlines() if "RESULT " in ln), None)
        self.assertIsNotNone(line, text[-2000:])
        got = json.loads(line.split("RESULT ", 1)[1])
        for (name, _, want), have in zip(AT + STEP, got, strict=True):
            with self.subTest(name):
                self.assertEqual(have, want)


if __name__ == "__main__":
    unittest.main()
