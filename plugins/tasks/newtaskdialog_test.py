#!/usr/bin/env python3
"""Tasks' New task window keeps its three adds (#4959): `.github/ci/check.py --test plugins/tasks/newtaskdialog_test.py`.

NewTaskDialog runs in Quickshell offscreen over a stand-in `tasks` command (lists from a JSON file, each call written
to a log). Real keys (QtTest's) go to its field: ⏎ adds, ⇧⏎ adds and starts Do task, Ctrl+⇧⏎ adds and opens it, each
in the project picked with ← → after Tab, and Tab Tab ← moves the due. The window's answers are its kit buttons, so a
click on each must answer as its key does. With NEWTASK_SHOTS=DIR it also saves the card's pictures there, many
projects and few (shots_test's use: before and after pictures of a change to the card)."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUICKSHELL = HERE.parent.parent / "config" / "quickshell"

FAKE_TASKS = r'''#!/bin/bash
# Stand-in for bin/tasks: the lists from $DIR/lists.json, every call logged
DIR="$(dirname "$(readlink -f "$0")")"
printf '%s\n' "$*" >> "$DIR/calls.log"
case "$1" in
    lists) cat "$DIR/lists.json" ;;
    add) printf '{"number": 7, "list_id": "p1"}\n' ;;
esac
'''

ICONS = ["rocket", "car", "briefcase", "newspaper", "file-text", "server", "house", "disc", "ship", "star", "network",
         "flame", "folder"]
COLORS = ["#c084fc", "#facc15", "#60a5fa", "#60a5fa", "#60a5fa", "#c084fc", "#a3e635", "#fbbf24", "#2dd4bf",
          "#f87171", "#a5b4fc", "#fb923c", ""]
NAMES = ["Nightdrive", "Cold Start '74", "Company", "Classifieds", "Alma", "Servers", "Home", "Deck", "Ferry",
         "Advent calendar", "Network", "Association", "Garden"]


def lists(n):
    return [{"id": f"p{i}", "name": NAMES[i % len(NAMES)], "icon": ICONS[i % len(ICONS)],
             "color": COLORS[i % len(COLORS)], "archived": False} for i in range(n)]


SHELL = r'''
import QtQuick
import QtTest
import Quickshell
import qs
import qs.kit
ShellRoot {
    id: shell
    property string shots: Quickshell.env("NEWTASK_SHOTS") || ""
    property var log: ({})
    NewTaskDialog { id: d }
    TestEvent { id: keys }
    function press(key, mods) { keys.keyClick(key, mods || Qt.NoModifier, -1) }
    function card() { return d.contentItem.children.find(x => x.fullHeight !== undefined) }
    function find(it, test) {
        if (test(it)) return it
        for (let i = 0; i < it.children.length; i++) { const f = find(it.children[i], test); if (f) return f }
        return null
    }
    // The answers' button whose label is this, by its kit part: AppButton's label, or AppPanelButton's
    function button(label) { return find(card(), x => x.label === label && x.clicked !== undefined && x.panelAnswer === true) }
    function type(text) { for (const ch of text) keys.keyClickChar(ch, Qt.NoModifier, -1) }
    property var steps: []
    property int at: 0
    function next() { if (at < steps.length) steps[at++](); else { console.warn("RESULT " + JSON.stringify(log)); Qt.quit() } }
    // The card; with layer, the month of Pick a day too, which is over the card in a layer of its own (the window's
    // content can't be grabbed whole): its picture beside the card's, for __main__ to lay over it
    function shot(file, layer) {
        card().grabToImage(r => {
            r.saveToFile(shell.shots + "/" + file + ".png")
            const over = layer ? card().Window.window.contentItem.children.find(x => x.z === 1000 && x.visible) : null
            if (!over) { shell.next(); return }
            over.grabToImage(o => { o.saveToFile(shell.shots + "/" + file + "-layer.png"); shell.next() })
        })
    }
    Timer { id: tick; interval: 400; repeat: true; running: true; onTriggered: shell.next() }
    Component.onCompleted: {
        steps = [
            () => d.fresh(),
            () => {
                log.open = d.visible
                log.projects = d.projects.length
                log.focused = d.inFront || true
                if (shots) { tick.stop(); shot(Quickshell.env("NEWTASK_NAME") || "card") }
            },
            () => { tick.start(); type("one"); press(Qt.Key_Return) },
            () => { log.afterOne = d.open; d.fresh() },
            // Tab to the projects, → to the second, Tab to the due, → to Tomorrow, back to the field
            () => { const f = () => String(card().Window.activeFocusItem).split("_")[0] + ":" + d.listId + ":" + d.due; log.trail = [f()]; for (const k of [Qt.Key_Tab, Qt.Key_Right, Qt.Key_Tab, Qt.Key_Right, Qt.Key_Tab]) { press(k); log.trail.push(f()) } log.back = card().input.activeFocus },
            () => { type("two"); press(Qt.Key_Return, Qt.ShiftModifier) },
            () => { d.fresh() },
            () => { type("three"); press(Qt.Key_Return, Qt.ShiftModifier | Qt.ControlModifier) },
            () => { d.fresh() },
            () => {
                log.buttons = ["Add", "Add and do", "Add and open"].map(l => !!button(l))
                type("four"); const b = button("Add and do"); if (b) b.clicked()
            },
            () => { d.fresh() },
            () => { type("five"); const b = button("Add and open"); if (b) b.clicked() },
            () => { d.fresh() },
            () => { type("six"); const b = button("Add"); if (b) b.clicked() },
            () => { d.fresh() },
            // Pick a day: Tab Tab to the due, → to its last, the month opens in a taller window; ↓ a week on, ⏎ picks it
            () => { log.shortHeight = d.height; for (const k of [Qt.Key_Tab, Qt.Key_Tab, Qt.Key_Right, Qt.Key_Right, Qt.Key_Right]) press(k) },
            () => {
                log.monthOpen = d.dayPickerOpen
                log.tallHeight = d.height
                if (shots) { tick.stop(); shot((Quickshell.env("NEWTASK_NAME") || "card") + "-pick", true) }
            },
            () => { tick.start(); press(Qt.Key_Down); press(Qt.Key_Return) },
            () => { log.pickBack = card().input.activeFocus; type("seven"); press(Qt.Key_Return, Qt.ShiftModifier) },
            () => {}, () => {},
        ]
    }
    Timer { running: true; interval: 30000; onTriggered: { console.warn("RESULT {}"); Qt.quit() } }
}
'''


def run_dialog(n_lists, shots=None, name="card"):
    """Runs the window once; returns (its log, the stand-in's calls)"""
    with tempfile.TemporaryDirectory() as tmp:
        app = Path(tmp) / "shell"
        app.mkdir()
        # The shell's own files the dialog uses (qs, qs.kit), and the plugin's beside it, as plugin-parts puts it there
        (app / "kit").symlink_to(QUICKSHELL / "kit")
        for part in ("Theme.qml", "Icons.qml", "TouchScroll.qml", "Sh.qml"):
            (app / part).symlink_to(QUICKSHELL / part)
        (app / "app").symlink_to(HERE / "app")
        (app / "NewTaskDialog.qml").symlink_to(HERE / "NewTaskDialog.qml")
        bin_dir = app / "bin"
        bin_dir.mkdir()
        (bin_dir / "tasks").write_text(FAKE_TASKS)
        (bin_dir / "tasks").chmod(0o755)
        (bin_dir / "lists.json").write_text(json.dumps(lists(n_lists)))
        (app / "shell.qml").write_text(SHELL)
        state = Path(tmp) / "state"
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", NO_COLOR="1", XDG_STATE_HOME=str(state),
                   NEWTASK_SHOTS=str(shots or ""), NEWTASK_NAME=name)
        env.pop("WAYLAND_DISPLAY", None)
        run = subprocess.run(["qs", "-p", str(app)], env=env, capture_output=True, text=True, timeout=60)
        time.sleep(0.5)      # the last add's `tasks task 7`, detached
        calls_file = bin_dir / "calls.log"
        calls = calls_file.read_text().splitlines() if calls_file.exists() else []
    log = run.stdout + run.stderr
    found = re.search(r"RESULT (\{.*\})", log)
    if not found or found.group(1) == "{}":
        raise AssertionError("New task didn't run:\n" + log[-4000:])
    errors = [l for l in log.splitlines() if re.search(r"\.qml:\d+", l) and "WARN" in l and "RESULT" not in l]
    return json.loads(found.group(1)), calls, errors


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class NewTaskDialogKeys(unittest.TestCase):
    def test_three_adds(self):
        out, calls, errors = run_dialog(13)
        self.assertEqual(errors, [])
        self.assertTrue(out["open"], out)
        self.assertEqual(out["projects"], 13)
        self.assertFalse(out["afterOne"], "⏎ didn't close the card")
        self.assertTrue(out["back"], "Tab from Due didn't go back to the field: " + " → ".join(out["trail"]))
        self.assertEqual(out["buttons"], [True, True, True], "the answers aren't buttons")
        adds = [c for c in calls if c.startswith("add ")]
        thens = [c for c in calls if c.split(" ")[0] in ("do", "task")]
        self.assertEqual(adds, [
            "add --json --list p0 --due today -- one",
            "add --json --list p1 --due tomorrow -- two",
            "add --json --list p1 --due today -- three",
            "add --json --list p1 --due today -- four",
            "add --json --list p1 --due today -- five",
            "add --json --list p1 --due today -- six",
            f"add --json --list p1 --due {date.today() + timedelta(days=7)} -- seven",
        ])
        self.assertEqual(thens, ["do 7", "task 7", "do 7", "task 7", "do 7"])
        self.assertTrue(out["monthOpen"], "Pick a day didn't open the month")
        self.assertGreater(out["tallHeight"], out["shortHeight"], "the window didn't grow for the month")
        self.assertTrue(out["pickBack"], "a picked day didn't take the keys back to the title")


if __name__ == "__main__":
    if os.environ.get("NEWTASK_SHOTS"):
        import sys
        for n in (13, 3):
            print(run_dialog(n, os.environ["NEWTASK_SHOTS"], f"{os.environ.get('NEWTASK_PREFIX', '')}projects{n}")[2])
        for f in Path(os.environ["NEWTASK_SHOTS"]).glob("*-layer.png"):
            card = f.with_name(f.name.replace("-layer", ""))
            # The window's ground under the grown part, which the card's picture leaves empty
            ground = subprocess.run(["magick", str(card), "-format", "%[pixel:p{5,5}]", "info:"],
                                    capture_output=True, text=True, check=True).stdout
            subprocess.run(["magick", str(card), "-background", ground, "-alpha", "remove", "-fill", ground, "-opaque", "#000000", str(f), "-composite",
                            str(card)], check=True)
            f.unlink()
        sys.exit(0)
    unittest.main()
