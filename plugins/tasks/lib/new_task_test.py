#!/usr/bin/env python3
"""A new task made in the window starts due today and shows in Today at once (#3911): .github/ci/check.py --test
plugins/tasks/lib/new_task_test.py. The window's own code (app/NewTask.js: the due and the cli.py call; app/Status.js:
which tasks Today shows) runs in node, the add itself through cli.py as the window runs it. `tasks add` without --due
keeps no due: the default is the window's alone."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
# -I leaves the test's own folder off the path: windowjs runs Status.js under Node
sys.path.insert(0, str(HERE))
import windowjs  # noqa: E402

APP = HERE.parent / "app"

# The two .pragma library files, and what they import, as one script for node
JS = windowjs.script("NewTask.js", "Status.js")


@unittest.skipUnless(shutil.which("node"), "needs node, to run the window's JavaScript")
class NewTask(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_"))}
        self.env.update(HOME=str(home), NIGHTDRIVE_TASKS_DIR=str(home / "tasks"), XDG_STATE_HOME=str(home / "state"))

    def tearDown(self):
        self.tmp.cleanup()

    def js(self, expr, **values):
        """expr's value, with values given to it as variables"""
        lets = "".join(f"const {k} = {json.dumps(v)};\n" for k, v in values.items())
        code = JS + "\n" + lets + f"process.stdout.write(JSON.stringify({expr}));\n"
        p = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def cli(self, *argv, stdin=None):
        p = subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], input=stdin, capture_output=True, text=True,
                           env=self.env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def today(self):
        return self.cli("list", "--json")["now"][:10]

    def add(self, title, view, parent=""):
        """As TaskEdits.add with the prompt's due left as it came"""
        call = self.js("({ args: args(parent), input: input(title, '', due(view, today)) })",
                       parent=parent, title=title, view=view, today=self.today())
        return self.cli(*call["args"], stdin=call["input"])

    def shown_today(self):
        d = self.cli("list", "--json")
        return self.js("shown({ kind: 'today' }, tasks, {}, today, now).map(t => t.title)",
                       tasks=d["tasks"], today=d["now"][:10], now=d["now"])

    def test_due_today_from_every_view(self):
        for kind in ("today", "upcoming", "needs", "list"):
            self.assertEqual(self.js("due(view, '2026-11-30')", view={"kind": kind}), {"day": "2026-11-30", "time": ""})

    def test_a_views_own_day(self):
        self.assertEqual(self.js("due(view, '2026-11-30')", view={"kind": "upcoming", "day": "2026-12-03"}),
                         {"day": "2026-12-03", "time": ""})

    def test_taken_away(self):
        # No due in the prompt: none goes to cli.py
        self.assertEqual(json.loads(self.js("input('x', 'tasks', null)")), {"title": "x", "list": "tasks", "day": "", "time": ""})
        # Made from an Inbox message (#3955): its text goes as the note
        self.assertEqual(json.loads(self.js("input('x', '', null, 'The **text**')"))["note"], "The **text**")

    def test_shows_in_today(self):
        t = self.add("Buy milk", {"kind": "upcoming"})
        self.assertEqual(t["due"], self.today())
        self.assertIn("Buy milk", self.shown_today())

    def test_inside_a_task(self):
        up = self.add("Outer", {"kind": "list", "id": "tasks"})
        inner = self.add("--inner", {"kind": "list", "id": "tasks"}, parent=up["id"])
        self.assertEqual(inner["parent"], up["id"])
        self.assertEqual(inner["title"], "--inner")      # a title like an option stays a title (stdin)
        self.assertEqual(inner["due"], self.today())
        self.assertIn("--inner", self.shown_today())

    def test_command_keeps_no_due(self):
        self.assertIsNone(self.cli("add", "--json", "No due")["due"])


if __name__ == "__main__":
    unittest.main()
