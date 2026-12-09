#!/usr/bin/env python3
"""A project's MCP servers in Tasks' sessions (#3966, mcp_servers.py): run with `.github/ci/check.py --test
plugins/tasks/lib/mcp_servers_test.py`. Without a choice a session gets Claude Code's own (no --strict-mcp-config);
once the project picks, only the servers on and Tasks' own, for its runs, its PM and a terminal. Claude Code is
work_test.py's fake, which writes down its argv."""

import json
import stat
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import handoff_test  # noqa: E402
import work_test  # noqa: E402

NIGHTDRIVE = {"type": "stdio", "command": "nightdrive", "args": ["mcp"]}


class McpServers(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def servers(self, folder):
        """The account's nightdrive, a local one for the folder, and two in its .mcp.json: one approved"""
        (self.home / ".claude.json").write_text(json.dumps({
            "mcpServers": {"nightdrive": NIGHTDRIVE},
            "projects": {str(folder): {"mcpServers": {"eleven": {"command": "eleven"}},
                                       "enabledMcpjsonServers": ["docs"]}}}))
        (folder / ".mcp.json").write_text(json.dumps({"mcpServers": {"docs": {"command": "docs"},
                                                                     "stranger": {"command": "x"}}}))

    @staticmethod
    def mcp_of(call):
        """The servers of the --mcp-config turn.py gives, and whether it is strict"""
        return set(call["mcp"]["mcpServers"]), "--strict-mcp-config" in call["argv"]

    def test_listing_and_choice(self):
        folder = self.project()
        self.servers(folder)
        out = self.tasks("mcp", "--json", "Nightdrive")
        self.assertTrue(out["own"])
        on = {s["name"]: (s["scope"], s["on"]) for s in out["servers"]}
        self.assertEqual(on, {"claude.ai": ("claude.ai", False), "nightdrive": ("user", True),
                              "eleven": ("local", True), "docs": ("project", True), "stranger": ("project", False)})
        self.assertIn("No MCP server named", self.tasks("mcp", "--off", "nope", "--", "Nightdrive", ok=False).stderr)
        self.assertIn("always there", self.tasks("mcp", "--off", "tasks", "--", "Nightdrive", ok=False).stderr)

        # The first choice pins the rest as they were: the unapproved one stays off
        out = self.tasks("mcp", "--json", "--off", "eleven", "--", "Nightdrive")
        self.assertFalse(out["own"])
        self.assertEqual({s["name"] for s in out["servers"] if s["on"]}, {"nightdrive", "docs"})
        before = self.tasks("mcp", "--json", "--state", "Nightdrive")["previous"]
        self.tasks("mcp", "--json", "--on", "claude.ai", "stranger", "--", "Nightdrive")
        self.assertTrue(self.tasks("folder", "--json", "Nightdrive")["connectors"])     # the same choice
        self.tasks("mcp", "--json", "--put", before, "Nightdrive")                     # the PM tool's undo
        self.assertEqual(self.tasks("mcp", "--json", "--state", "Nightdrive")["previous"], before)
        self.assertFalse(self.tasks("folder", "--json", "Nightdrive")["connectors"])
        self.assertTrue(self.tasks("mcp", "--json", "--reset", "Nightdrive")["own"])

    def test_sessions_get_only_those_on(self):
        folder = self.project()
        self.servers(folder)
        log = self.fakes()
        out = self.tasks("start", "--json", "1")
        c = self.calls(log, 1)[0]
        self.assertEqual(self.mcp_of(c), ({"tasks"}, False))       # Claude Code's own, and Tasks' server
        self.ended(out["session"], 1)

        self.tasks("mcp", "--json", "--off", "nightdrive", "docs", "--", "Nightdrive")
        self.tasks("add", "--list", "Nightdrive", "--", "Second")
        self.tasks("start", "--json", "2")
        c = self.calls(log, 2)[1]
        a = c["argv"]
        self.assertEqual(self.mcp_of(c), ({"tasks", "eleven"}, True))
        # Only the file's path on the command line (#4707), and the file gone once the turn ended
        given = Path(a[a.index("--mcp-config") + 1])
        self.assertFalse(any("eleven" in x for x in a[:-1]))
        self.ended(self.tasks("show", "--json", "2")["session"], 1)
        self.until(lambda: not given.exists())
        self.assertIn("`tasks pm message LIST TEXT`", a[-1])          # without nightdrive: the command instead
        pm = self.tasks("pm", "--json", "start", "Nightdrive", "Hi")
        c = self.calls(log, 3)[2]
        a = c["argv"]
        self.assertEqual(self.mcp_of(c), ({"tasks", "eleven"}, True))
        self.assertIn("tasks_* and inbox_* tools", a[a.index("--append-system-prompt") + 1])
        self.ended(pm["session"], 1)

        # A terminal: the servers as one config for terminal-or-claude
        term = self.home / "terminal"
        term.write_text(f"#!{sys.executable}\nimport json, os\nopen({str(self.home / 'term.json')!r}, 'w')"
                        f".write(json.dumps(os.environ.get('NIGHTDRIVE_CLAUDE_MCP')))\n")
        term.chmod(term.stat().st_mode | stat.S_IEXEC)
        self.tasks("add", "--list", "Nightdrive", "--", "Third")
        self.tasks("terminal", "--json", "3")
        got = self.until(lambda: (self.home / "term.json").exists() and json.loads((self.home / "term.json").read_text()))
        # A file's path, 0600 in a 0700 folder, not the servers' config on a command line ps shows anyone (#4707)
        given = Path(got)
        self.assertEqual(set(json.loads(given.read_text())["mcpServers"]), {"eleven"})
        self.assertEqual(stat.S_IMODE(given.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(given.parent.stat().st_mode), 0o700)


if __name__ == "__main__":
    unittest.main()
