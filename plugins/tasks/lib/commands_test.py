#!/usr/bin/env python3
"""The `tasks` command knows every command it is called with (#4692): run with `.github/ci/check.py --test
plugins/tasks/lib/commands_test.py`. bin/tasks passes a command on to cli.py only when its case names it, and any
other fell to the usage with exit 2: `unland` was missing, so Claude's tasks_unland and tasks_land's undo failed,
while the tests passed, as they ran cli.py itself. Here every command cli.py has, every one mcp.json runs (command,
card, undo, …) and every `tasks X` the README names must be in that case."""

import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

PLUGIN = HERE.parent
WRAPPER = PLUGIN / "bin/tasks"
APP_SH = PLUGIN / "app/kit/app.sh"


def case_words(text, indent):
    """The commands of the `case ${1:-open} in` blocks whose labels are `indent` spaces in (`*)` isn't one, and
    the agent's shell's inner case, deeper in, is left out)"""
    words = set()
    for block in re.findall(r"^\s*case \$\{1:-open\} in\n(.*?)^\s*esac", text, re.M | re.S):
        for line in block.splitlines():
            m = re.match(r"^ {%d}([a-z][a-z|-]*(?:\|-h|\|--help)*)\)" % indent, line)
            if m:
                words |= set(m.group(1).split("|"))
    return words


def known():
    """What `tasks X` does something for: its own case's commands and the kit's app_command's"""
    return case_words(WRAPPER.read_text(), 2) | case_words(APP_SH.read_text(), 4)


def cli_commands():
    import cli
    p = cli.parser()
    sub = next(a for a in p._actions if a.__class__.__name__ == "_SubParsersAction")
    return set(sub.choices)


def mcp_commands():
    """(tool, key, command) for every argv in mcp.json that runs `tasks`, wherever it is in a tool"""
    found = []

    def walk(tool, key, v):
        if isinstance(v, list):
            if len(v) > 1 and v[0] == "tasks" and isinstance(v[1], str):
                found.append((tool, key, v[1]))
            for x in v:
                walk(tool, key, x)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(tool, k, x)

    for t in json.loads((PLUGIN / "mcp.json").read_text())["tools"]:
        for k, v in t.items():
            walk(t["name"], k, v)
    return found


class Commands(unittest.TestCase):
    def test_the_case_is_read(self):
        # The parse itself: a change to the case's form would leave nothing to compare against
        words = known()
        for w in ("land", "add", "show", "task", "due", "help", "open", "restart"):
            self.assertIn(w, words)

    def test_every_cli_command_passes_through(self):
        self.assertEqual(sorted(cli_commands() - known()), [])

    def test_every_mcp_command_is_known(self):
        found = mcp_commands()
        self.assertTrue(any(k == "undo" for _, k, _ in found))
        missing = [f"{tool} {key}: tasks {cmd}" for tool, key, cmd in found if cmd not in known()]
        self.assertEqual(missing, [])

    def test_every_readme_command_is_known(self):
        named = set(re.findall(r"`tasks ([a-z][a-z-]*)", (PLUGIN / "README.md").read_text()))
        self.assertIn("unland", named)
        self.assertEqual(sorted(named - known()), [])

    def test_a_missing_command_fails(self):
        # What the tests above would say of the wrapper before #4692
        text = WRAPPER.read_text().replace("|unland|", "|")
        self.assertNotIn("unland", case_words(text, 2))


if __name__ == "__main__":
    unittest.main()
