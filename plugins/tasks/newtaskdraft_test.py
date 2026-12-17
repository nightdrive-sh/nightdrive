#!/usr/bin/env python3
"""A task typed in New task's card and not added outlives the shell (#5048):
`.github/ci/check.py --test plugins/tasks/newtaskdraft_test.py`."""
import time
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "config/quickshell/kit"))
import draftapp  # noqa: E402


NEWTASK = r'''
import QtQuick
import Quickshell
import Quickshell.Io
ShellRoot {
    NewTaskDialog { id: d }
    Timer { id: reload; interval: 50; onTriggered: Quickshell.reload(false) }
    function card() { return d.contentItem.children.find(x => x.fullHeight !== undefined) }
    Timer { running: true; interval: 200; repeat: true; onTriggered: console.warn("STATE " + probe.read()) }
    IpcHandler {
        id: probe
        target: "probe"
        function open(): void { d.fresh() }
        function type(text: string): void { card().input.text = text; d.due = "tomorrow"; d.listId = "p2" }
        function esc(): void { card().answer(false) }
        function close(): void { d.visible = false }
        function add(): void { card().answer(true) }
        function read(): string { return JSON.stringify({ open: d.open, text: d.open ? card().input.text : "", due: d.due, list: d.listId, ready: d.loaded || !d.open }) }
        function reload(): void { reload.start() }
    }
}
'''
TASKS = r'''#!/bin/bash
case "$1" in
    lists) echo '[{"id": "p1", "name": "One"}, {"id": "p2", "name": "Two"}]' ;;
    add) sleep "$(cat "$(dirname "$0")/slow" 2>/dev/null || echo 0)"; echo '{"number": 7, "list_id": "p2"}' ;;
esac
'''


class NewTaskDraft(draftapp.Base):
    def make(self):
        self.app = self.root / "shell"
        self.app.mkdir()
        for part in ("kit", "Theme.qml", "Icons.qml", "TouchScroll.qml", "Sh.qml"):
            (self.app / part).symlink_to(draftapp.QUICKSHELL / part)
        (self.app / "app").symlink_to(draftapp.REPO / "plugins/tasks/app")
        (self.app / "NewTaskDialog.qml").symlink_to(draftapp.REPO / "plugins/tasks/NewTaskDialog.qml")
        (self.app / "bin").mkdir()
        (self.app / "bin/tasks").write_text(TASKS)
        (self.app / "bin/tasks").chmod(0o755)
        (self.app / "shell.qml").write_text(NEWTASK)

    def typed(self):
        self.ipc("open")
        self.assertTrue(draftapp.until(lambda: self.read().get("ready")))
        self.ipc("type", "buy a lamp")

    def has_it(self, r=None):
        r = r or self.read()
        return (r.get("open"), r.get("text"), r.get("due"), r.get("list")) == (True, "buy a lamp", "tomorrow", "p2")

    def test_after_a_kill_the_next_new_task_has_it(self):
        self.start()
        self.typed()
        self.on_disk("buy a lamp")
        self.kill()
        self.start()
        time.sleep(0.7)
        self.assertFalse(self.read()["open"], "it opens when asked for, not by itself at login")
        self.ipc("open")
        self.assertTrue(draftapp.until(self.has_it), self.read())
        self.ipc("esc")
        self.nothing_left()
        self.no_errors()

    def test_closed_as_a_window_it_waits_for_the_next_time(self):
        self.start()
        self.typed()
        self.ipc("close")
        self.assertTrue(draftapp.until(lambda: not self.read()["open"]))
        self.on_disk("buy a lamp")
        self.ipc("open")
        self.assertTrue(draftapp.until(self.has_it), self.read())

    def test_closed_it_stays_closed_over_a_reload(self):
        self.start()
        self.typed()
        self.ipc("close")
        self.on_disk('"shelved": true')
        self.ipc("reload")
        self.assertTrue(draftapp.until(lambda: self.after_reload()), self.log())
        time.sleep(1.5)
        self.assertFalse(self.after_reload()["open"])
        self.on_disk("buy a lamp")

    def test_a_reload_opens_it_again(self):
        self.start()
        self.typed()
        self.on_disk("buy a lamp")
        self.ipc("reload")
        self.assertTrue(draftapp.until(lambda: self.has_it(self.after_reload())), self.log())

    def test_added_is_off_the_disk_and_one_on_its_way_is_not(self):
        (self.app / "bin/slow").write_text("3")
        self.start()
        self.typed()
        self.ipc("add")
        self.on_disk('"under": true')
        self.nothing_left()


if __name__ == "__main__":
    unittest.main()
