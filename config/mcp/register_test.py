#!/usr/bin/env python3
"""register.py's own: `python3 config/mcp/register_test.py`. Its warning about Claude Code's own permissions is
claude_rules.py's, tested in claude_rules_test.py."""

import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import access  # noqa: E402
import register  # noqa: E402

YES = SimpleNamespace(dry_run=False, yes=True)


class ChangeLog(unittest.TestCase):
    def test_made_private(self):
        """A log written before it was made 600 (drafts' text in it) is made so by install and status."""
        import changes
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "claude-changes.jsonl"
            log.write_text("{}\n")
            log.chmod(0o644)
            with mock.patch.object(changes, "FILE", log):
                changes.private()
                self.assertEqual(log.stat().st_mode & 0o777, 0o600)
                log.unlink()
                changes.private()   # none yet: nothing to do, no error
            self.assertIs(register.changes, changes)


class InstallRemove(unittest.TestCase):
    """install and remove against files of their own, with a stand-in for `claude mcp` that writes the servers' file
    as Claude Code does: remove takes away exactly what install added (#4736)"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.root = Path(self.tmp.name)
        self.settings, self.servers = root / ".claude/settings.json", root / ".claude.json"
        self.state = root / "state/mcp-install.json"
        self.calls = []
        patches = [mock.patch.object(register, "HOME", root), mock.patch.object(register, "SETTINGS", self.settings),
                   mock.patch.object(register, "CLAUDE_JSON", self.servers),
                   mock.patch.object(register, "STATE", self.state),
                   mock.patch.object(register, "LINKED", root / "bin/nightdrive"),
                   mock.patch.object(register, "claude", lambda: "claude"),
                   mock.patch.object(register, "run_claude", self.claude_mcp),
                   mock.patch.object(register.changes, "FILE", root / "claude-changes.jsonl"),
                   mock.patch.object(access, "FILE", root / "claude-access.json")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def claude_mcp(self, cmd, *argv):
        self.calls.append(argv[0])
        data = json.loads(self.servers.read_text()) if self.servers.exists() else {}
        servers = data.setdefault("mcpServers", {})
        if argv[0] == "add":
            command = argv[argv.index("--") + 1:]
            servers[argv[3]] = {"type": "stdio", "command": command[0], "args": list(command[1:]), "env": {}}
        else:
            servers.pop(argv[1], None)
        self.servers.write_text(json.dumps(data))

    def run_quiet(self, command):
        with redirect_stdout(io.StringIO()) as out:
            code = command(YES)
        return code, out.getvalue()

    def write_settings(self, data):
        self.settings.parent.mkdir(parents=True, exist_ok=True)
        self.settings.write_text(register.dump(data))

    def read_settings(self):
        return json.loads(self.settings.read_text())

    def test_other_keys_stay(self):
        before = {"model": "opus", "permissions": {"allow": ["Bash(ls)"], "deny": ["Bash(rm *)"]}, "env": {"A": "1"}}
        self.write_settings(before)
        self.run_quiet(register.install)
        after = self.read_settings()
        self.assertEqual(after["permissions"]["allow"], ["Bash(ls)", register.RULE])
        self.assertEqual({k: v for k, v in after.items() if k != "permissions"}, {"model": "opus", "env": {"A": "1"}})
        self.assertEqual(after["permissions"]["deny"], ["Bash(rm *)"])
        self.assertEqual(json.loads(self.state.read_text())["created"], [])
        self.assertEqual(register.registered()["args"], ["mcp"])
        self.run_quiet(register.remove)
        self.assertEqual(self.read_settings(), before)
        self.assertIsNone(register.registered())
        self.assertFalse(self.state.exists())

    def test_what_install_created_goes_with_remove(self):
        cases = [(None, ["file", "permissions", "allow"]), ({"model": "opus"}, ["permissions", "allow"]),
                 ({"permissions": {"deny": []}}, ["allow"])]
        for before, created in cases:
            with self.subTest(before=before):
                self.settings.unlink(missing_ok=True)
                if before is not None:
                    self.write_settings(before)
                self.run_quiet(register.install)
                self.assertEqual(json.loads(self.state.read_text())["created"], created)
                self.run_quiet(register.remove)
                if before is None:
                    self.assertFalse(self.settings.exists())
                else:
                    self.assertEqual(self.read_settings(), before)

    def test_a_symlinked_settings_stays_a_link(self):
        target = self.root / "dotfiles/claude/settings.json"
        target.parent.mkdir(parents=True)
        target.write_text(register.dump({"model": "opus"}))
        self.settings.parent.mkdir(parents=True)
        self.settings.symlink_to(target)
        self.run_quiet(register.install)
        self.assertTrue(self.settings.is_symlink())
        self.assertIn(register.RULE, json.loads(target.read_text())["permissions"]["allow"])
        self.run_quiet(register.remove)
        self.assertTrue(self.settings.is_symlink())
        self.assertEqual(json.loads(target.read_text()), {"model": "opus"})

    def test_a_rule_the_user_had_stays(self):
        before = {"permissions": {"allow": [register.RULE]}}
        self.write_settings(before)
        self.run_quiet(register.install)
        self.assertNotIn("rule", json.loads(self.state.read_text()))
        self.run_quiet(register.remove)
        self.assertEqual(self.read_settings(), before)
        self.assertIsNone(register.registered())   # the server install added does go

    def test_another_server_by_the_name_isnt_replaced_or_removed(self):
        other = {"mcpServers": {register.NAME: {"type": "stdio", "command": "/opt/other", "args": ["serve"]}}}
        self.servers.write_text(json.dumps(other))
        self.write_settings({"model": "opus"})
        with self.assertRaises(register.Refused):
            self.run_quiet(register.install)
        self.assertEqual(self.read_settings(), {"model": "opus"})
        self.assertFalse(self.state.exists())
        code, out = self.run_quiet(register.remove)
        self.assertEqual(code, 0)
        self.assertIn("wasn't added by it", out)
        self.assertEqual(json.loads(self.servers.read_text()), other)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
