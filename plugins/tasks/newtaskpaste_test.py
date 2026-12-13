#!/usr/bin/env python3
"""A picture pasted (⌘V) in New task from anywhere (Hyper Space) goes with the task it adds (#5094):
`.github/ci/check.py --test plugins/tasks/newtaskpaste_test.py`.

The shell's card offscreen over the real lib/cli.py in a home of its own, the clipboard a fake wl-paste (a slow one, so
⏎ comes before the paste has) and Qt's own for text."""
import base64
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "config/quickshell/kit"))
import draftapp  # noqa: E402

# 1 × 1
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")

NEWTASK = r'''
import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
ShellRoot {
    NewTaskDialog { id: d }
    TestEvent { id: keys }
    TextEdit { id: clip }
    function card() { return d.contentItem.children.find(x => x.fullHeight !== undefined) }
    function find(it, test) {
        if (test(it)) return it
        for (const k of it.children) { const f = find(k, test); if (f) return f }
        return null
    }
    function row() { return find(card(), x => x.isPaste !== undefined) }
    IpcHandler {
        id: probe
        target: "probe"
        // As Hyper Space's: an open card is only brought forward
        function open(): void { if (d.open) d.raise(); else d.fresh() }
        function type(text: string): void { card().input.text = text }
        function copyText(text: string): void { clip.text = text; clip.selectAll(); clip.copy() }
        function paste(): void { keys.keyClick(Qt.Key_V, Qt.ControlModifier, -1) }
        function pasteAndAdd(): void { paste(); keys.keyClick(Qt.Key_Return, Qt.ShiftModifier, -1) }
        function enter(): void { keys.keyClick(Qt.Key_Return, Qt.ShiftModifier, -1) }
        function esc(): void { keys.keyClick(Qt.Key_Escape, Qt.NoModifier, -1) }
        // As Hyprland's ⌘W: the window's visible goes, its binding kept
        function close(): void { d.hide() }
        function read(): string {
            return JSON.stringify({ open: d.open, text: d.open ? card().input.text : "", hint: card().hint, height: d.height,
                                    files: row().files.map(f => f.path), ready: d.loaded || !d.open })
        }
    }
}
'''
# The plugin's command without its window: lib/cli.py; do and task only logged, with what the task had attached then
TASKS = r'''#!/bin/bash
case "$1" in
    do|task) echo "$1 $2 $(python3 "$CLI" attachments --json "$2" | python3 -c 'import json, sys; print(len(json.load(sys.stdin)["attachments"]))')" >> "$HOME/calls" ;;
    *) exec python3 "$CLI" "$@" ;;
esac
'''
WL_PASTE = r'''#!/bin/bash
sleep 0.3
[[ -f $HOME/clip.png ]] || { [[ $1 = --list-types ]] && echo text/plain; exit 0; }
if [[ $1 = --list-types ]]; then echo image/png; else cat "$HOME/clip.png"; fi
'''
NOTIFY = '#!/bin/bash\nprintf "%s\\n" "$*" >> "$HOME/told"\n'


class NewTaskPaste(draftapp.Base):
    def make(self):
        self.app = self.root / "shell"
        self.app.mkdir()
        for part in ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml", "Sh.qml"):
            (self.app / part).symlink_to(draftapp.QUICKSHELL / part)
        plugin = draftapp.REPO / "plugins/tasks"
        (self.app / "app").symlink_to(plugin / "app")
        (self.app / "NewTaskDialog.qml").symlink_to(plugin / "NewTaskDialog.qml")
        (self.app / "shell.qml").write_text(NEWTASK)
        self.home = Path(self.env["HOME"])
        for d, name, text in ((self.app / "bin", "tasks", TASKS), (self.home / "bin", "wl-paste", WL_PASTE),
                              (self.home / "bin", "notify-send", NOTIFY)):
            d.mkdir(exist_ok=True)
            (d / name).write_text(text)
            (d / name).chmod(0o755)
        for k in [k for k in self.env if k.startswith("NIGHTDRIVE_")]:
            del self.env[k]
        self.env.update(CLI=str(plugin / "lib/cli.py"), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1", PATH=f"{self.home / 'bin'}:{self.env['PATH']}")
        self.picture()
        self.start()
        self.ipc("open")
        self.assertTrue(draftapp.until(lambda: self.read().get("open") and self.read()["ready"]), self.log())

    def picture(self):
        (self.home / "clip.png").write_bytes(PNG)

    def cli(self, *args):
        r = subprocess.run([sys.executable, self.env["CLI"], *args], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def task(self, title):
        return next((t for t in self.cli("list", "--json", "--view", "all")["tasks"] if t["title"] == title), None)

    def kept(self):
        return [str(f) for f in self.home.glob("state/nightdrive/tasks/pasted/new/*")]

    def calls(self):
        f = self.home / "calls"
        return f.read_text().splitlines() if f.exists() else []

    def pasted(self):
        self.ipc("paste")
        self.assertTrue(draftapp.until(lambda: self.read()["files"]), self.log())

    def opened_with(self, path):
        """New task opened has it; opened before the shell has read its drafts it is empty, and has it once closed"""
        self.ipc("open")
        if draftapp.until(lambda: self.read().get("files") == [path], 1):
            return True
        self.ipc("close")
        return False

    def has_picture(self, title):
        """Added, Do task started with the picture there, and nothing left in Tasks' own folder"""
        self.assertTrue(draftapp.until(self.calls), self.log())
        t = self.task(title)
        self.assertTrue(t, title)
        self.assertEqual(self.calls(), [f"do {t['number']} 1"])
        self.assertTrue(draftapp.until(lambda: not self.kept()), self.kept())

    def test_a_picture_goes_with_the_task(self):
        low = self.read()["height"]
        self.ipc("type", "look at it")
        self.pasted()
        self.assertTrue(draftapp.until(lambda: self.read()["height"] > low), "the window didn't grow for the picture")
        self.assertEqual(self.read()["text"], "look at it")
        self.ipc("enter")
        self.has_picture("look at it")
        self.ipc("open")
        self.assertEqual(self.read()["files"], [])
        self.no_errors()

    def test_return_right_after_waits_for_the_paste(self):
        self.ipc("type", "quick")
        self.ipc("pasteAndAdd")
        self.assertTrue(self.read()["open"])
        self.has_picture("quick")
        self.assertFalse(self.read()["open"])

    def test_text_pastes_as_before_return_right_after_too(self):
        (self.home / "clip.png").unlink()
        self.ipc("copyText", "from the clipboard")
        self.ipc("pasteAndAdd")
        self.assertTrue(draftapp.until(self.calls), self.log())
        self.assertTrue(self.task("from the clipboard"))

    def test_esc_takes_it_away(self):
        self.pasted()
        self.assertEqual(len(self.kept()), 1)
        self.ipc("esc")
        self.assertTrue(draftapp.until(lambda: not self.kept()))
        # and one that comes only after Esc
        self.ipc("open")
        self.ipc("paste")
        self.ipc("esc")
        self.assertTrue(draftapp.until(self.kept))
        self.assertTrue(draftapp.until(lambda: not self.kept()))
        self.ipc("open")
        self.assertEqual(self.read()["files"], [])

    def test_a_kill_or_a_closed_window_keeps_it(self):
        self.pasted()
        path = self.kept()[0]
        self.on_disk(path)
        self.kill()
        self.start()
        self.assertTrue(draftapp.until(lambda: self.opened_with(path)), self.read())
        self.ipc("close")
        self.assertTrue(draftapp.until(lambda: not self.read()["open"]))
        self.assertEqual(self.kept(), [path])
        self.ipc("open")
        self.assertTrue(draftapp.until(lambda: self.read()["files"] == [path]), self.read())
        self.ipc("type", "after all")
        self.ipc("enter")
        self.has_picture("after all")

    def test_a_picture_gone_is_told_and_the_task_is_added(self):
        self.ipc("type", "without")
        self.pasted()
        Path(self.kept()[0]).unlink()
        self.ipc("enter")
        self.assertTrue(draftapp.until(self.calls), self.log())
        self.assertTrue(self.task("without"))
        self.assertTrue(draftapp.until((self.home / "told").exists))
        self.assertIn("was added without what you pasted", (self.home / "told").read_text())


if __name__ == "__main__":
    unittest.main()
