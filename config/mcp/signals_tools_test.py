#!/usr/bin/env python3
"""Claude's signal tools (config/mcp/tools/signals.json, Dashboard #3755) as the server runs them, over a bus of the
tests' own: rules_add makes a rule after a card that says it whole, its undo removes it; a command is only
rules_add_command's; rules_remove's undo restores; signals_recent leaves out what Access doesn't let Claude read;
alarm_ack's undo puts the alarm up again."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "signals"))

import confirm  # noqa: E402
import registry  # noqa: E402
import run  # noqa: E402
from run import ToolError  # noqa: E402
from testbus import Bus  # noqa: E402

ALARM_RULE = {"on": "user.washer", "label": "Washer", "once": True, "expires": "23:59",
              "do": [{"type": "alarm", "text": "Done after {minutes} min"}]}


def tools():
    found, problems = registry.read_file(HERE / "tools/signals.json", HERE, None)
    assert not problems, problems
    return {t.name: t for t in found}


class SignalToolsTest(unittest.TestCase):
    def setUp(self):
        self.bus = Bus().start()
        self.env = mock.patch.dict(os.environ, self.bus.env)
        self.env.start()
        self.tools = tools()

    def tearDown(self):
        self.env.stop()
        self.bus.stop()

    def call(self, name, arguments):
        tool = self.tools[name]
        run.check(tool, arguments)
        return tool, run.run(tool, arguments)["structuredContent"]

    def test_rules_add_card_then_undo(self):
        tool = self.tools["rules_add"]
        rows, ask = confirm.facts(tool, {"rule": ALARM_RULE})
        said = {r["label"]: r["text"] for r in rows}
        self.assertEqual(said["Name"], "Washer")
        self.assertIn("user.washer", said["When"])
        self.assertEqual(said["Does"], "1. Alarm (a card and a sound until acknowledged): Done after {minutes} min")
        self.assertIn("Once", said["How often"])
        self.assertIn("23:59", said["Until"])
        _, rule = self.call("rules_add", {"rule": ALARM_RULE})
        self.assertEqual((rule["by"], rule["label"], rule["once"]), ("claude", "Washer", True))
        self.assertIsInstance(rule["expires"], int)
        listed = self.call("rules_list", {})[1]["rules"]
        self.assertEqual([r["id"] for r in listed], [rule["id"]])
        argv = run.undo_argv(tool, {"rule": ALARM_RULE}, {"structuredContent": rule})
        self.assertEqual(argv, ["nightdrive", "rules", "remove", rule["id"], "--json"])

    def test_a_command_is_rules_add_commands(self):
        rule = {"on": "user.x", "label": "Backup", "do": [{"type": "run", "argv": ["true"]}]}
        with self.assertRaises(ToolError) as e:
            self.call("rules_add", {"rule": rule})
        self.assertIn("rules_add_command", str(e.exception))
        self.assertEqual(self.tools["rules_add_command"].spec["class"], "act")
        _, kept = self.call("rules_add_command", {"rule": rule})
        self.assertEqual(kept["do"], rule["do"])

    def test_a_bad_rule_stops_at_the_card(self):
        with self.assertRaises(ToolError) as e:
            confirm.facts(self.tools["rules_add"], {"rule": {"on": "wake", "label": "x",
                                                             "do": [{"type": "hold", "text": "x"}]}})
        self.assertIn("only on a request", str(e.exception))

    def test_rules_remove_and_restore(self):
        _, rule = self.call("rules_add", {"rule": ALARM_RULE})
        tool = self.tools["rules_remove"]
        before = json.loads(run.execute(tool, run.expand(tool.spec["before"], {"id": rule["id"]}), None, 30)[0])
        self.assertEqual(before["label"], "Washer")
        self.call("rules_remove", {"id": rule["id"]})
        self.assertEqual(self.call("rules_list", {})[1]["rules"], [])
        out, err, status = run.execute(tool, run.undo_argv(tool, {"id": rule["id"]}, {}, before), None, 30)
        self.assertEqual(status, 0, err)
        self.assertEqual([r["id"] for r in self.call("rules_list", {})[1]["rules"]], [rule["id"]])

    def test_recent_keeps_to_access(self):
        self.bus.datagram({"t": "mail.new", "data": {"from": "matti@example.com", "subject": "Re: offer"}})
        self.bus.datagram({"t": "wake", "data": {"slept": 60}})
        self.bus.datagram({"t": "presence", "kind": "state", "data": {"state": "active", "since": 1}})
        self.bus.ask({"op": "recent"})      # a round trip: the datagrams are in
        got = self.call("signals_recent", {})[1]["signals"]
        self.assertEqual([m["t"] for m in got], ["wake", "presence"])     # Mail's Read asks on Normal: left out
        state = self.call("signals_recent", {"state": True, "patterns": ["presence"]})[1]["signals"]
        self.assertEqual([m["data"]["state"] for m in state], ["active"])

    def test_catalog(self):
        got = self.call("signals_catalog", {"patterns": ["sleep.*"]})[1]["signals"]
        self.assertEqual({e["name"] for e in got}, {"sleep.request", "sleep.before", "sleep.failed", "sleep.held"})

    def test_alarm_ack_and_undo(self):
        a = self.bus.ask({"op": "alarm", "title": "Matti", "text": "Matti replied"})["alarm"]
        self.assertEqual([x["id"] for x in self.call("alarm_list", {})[1]["alarms"]], [a["id"]])
        tool, out = self.call("alarm_ack", {"id": "all"})
        self.assertEqual((out["ids"], out["titles"]), ([a["id"]], "Matti"))
        self.assertEqual(self.call("alarm_list", {})[1]["alarms"], [])
        _, err, status = run.execute(tool, run.undo_argv(tool, {"id": "all"}, {"structuredContent": out}), None, 30)
        self.assertEqual(status, 0, err)
        self.assertEqual([x["id"] for x in self.call("alarm_list", {})[1]["alarms"]], [a["id"]])


if __name__ == "__main__":
    unittest.main()
