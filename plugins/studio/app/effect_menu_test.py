#!/usr/bin/env python3
"""The Effects page's right-click menu (#5363): a right click on an effect in the list picks it and opens its menu
(Turn Off, Duplicate, Reset to Defaults, Move to Top / Bottom where it can move, Delete), and each of those changes
the track's chain, sends the engine the track as it now is and is one undo step; the picked effect follows. A right
click on the list's empty room opens + Effect's menu, whose kind adds one. Real right clicks (QtTest) on
EffectsPanel.qml with Song.qml and a stub engine, in a Quickshell window, offscreen; the rows are picked through the
menu as a click on them would.

    .github/ci/check.py --test plugins/studio/app/effect_menu_test.py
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
import "effects.js" as Effects
ShellRoot {
    FloatingWindow {
        id: win
        implicitWidth: 900; implicitHeight: 300
        AppLook { id: look }
        property var sent: null
        QtObject {
            id: eng
            function send(o) { if (o.cmd === "track") win.sent = o.track.effects || [] }
        }
        Song { id: song; engine: eng }
        Item {
            id: all
            anchors.fill: parent
            EffectsPanel { id: panel; anchors.fill: parent; c: look; song: song; track: song.track }
        }
        TestCase {
            id: tc; when: false; name: "effectmenu"
            function find(from, name) {
                if (from.objectName === name) return from
                for (const c of from.children || []) { const hit = find(c, name); if (hit) return hit }
                return null
            }
            readonly property var chain: find(panel, "effectChain")
            readonly property var rowMenu: find(panel, "effectRowMenu")
            readonly property var addMenu: find(panel, "addEffectMenu")
            function order() { return (song.track.effects || []).map(e => e.type + (e.on ? "" : "(off)")) }
            function rowY(j) { return chain.mapToItem(all, 0, j * (chain.rowHeight + chain.gap) + chain.rowHeight / 2).y }
            function colX() { return chain.mapToItem(all, 50, 0).x }
            // Right click on row j: what the menu offers, and which effect is picked
            function open(j) {
                mouseClick(all, colX(), rowY(j), Qt.RightButton); wait(50)
                return [rowMenu.shown, rowMenu.items.map(r => r.id), panel.picked]
            }
            // A row picked as a click on it would; then the order, the picked one, whether the engine got the chain
            // as the song now has it, and whether it was one undo step
            function choose(id) {
                const undos = song.undoStack.length
                win.sent = null
                rowMenu.pick(rowMenu.items.findIndex(r => r.id === id), 0)
                wait(50)
                return [order(), panel.picked, JSON.stringify(win.sent) === JSON.stringify(song.track.effects || []),
                        song.undoStack.length - undos]
            }
            function go() {
                const out = {}
                song.open({ tracks: [{ id: 1, kind: "drums", kit: "808", notes: [] }] }, "/nonexistent/x.studio")
                song.addEffect(0, "drive"); song.addEffect(0, "chorus"); song.addEffect(0, "reverb")
                panel.current = 0
                wait(100)
                out.first = open(0); rowMenu.close()
                out.last = open(2); rowMenu.close()
                out.middle = open(1)
                out.off = choose("toggle"); song.undo()
                open(1); out.duplicate = choose("duplicate"); song.undo()
                song.setEffectParam(0, 1, "mix", 0.93)
                open(1); out.reset = choose("reset")
                out.resetParams = JSON.stringify(song.track.effects[1].params) === JSON.stringify(Effects.make("chorus").params)
                song.undo()
                out.undoneReset = song.track.effects[1].params.mix
                open(1); out.top = choose("top"); song.undo()
                open(1); out.bottom = choose("bottom"); song.undo()
                open(1); out.delete = choose("delete"); song.undo()
                out.back = order()
                // The chain changed under the open menu (an undo by key): it closes rather than act on what is there now
                open(1); song.setEffectOn(0, 1, false); wait(50)
                out.closesOnChange = rowMenu.shown
                song.undo()
                // The empty room under the rows: + Effect's menu, a kind added at the end and picked
                mouseClick(all, colX(), chain.mapToItem(all, 0, chain.height - 10).y, Qt.RightButton); wait(50)
                out.empty = [addMenu.shown, rowMenu.shown, addMenu.items.slice(0, 3).map(r => r.id)]
                const undos = song.undoStack.length
                win.sent = null
                addMenu.pick(addMenu.items.findIndex(r => r.id === "eq"), 0); wait(50)
                out.added = [order(), panel.picked, JSON.stringify(win.sent) === JSON.stringify(song.track.effects),
                             song.undoStack.length - undos]
                console.warn("RESULT " + JSON.stringify(out))
                Qt.quit()
            }
        }
        Timer { running: true; interval: 300; onTriggered: { try { tc.go() } catch (e) { console.warn("RESULT " + JSON.stringify({ error: String(e) + e.stack })); Qt.quit() } } }
    }
}
"""


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class EffectMenu(unittest.TestCase):
    def test_each_row_changes_the_chain(self):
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
        chain = ["drive", "chorus", "reverb"]
        self.assertEqual(json.loads(found.group(1)), {
            "first": [True, ["toggle", "duplicate", "reset", "bottom", "delete"], 0],
            "last": [True, ["toggle", "duplicate", "reset", "top", "delete"], 2],
            "middle": [True, ["toggle", "duplicate", "reset", "top", "bottom", "delete"], 1],
            "off": [["drive", "chorus(off)", "reverb"], 1, True, 1],
            "duplicate": [["drive", "chorus", "chorus", "reverb"], 2, True, 1],
            "reset": [chain, 1, True, 1],
            "resetParams": True,
            "undoneReset": 0.93,
            "top": [["chorus", "drive", "reverb"], 0, True, 1],
            "bottom": [["drive", "reverb", "chorus"], 2, True, 1],
            "delete": [["drive", "reverb"], 0, True, 1],
            "back": chain,
            "closesOnChange": False,
            "empty": [True, False, ["eq", "compressor", "drive"]],
            "added": [chain + ["eq"], 3, True, 1],
        })
        self.assertNotRegex(log, r"binding loop|TypeError|ReferenceError")


if __name__ == "__main__":
    unittest.main()
