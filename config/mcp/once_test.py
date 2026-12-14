#!/usr/bin/env python3
"""One answer on the card for several reads (registry.py's asks_once and needs, #5133): Mail's own Claude reads for one
message of the user's on one Allow. `.github/ci/check.py --test config/mcp/once_test.py`. The card is a stand-in."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

import access  # noqa: E402
import registry  # noqa: E402
from run import ToolError  # noqa: E402

SCHEMA = {"type": "object", "properties": {"n": {"type": "integer"}}}


class Once(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "tools").mkdir()
        self.turn = self.dir / "turn"
        self.turn.write_text("one\n")
        once = ["cat", str(self.turn)]
        self.write([{"name": "a", "asks_once": once}, {"name": "b", "asks_once": once}, {"name": "each"},
                    {"name": "offer", "asks_once": once, "needs": "modify"}])
        self.cards, self.say = [], True
        self.reg = registry.Registry(core=self.dir / "tools", active=self.dir / "none", access_file=self.dir / "access.json", log=self.fail)
        self.reg.confirm = SimpleNamespace(ask=self.ask)

    def write(self, specs):
        (self.dir / "tools/t.json").write_text(json.dumps({"tools": [
            dict({"description": "A test.", "class": "read", "area": "mail", "inputSchema": SCHEMA, "command": ["echo", "{}"]}, **s) for s in specs]}))

    def ask(self, tool, arguments):
        self.cards.append(tool.name)
        return self.say

    def test_one_yes_covers_one_message(self):
        for name in ("a", "b", "a", "offer"):
            self.reg.call(name, {"n": 1})
        self.assertEqual(self.cards, ["a"])
        self.reg.call("each", {})           # a tool of its own asks as ever
        self.assertEqual(self.cards, ["a", "each"])
        self.turn.write_text("two\n")       # the user wrote again
        self.reg.call("b", {})
        self.assertEqual(self.cards, ["a", "each", "b"])

    def test_a_no_covers_it_too(self):
        self.say = False
        with self.assertRaises(ToolError):
            self.reg.call("a", {})
        with self.assertRaisesRegex(ToolError, "didn't allow reading"):
            self.reg.call("b", {"n": 2})
        self.assertEqual(self.cards, ["a"])
        self.turn.write_text("two\n")
        self.say = True
        self.reg.call("b", {"n": 2})

    def test_nothing_named_asks_each_time_and_a_failure_stops(self):
        self.turn.write_text("")
        self.reg.call("a", {})
        self.reg.call("a", {})
        self.assertEqual(self.cards, ["a", "a"])
        self.turn.unlink()
        with self.assertRaises(ToolError):
            self.reg.call("a", {})
        self.assertEqual(len(self.cards), 2)

    def test_needs_another_right(self):
        self.assertIn("offer", self.reg.visible())
        access.set_value("mail", "modify", "no", self.dir / "access.json")
        self.assertEqual(set(self.reg.visible()), {"a", "b", "each"})
        with self.assertRaises(registry.UnknownTool):
            self.reg.call("offer", {})

    def test_a_wrong_definition_is_left_out(self):
        spec = {"name": "x", "description": "x", "class": "read", "area": "mail", "inputSchema": SCHEMA, "command": ["echo"]}
        for more in ({"asks_once": ["echo", "{n}"]}, {"asks_once": "x"}, {"asks_once": ["x"], "class": "act"}, {"needs": "write"}):
            self.assertRegex(registry.problem(dict(spec, **more), None), "asks_once|needs")


if __name__ == "__main__":
    unittest.main()
