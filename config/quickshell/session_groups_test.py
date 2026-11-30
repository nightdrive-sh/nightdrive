#!/usr/bin/env python3
"""The sessions bar's groups (SessionGroups.js, under Node), #3981: every session of a project's task sits in its
project manager's group, also one nobody here opened (Do task, a terminal, a resumed session) or whose opener has
closed; claude-sessions gives it pmName, the PM's name. A session's own opener still goes first, so a task one task
opened follows that one, inside the PM's group. Before the fix a Do task run stood apart from the PM, and a PM whose
task had reported to it led nothing: the task came first, the PM under it."""

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GROUPS = os.path.join(HERE, "SessionGroups.js")
NODE = shutil.which("node")

# The library as Node runs it: QML's .pragma line taken off, row() given the sessions on stdin
RUN = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(".pragma library", "")
const G = new Function(src + "; return { row, openerOf, opened }")()
const given = JSON.parse(fs.readFileSync(0, "utf8"))
if (given.opened) {     // the hover card's question: [whether its opener opened it itself] for each session
    console.log(JSON.stringify(given.sessions.map(x => G.opened(x, G.openerOf(x, given.sessions)))))
} else console.log(JSON.stringify(G.row(given.sessions, given.kept).map(r => r.kind === "dot" ? "·" : (r.lead ? "*" : "") + r.session.name)))
"""


def s(name, started, **kw):
    """A session as Claude.qml gives it: a Tasks run (no window, ws 2000) unless said"""
    return {"address": "task-" + name, "name": name, "started": started, "ws": 2000, "x": 0, "y": 0,
            "openerPid": 0, "openerName": "", "pmName": "", "pid": 0, **kw}


@unittest.skipUnless(NODE, "needs node")
class Groups(unittest.TestCase):
    def row(self, sessions, kept=None, opened=False):
        p = subprocess.run([NODE, "-e", RUN, GROUPS], input=json.dumps({"sessions": sessions, "kept": kept, "opened": opened}),
                           capture_output=True, text=True, timeout=30, check=True)
        return json.loads(p.stdout)

    def test_a_do_task_run_joins_its_pm(self):
        pm = s("Nightdrive PM", 100)
        run = s("#3792 Sessiopalkki", 200, pmName="Nightdrive PM")
        self.assertEqual(self.row([pm, run]), ["*Nightdrive PM", "#3792 Sessiopalkki"])

    def test_a_terminal_session_joins_its_pm(self):
        pm = s("Nightdrive PM", 100)
        term = s("#5 window", 50, address="0xa1", ws=1, pid=42, pmName="Nightdrive PM")
        self.assertEqual(self.row([pm, term]), ["*Nightdrive PM", "#5 window"])

    def test_an_opener_gone_falls_back_to_the_pm(self):
        pm = s("Nightdrive PM", 100)
        run = s("#7 seven", 200, openerName="Some closed session", pmName="Nightdrive PM")
        self.assertEqual(self.row([pm, run]), ["*Nightdrive PM", "#7 seven"])

    def test_its_own_opener_first_inside_the_pm_group(self):
        pm = s("Nightdrive PM", 100)
        a = s("#1 one", 200, pmName="Nightdrive PM")
        b = s("#2 two", 300, openerName="#1 one", pmName="Nightdrive PM")
        self.assertEqual(self.row([pm, a, b]), ["*Nightdrive PM", "*#1 one", "#2 two"])

    def test_each_project_its_own_pm(self):
        nd, other = s("Nightdrive PM", 100), s("Joulu PM", 150)
        a = s("#1 one", 200, pmName="Nightdrive PM")
        b = s("#2 two", 300, pmName="Joulu PM")
        self.assertEqual(self.row([nd, other, a, b]), ["*Nightdrive PM", "#1 one", "·", "*Joulu PM", "#2 two"])

    def test_the_card_tells_opened_from_grouped(self):
        # "Opened by" only for the PM's own openings: a Do task run is "With" it
        pm = s("Nightdrive PM", 100)
        mine = s("#1 one", 200, openerName="Nightdrive PM", pmName="Nightdrive PM")
        done = s("#2 two", 300, pmName="Nightdrive PM")
        self.assertEqual(self.row([pm, mine, done], opened=True), [False, True, False])

    def test_no_pm_running_leaves_it_alone(self):
        self.assertEqual(self.row([s("#1 one", 200, pmName="Nightdrive PM")]), ["#1 one"])


if __name__ == "__main__":
    unittest.main()
