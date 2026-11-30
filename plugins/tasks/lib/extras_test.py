#!/usr/bin/env python3
"""A lighter start for Tasks' sessions (#3962, turn.py): run with `.github/ci/check.py --test
plugins/tasks/lib/extras_test.py`. A turn runs without the skills and slash commands (--disable-slash-commands) and
without Workflow, ScheduleWakeup and ReportFindings, unless its prompt names a slash command or a workflow; a task's
run then keeps them for its later turns, a project manager only for that turn. Claude Code is work_test.py's fake,
which writes down its argv."""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import turn  # noqa: E402
import work_test  # noqa: E402


def light(argv):
    denied = argv[argv.index("--disallowedTools") + 1:] if "--disallowedTools" in argv else []
    return "--disable-slash-commands" in argv and all(t in denied for t in turn.EXTRAS)


class Extras(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def test_asks(self):
        for text, wants in (("Run /code-review on it", True), ("(/simplify)", True), ("Use a workflow", True),
                            ("ultracode", True), ("A shot in /tmp/x.png.", False), ("~/a/b /home/c", False),
                            (".github/workflows/ci.yml", False), ("Fix the bar", False)):
            self.assertEqual(turn.wants_extras(text), wants, text)

    def test_light_until_a_turn_asks(self):
        self.project()
        log = self.fakes()
        out = self.tasks("start", "--json", "1")
        self.assertTrue(light(self.calls(log, 1)[0]["argv"]))
        self.ended(out["session"], 1)
        # Asked once: this turn and the ones after keep them
        self.tasks("say", "--json", "1", "Now run /code-review")
        self.assertFalse(light(self.calls(log, 2)[1]["argv"]))
        self.ended(out["session"], 2)
        self.tasks("say", "--json", "1", "Fix what it found")
        self.assertFalse(light(self.calls(log, 3)[2]["argv"]))

        # A project manager: only the turn that asks
        pm = self.tasks("pm", "--json", "start", "Nightdrive", "Hi")
        self.assertTrue(light(self.calls(log, 4)[3]["argv"]))
        self.ended(pm["session"], 1)
        self.tasks("pm", "--json", "say", "Nightdrive", "/simplify the last commit")
        self.assertFalse(light(self.calls(log, 5)[4]["argv"]))
        self.ended(pm["session"], 2)
        self.tasks("pm", "--json", "say", "Nightdrive", "Thanks")
        self.assertTrue(light(self.calls(log, 6)[5]["argv"]))


if __name__ == "__main__":
    unittest.main()
