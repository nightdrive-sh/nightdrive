#!/usr/bin/env python3
"""What is written in Tasks and not sent or added outlives its window (#5048):
`.github/ci/check.py --test plugins/tasks/app/draft_test.py`."""
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "config/quickshell/kit"))
import draftapp  # noqa: E402


class TasksDraft(draftapp.Base):
    name = "tasks"
    fields = '''
            function open(n: int): void { app.open(app.tasks.find(t => t.number === n)) }
            function type(text: string): void { app.probePage.draft = text }
            function pm(text: string): void { app.pickSource(app.sources.findIndex(s => s.kind === "list")); app.probePm.made().draft = text }
            function send(text: string): void { app.probeTalk.outbox.add(app.openId, text, []); app.probePage.draft = "" }
            function thread(text: string): void { app.probeTalk.outbox.seen(app.openId, text ? [{ role: "user", kind: "text", text: text }] : []) }
            function ask(text: string): void { app.edits.add("", "p", "P"); app.probeNew.typedIn(text) }
            function inside(n: int, text: string): void { const t = app.tasks.find(t => t.number === n); app.edits.add(t.id, "", ""); app.probeNew.typedIn(text) }
            function blankNew(): void { app.edits.add("", "p", "P") }
            function enter(): void { app.probeNew.enter() }
            function esc(): void { app.probeNew.esc() }
            function insideWindow(text: string): void { const w = app.probeWindows.windows[0]; w.probeEdits.add(w.openId, "", ""); w.probeNew.typedIn(text) }
            function window(n: int, text: string): void { app.probeWindows.open(app.tasks.find(t => t.number === n)); app.probeWindows.windows[0].probePage.draft = text }
            function closeWindow(): void { app.probeWindows.windows[0].probePage.Window.window.close() }
            function drop(): void { if (app.probePage) app.probePage.draft = "" }
            function read(): string { return JSON.stringify({ ready: app.whole, text: (app.probePage || {}).draft || "", pm: (app.probePm.item || {}).draft || "",
                task: app.probeNew && app.probeNew.typed ? app.probeNew.typed.title : "", windows: app.probeWindows.windows.length,
                sent: (app.probeTalk.outbox.merged(app.openId, app.lines)).map(l => [l.text, l.pending]) }) }'''

    def make(self):
        self.plugin("tasks")
        self.probe("TasksIpc.qml")
        self.put_in("shell.qml", '        title: "Tasks"\n', "        readonly property var probePage: taskPage.item\n        readonly property "
                    "var probePm: pmPane\n        readonly property var probeTalk: talk\n        readonly property var probeNew: panels.askNew.item\n"
                    "        readonly property var probeWindows: taskWindows\n")
        self.put_in("TaskWindow.qml", "    property string openId: \"\"\n", "    readonly property var probePage: taskPage\n    readonly property var probeEdits: taskEdits\n"
                    "    readonly property var probeNew: askNew\n")
        self.put_in("NewTaskPrompt.qml", "    function label() {", "    function typedIn(t) { prompt.input.text = t }\n    function enter() { prompt.answer(true) }\n    function esc() { prompt.answer(false) }\n")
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

    def task(self):
        return self.read().get("task")

    def test_a_new_task_waits_for_the_one_being_asked(self):
        self.start()
        self.ipc("ask", "the old one")
        self.on_disk("the old one")
        self.kill()
        # `tasks new` opens its question before the draft is back
        self.put_in("ViewKeep.qml", "        live = true\n", '        app.edits.add("", "p", "P")\n')
        self.start()
        time.sleep(1.5)
        self.assertEqual(self.task(), "", "the question stays as it was opened")
        self.on_disk("the old one")
        self.ipc("esc")
        self.assertTrue(draftapp.until(lambda: self.task() == "the old one"), self.log())
        self.ipc("esc")
        self.nothing_left()

    def test_the_task_it_was_to_go_inside_is_gone(self):
        self.start()
        self.ipc("inside", str(self.numbers[0]), "inside the first")
        self.on_disk("inside the first")
        self.kill()
        subprocess.run(["python3", str(draftapp.REPO / "plugins/tasks/lib/cli.py"), "trash", str(self.numbers[0])], env=self.env,
                       check=True, capture_output=True)
        self.start()
        self.assertTrue(draftapp.until(lambda: self.task() == "inside the first"), self.log())

    @unittest.skipIf(os.geteuid() == 0, "root writes into a read-only folder")
    def test_an_add_that_fails_is_asked_again(self):
        self.start()
        self.ipc("ask", "no room for it")
        folder = next(p for p in (self.root / "home").rglob("*.ics") if "First" in p.read_text()).parent.parent      # the lists' folder: "p" is a new one
        self.addCleanup(folder.chmod, 0o755)
        folder.chmod(0o555)
        self.ipc("enter")
        self.assertTrue(draftapp.until(lambda: self.task() == "no room for it"), self.log())
        # Why it wasn't added stays with it (on its way it has none yet)
        self.assertTrue(draftapp.until(lambda: any("no room for it" in d and '"hint": ""' not in d for d in self.disk())), self.disk())
        folder.chmod(0o755)
        self.ipc("enter")
        self.nothing_left()

    def test_a_task_typed_in_a_tasks_own_window(self):
        self.start()
        self.ipc("window", str(self.numbers[0]), "")
        self.ipc("insideWindow", "typed in its window")
        self.on_disk("typed in its window")
        self.kill()
        self.start()
        self.assertTrue(draftapp.until(lambda: self.task() == "typed in its window"), self.log())

    def test_its_window_closed_it_is_asked_once(self):
        self.start()
        self.ipc("window", str(self.numbers[0]), "")
        self.ipc("insideWindow", "typed once")
        self.ipc("closeWindow")
        self.assertTrue(draftapp.until(lambda: self.task() == "typed once"), self.log())
        time.sleep(1.5)
        self.assertEqual(self.disk()[0].count("typed once"), 1)

    def test_a_reload_before_the_first_read(self):
        self.start()
        self.open(0)
        self.ipc("type", "before the read")
        self.on_disk("before the read")
        self.kill()
        # The window has the drafts' files but not its tasks yet, and reloads: they aren't taken as given back
        shell = self.app / "shell.qml"
        src = shell.read_text().replace("Component.onCompleted: { reads.start(); load();", "Component.onCompleted: { lateLoad.start();")
        shell.write_text(src.replace("        Cli { id: cli }\n", "        Cli { id: cli }\n        Timer { id: lateLoad; interval: 1500; "
                         "onTriggered: if (once.did) win.load(); else { once.did = true; Quickshell.reload(false) } }\n", 1)
                         .replace("    AppReload {", "    PersistentProperties { id: once; reloadableId: 'once'; property bool did: false }\n    AppReload {", 1))
        self.launch()
        self.assertTrue(draftapp.until(lambda: self.after_reload().get("ready"), 20), self.log())
        time.sleep(2)
        self.on_disk("before the read")


if __name__ == "__main__":
    unittest.main()
