#!/usr/bin/env python3
"""A right click on a track in the track list (#5422) opens that track's menu and nothing else: the picked track (and
so its roll and the bottom panel's page) stays as it was, and the menu's rows act on the clicked track, not the picked
one. Moving, duplicating or deleting another track keeps the pick on the same track; a left click still picks. Real
clicks (QtTest) on TrackList.qml and TrackMenu.qml with Song.qml and a stub engine, in a Quickshell window,
offscreen; the menu's rows are picked as a click on them would.

    .github/ci/check.py --test plugins/studio/app/track_menu_test.py
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

RUNNER = """
import QtQuick
import QtTest
import Quickshell
import qs.kit
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 600; implicitHeight: 500
        AppLook { id: look }
        QtObject { id: eng; function send(o) {} }
        Song { id: song; engine: eng }
        Item {
            id: all
            anchors.fill: parent
            // Wired as Studio.qml has it
            TrackList {
                id: list
                width: 220; height: parent.height
                c: look
                tracks: song.project ? song.project.tracks : []
                picked: song.picked
                onPick: i => song.pick(i)
                onMenu: (row, pos, i) => menu.openAt(row, pos, i)
            }
            TrackMenu { id: menu; c: look; song: song }
        }
        TestCase {
            id: tc; when: false; name: "trackmenu"
            function find(from, name) {
                if (from.objectName === name) return from
                for (const c of from.children || []) { const hit = find(c, name); if (hit) return hit }
                return null
            }
            readonly property var rowMenu: find(menu, "trackRowMenu")
            function names() { return song.project.tracks.map(t => t.name) }
            function pickedName() { return song.project.tracks[song.picked].name }
            function click(i, button) {
                const r = find(list, "trackRow" + i)
                const at = r.mapToItem(all, 60, r.height / 2)
                mouseClick(all, at.x, at.y, button); wait(50)
            }
            // Right click on row i: whether the menu shows, and the picked track's name
            function open(i) { click(i, Qt.RightButton); return [rowMenu.shown, pickedName()] }
            function choose(id) {
                rowMenu.pick(rowMenu.items.findIndex(r => r.id === id), 0); wait(50)
                return [names(), pickedName()]
            }
            function go() {
                const out = {}
                const t = n => ({ id: n.charCodeAt(0), kind: "synth", name: n, notes: [] })
                song.open({ tracks: [t("A"), t("B"), t("C"), t("D")] }, "/nonexistent/x.studio")
                song.pick(1)
                wait(100)
                out.opened = open(2)
                out.mute = choose("mute").concat([song.project.tracks.map(x => !!x.mute)])
                open(3); out.up = choose("up")              // D above C, B still picked
                open(0); out.down = choose("down")          // A below B: B, now first, still picked
                open(3); out.duplicate = choose("duplicate")
                open(2); out.delete = choose("delete")
                // The picked track's own row: its menu acts on it, still picked
                open(0); out.own = choose("down")
                // A left click picks, as before
                click(2, Qt.LeftButton)
                out.left = [rowMenu.shown, pickedName()]
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class TrackMenuTarget(unittest.TestCase):
    def test_right_click_opens_the_menu_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name in ("kit", "qmldir"):
                    (Path(tmp) / f.name).symlink_to(f.resolve())
            shell = Path(tmp) / "shell.qml"
            shell.write_text(RUNNER)
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
            env.pop("WAYLAND_DISPLAY", None)
            run = subprocess.run(["qs", "-p", str(shell)], env=env, capture_output=True, text=True, timeout=40)
        log = run.stdout + run.stderr
        found = re.search(r"RESULT (\{.*\})", log)
        self.assertIsNotNone(found, log[-3000:])
        self.assertEqual(json.loads(found.group(1)), {
            "opened": [True, "B"],
            "mute": [["A", "B", "C", "D"], "B", [False, False, True, False]],
            "up": [["A", "B", "D", "C"], "B"],
            "down": [["B", "A", "D", "C"], "B"],
            "duplicate": [["B", "A", "D", "C", "C 2"], "B"],
            "delete": [["B", "A", "C", "C 2"], "B"],
            "own": [["A", "B", "C", "C 2"], "B"],
            "left": [False, "C"],
        })
        self.assertNotRegex(log, r"binding loop|TypeError|ReferenceError")


if __name__ == "__main__":
    unittest.main()
