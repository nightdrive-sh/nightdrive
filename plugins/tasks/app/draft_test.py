#!/usr/bin/env python3
"""What is written in Tasks and not sent or added outlives its window (#5048):
`.github/ci/check.py --test plugins/tasks/app/draft_test.py`."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import draftapp  # noqa: E402


class TasksDraft(draftapp.Base):
    name = "tasks"
    fields = '''
            function open(n: int): void { app.open(app.tasks.find(t => t.number === n)) }
            function type(text: string): void { app.probePage.draft = text }
            function pm(text: string): void { app.pickSource(app.sources.findIndex(s => s.kind === "list")); app.probePm.draft = text }
            function send(text: string): void { app.probeTalk.outbox.add(app.openId, text, []); app.probePage.draft = "" }
            function thread(text: string): void { app.probeTalk.outbox.seen(app.openId, text ? [{ role: "user", kind: "text", text: text }] : []) }
            function ask(text: string): void { app.edits.add("", "p", "P"); app.probeNew.typedIn(text) }
            function window(n: int, text: string): void { app.probeWindows.open(app.tasks.find(t => t.number === n)); app.probeWindows.windows[0].probePage.draft = text }
            function closeWindow(): void { app.probeWindows.windows[0].visible = false }
            function drop(): void { app.probePage.draft = "" }
            function read(): string { return JSON.stringify({ ready: app.opened, text: app.probePage.draft, pm: app.probePm.draft,
                task: app.probeNew.typed ? app.probeNew.typed.title : "", windows: app.probeWindows.windows.length,
                sent: (app.probeTalk.outbox.merged(app.openId, app.lines)).map(l => [l.text, l.pending]) }) }'''

    def make(self):
        self.plugin("tasks")
        self.probe("TasksIpc.qml")
        self.put_in("shell.qml", '        title: "Tasks"\n', "        readonly property var probePage: taskPage\n        readonly property "
                    "var probePm: pmPane\n        readonly property var probeTalk: talk\n        readonly property var probeNew: askNew\n"
                    "        readonly property var probeWindows: taskWindows\n")
        self.put_in("TaskWindow.qml", "    property string openId: \"\"\n", "    readonly property var probePage: taskPage\n")
        self.put_in("NewTaskPrompt.qml", "    function label() {", "    function typedIn(t) { prompt.input.text = t }\n")
        cli = ["python3", str(draftapp.REPO / "plugins/tasks/lib/cli.py")]
        self.numbers = [json.loads(subprocess.run([*cli, "add", "--json", "--", title], env=self.env, check=True, capture_output=True,
                                                  text=True).stdout)["number"] for title in ("First", "Second")]

    def open(self, i):
        self.ipc("open", str(self.numbers[i]))

    def test_every_field_after_a_kill(self):
        self.start()
        self.open(0)
        self.ipc("type", "to the first")
        self.open(1)
        self.ipc("type", "to the second")
        self.ipc("pm", "to the manager")
        self.ipc("ask", "a task not added")
        self.on_disk("a task not added")
        self.kill()
        self.start()
        self.assertTrue(draftapp.until(lambda: self.read().get("task") == "a task not added"), self.log())
        self.open(0)
        self.assertEqual(self.read()["text"], "to the first")
        self.open(1)
        self.assertEqual(self.read()["text"], "to the second")
        self.ipc("pm", "to the manager")
        self.assertTrue(any("to the manager" in d for d in self.disk()))
        self.no_errors()

    def test_a_message_on_its_way_shows_until_its_thread_has_it(self):
        self.start()
        self.open(0)
        self.ipc("type", "please do")
        self.ipc("send", "please do")
        self.on_disk('"state": "sending"')
        self.kill()
        self.start()
        self.open(0)
        self.assertTrue(draftapp.until(lambda: self.read()["sent"] == [["please do", "failed"]]), self.read())
        self.assertEqual(self.read()["text"], "", "in the thread, not in the field too")
        self.ipc("thread", "please do")
        self.assertEqual(self.read()["sent"], [])
        self.nothing_left()

    def test_one_on_its_way_over_a_reload(self):
        self.start()
        self.open(0)
        self.ipc("type", "a draft too")
        self.ipc("send", "and this went")
        self.ipc("reload")
        self.assertTrue(draftapp.until(lambda: self.after_reload().get("sent") == [["and this went", "failed"]]), self.log())

    def test_a_tasks_own_window(self):
        self.start()
        self.ipc("window", str(self.numbers[0]), "in its own window")
        self.on_disk("in its own window")
        self.ipc("closeWindow")
        self.assertTrue(draftapp.until(lambda: self.read()["windows"] == 0))
        self.open(0)
        self.assertTrue(draftapp.until(lambda: self.read()["text"] == "in its own window"), self.log())
        self.on_disk("in its own window")
        self.kill()
        self.start()
        self.open(0)
        self.assertTrue(draftapp.until(lambda: self.read()["text"] == "in its own window"), self.log())
        self.ipc("drop")
        self.nothing_left()


if __name__ == "__main__":
    unittest.main()
