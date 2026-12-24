#!/usr/bin/env python3
"""The Hub's MCP server (hub.py, hub_profile.py; #4420): `.github/ci/check.py --test config/mcp/hub_profile_test.py`.
The server runs as the Hub's machine runs it, in a home of its own with no desktop: only Tasks, Notes, Inbox and Podcasts are
listed, nothing deletes or acts, what would leave something to run is refused, secrets are masked, a change is undone
with undo_change. Again under Python 3.9 (EL9's) when one is in PATH."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import hub_profile  # noqa: E402

sys.path.append(str(HERE.parents[1] / "plugins/podcasts/lib"))
import testfeeds  # noqa: E402

HUB = HERE / "hub.py"
# The desktop's variables a Hub's machine doesn't have: a test mustn't reach the user's bus or screen either (#3816)
DESKTOP = ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "DISPLAY", "HYPRLAND_INSTANCE_SIGNATURE", "DBUS_SESSION_BUS_ADDRESS")


class Hub(unittest.TestCase):
    python = sys.executable

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        (self.home / "Notes").mkdir()
        self.env = {k: v for k, v in os.environ.items()
                    if k not in DESKTOP and not k.startswith(("XDG_", "NIGHTDRIVE_", "NOTES_"))}
        self.env["HOME"] = str(self.home)

    def tearDown(self):
        self.tmp.cleanup()

    def session(self, *calls):
        """initialize, then each (tool, arguments) or "list", in one session: the responses by id"""
        lines = [{"jsonrpc": "2.0", "id": 0, "method": "initialize",
                  "params": {"protocolVersion": "2025-06-18", "clientInfo": {"name": "test"}}}]
        for n, call in enumerate(calls, 1):
            if call == "list":
                lines.append({"jsonrpc": "2.0", "id": n, "method": "tools/list", "params": {}})
            else:
                lines.append({"jsonrpc": "2.0", "id": n, "method": "tools/call",
                              "params": {"name": call[0], "arguments": call[1]}})
        p = subprocess.run([self.python, str(HUB)], input="".join(json.dumps(m) + "\n" for m in lines),
                           capture_output=True, text=True, env=self.env, cwd=self.home, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr)
        return {m["id"]: m for m in map(json.loads, p.stdout.splitlines())}

    def text(self, response):
        self.assertIn("result", response, response)
        return response["result"]["content"][0]["text"]

    def test_lists_only_the_hub_tools(self):
        got = self.session("list")
        self.assertIn("Hub", got[0]["result"]["instructions"])
        tools = {t["name"]: t for t in got[1]["result"]["tools"]}
        self.assertEqual(set(tools), hub_profile.TOOLS)
        for name, tool in tools.items():
            self.assertFalse(tool["annotations"]["destructiveHint"], name)
            self.assertFalse(tool["inputSchema"].get("additionalProperties", True), name)
        self.assertNotIn("actions", tools["inbox_post"]["inputSchema"]["properties"])
        self.assertNotIn("attachments", tools["inbox_update"]["inputSchema"]["properties"])
        self.assertNotIn("step_command", tools["tasks_edit"]["inputSchema"]["properties"])

    def test_nothing_deletes_acts_or_leaves_a_command(self):
        got = self.session(("notes_trash", {"note": "x.md"}), ("tasks_trash", {"id": "1"}),
                           ("tasks_run", {"id": "1"}), ("mail_search", {"query": "x"}),
                           ("inbox_post", {"title": "Hi", "actions": [{"kind": "run", "label": "x", "command": "true"}]}),
                           ("inbox_post", {"title": "Hi", "attachments": ["/etc/passwd"]}),
                           ("tasks_add", {"title": "T", "step_command": "true"}))
        for n in (1, 2, 3, 4):
            self.assertIn("Unknown tool", got[n]["error"]["message"])
        for n in (5, 6, 7):
            self.assertTrue(got[n]["result"]["isError"], got[n])
        self.assertFalse((self.home / ".local/share/nightdrive/inbox").exists()
                         and any((self.home / ".local/share/nightdrive/inbox").rglob("*.json")))

    def test_changes_secrets_and_undo(self):
        got = self.session(("tasks_add", {"title": "Buy milk", "note": "Your verification code is 482913"}),
                           ("tasks_list", {}),
                           ("notes_create", {"title": "Plan", "text": "hello"}),
                           ("inbox_post", {"title": "From the Hub", "body": "hi"}),
                           ("inbox_list", {}),
                           ("undo_change", {}))
        self.assertIn("undo_change", got[1]["result"]["content"][-1]["text"])
        listed = self.text(got[2])
        self.assertIn("Buy milk", listed)
        self.assertNotIn("482913", listed)
        self.assertIn("From the Hub", self.text(got[5]))
        # The newest change was the inbox message's: undo_change takes it back, the note stays
        self.assertIn("inbox_post", self.text(got[6]))
        self.assertTrue((self.home / "Notes/Plan.md").exists())
        got = self.session(("undo_change", {"id": 2}))
        self.assertIn("notes_create", self.text(got[1]))
        self.assertFalse((self.home / "Notes/Plan.md").exists())


    def test_podcasts(self):
        """An episode in Up Next, and a podcast subscribed to and back, with no desktop (#5742); no play, no unsubscribing."""
        feeds = testfeeds.Feeds()
        self.addCleanup(feeds.close)
        feeds.put("bread", testfeeds.item("b2", 1), testfeeds.item("b1", 5))
        feeds.list("bread", 1234567)
        self.env.update(NIGHTDRIVE_PODCASTS_DIRECTORY=feeds.url, NIGHTDRIVE_PODCASTS_TEST_LOCAL="1")
        got = self.session(("podcasts_search", {"words": "bread"}), ("podcasts_episodes", {"podcast": "1234567"}),
                           ("podcasts_subscribe", {"podcast": feeds.url + "/bread.xml"}), ("podcasts_unsubscribe", {"podcast": "1234567"}))
        self.assertEqual(json.loads(self.text(got[1]))["podcasts"][0]["title"], "Bread")
        episode = json.loads(self.text(got[2]))["items"][0]["id"]
        self.assertTrue(got[3]["result"]["isError"], "an address isn't taken")
        self.assertIn("Unknown tool", got[4]["error"]["message"])
        got = self.session(("podcasts_queue", {"episode": episode, "where": "end"}), ("podcasts_subscribe", {"podcast": "1234567"}),
                           ("undo_change", {}), ("podcasts_list", {}))
        look = json.loads(self.text(got[4]))
        self.assertEqual(([e["title"] for e in look["up_next"]], look["podcasts"]), (["Episode b2"], []))
        self.assertTrue((self.home / ".local/share/nightdrive/podcasts/queue.json").is_file())


@unittest.skipUnless(shutil.which("python3.9"), "no python3.9 in PATH (the Hub's EL9 has 3.9)")
class Hub39(Hub):
    python = shutil.which("python3.9") or sys.executable

    def setUp(self):
        super().setUp()
        # Its commands' python3 too, which the tools' bash wrappers start
        shim = self.home / "bin"
        shim.mkdir()
        (shim / "python3").symlink_to(self.python)
        self.env["PATH"] = f"{shim}:{self.env.get('PATH', '/usr/bin:/bin')}"


class Profile(unittest.TestCase):
    def test_every_listed_tool_is_found(self):
        tools, problems = hub_profile.load()
        self.assertEqual(problems, [])
        self.assertEqual(set(tools), hub_profile.TOOLS)

    def test_the_level(self):
        rules = hub_profile.rules()
        for area in hub_profile.AREAS:
            self.assertEqual(rules.decide("read", area, "read"), "allow")
            self.assertEqual(rules.decide("change", area, "modify"), "allow")
            self.assertEqual(rules.decide("change", area, "delete"), "no")
            self.assertEqual(rules.decide("act", area, "modify"), "no")
            self.assertIs(rules.option(area, "secrets") or False, False)
        for area in ("mail", "web", "home-assistant", "screen", "apps-files"):
            self.assertEqual(rules.decide("read", area, "read"), "no", area)

    def test_no_card(self):
        from run import ToolError
        with self.assertRaises(ToolError):
            hub_profile.NoCard.ask(type("T", (), {"name": "tasks_add"})(), {})


if __name__ == "__main__":
    unittest.main()
