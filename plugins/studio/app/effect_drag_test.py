#!/usr/bin/env python3
"""An effect dragged in the Effects page's list moves it in the track's chain (#5349): the line shows the gap it would
land in while it is dragged, the engine gets the track with the effects in their new order, the moved one is picked,
and one undo puts the order back. A drag back to where it was, or let go beside the list, moves nothing and leaves no
undo step; a click still only picks. Real mouse events (QtTest) on EffectsPanel.qml with Song.qml and a stub engine,
in a Quickshell window, offscreen.

    .github/ci/check.py --test plugins/studio/app/effect_drag_test.py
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
        implicitWidth: 900; implicitHeight: 300
        AppLook { id: look }
        property var sent: []
        QtObject {
            id: eng
            function send(o) { if (o.cmd === "track") win.sent.push((o.track.effects || []).map(e => e.type)) }
        }
        Song { id: song; engine: eng }
        Item {
            id: all
            anchors.fill: parent
            EffectsPanel { id: panel; anchors.fill: parent; c: look; song: song; track: song.track }
        }
        TestCase {
            id: tc; when: false; name: "effectdrag"
            property point last
            function find(from, name) {
                if (from.objectName === name) return from
                for (const c of from.children || []) { const hit = find(c, name); if (hit) return hit }
                return null
            }
            readonly property var chain: find(panel, "effectChain")
            readonly property var line: find(panel, "dropLine")
            function order() { return (song.track.effects || []).map(e => e.type) }
            // The middle of row j, and the gap above row j, in the window
            function rowY(j) { return chain.mapToItem(all, 0, j * (chain.rowHeight + chain.gap) + chain.rowHeight / 2).y }
            function gapY(j) { return chain.mapToItem(all, 0, j * (chain.rowHeight + chain.gap) - chain.gap / 2).y }
            function to(x, y) { last = Qt.point(x, y); mouseMove(all, x, y, 10, Qt.LeftButton) }
            function drag(j, x, y) {
                const p = chain.mapToItem(all, 50, 0)
                mousePress(all, p.x, rowY(j))
                for (let i = 1; i <= 8; i++) to(p.x + (x - p.x) * i / 8, rowY(j) + (y - rowY(j)) * i / 8)
            }
            function release() { mouseRelease(all, last.x, last.y); wait(50) }
            function go() {
                const out = {}
                song.open({ tracks: [{ id: 1, kind: "drums", kit: "808", notes: [] }] }, "/nonexistent/x.studio")
                song.addEffect(0, "drive"); song.addEffect(0, "chorus"); song.addEffect(0, "reverb")
                panel.current = 0
                wait(100)
                const x = chain.mapToItem(all, 50, 0).x
                win.sent = []
                // The first under the last, the line in that gap meanwhile
                drag(0, x, gapY(3) - 2)
                out.line = [line.visible, Math.abs(line.mapToItem(all, 0, line.height / 2).y - gapY(3)) < 4]
                release()
                out.down = [order(), win.sent.slice(), panel.picked]
                song.undo()
                out.undone = order()
                // The last above the first
                drag(2, x, gapY(0) + 2)
                release()
                out.up = [order(), panel.picked]
                song.undo()
                // Back onto its own place, and let go beside the list: nothing, and no undo step
                const undos = song.undoStack.length
                win.sent = []
                drag(1, x, rowY(1) + 6)
                out.ownLine = line.visible
                release()
                drag(1, x + 400, gapY(3))
                release()
                out.still = [order(), win.sent.slice(), song.undoStack.length === undos]
                // A click picks, moves nothing
                mouseClick(all, x, rowY(2)); wait(50)
                out.click = [order(), panel.picked]
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class EffectDrag(unittest.TestCase):
    def test_drag_reorders_the_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in HERE.iterdir():
                if f.suffix in (".qml", ".js") and f.name != "shell.qml" or f.name == "kit":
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
            "line": [True, True],
            "down": [["chorus", "reverb", "drive"], [["chorus", "reverb", "drive"]], 2],
            "undone": ["drive", "chorus", "reverb"],
            "up": [["reverb", "drive", "chorus"], 0],
            "ownLine": False,
            "still": [["drive", "chorus", "reverb"], [], True],
            "click": [["drive", "chorus", "reverb"], 2],
        })
        self.assertNotRegex(log, r"binding loop|TypeError|ReferenceError")


if __name__ == "__main__":
    unittest.main()
