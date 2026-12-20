#!/usr/bin/env python3
"""Claude asks for a right Access has at No (grants.py, #5554): the instructions' Off line, access_request's four
answers (once, this session, always, deny), the Hub's refusal, and tools/list_changed after a grant.
`.github/ci/check.py --test config/mcp/grants_test.py`. The card is a stand-in."""

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import access  # noqa: E402
import grants  # noqa: E402
import registry  # noqa: E402
import server  # noqa: E402
from run import ToolError  # noqa: E402

SCHEMA = {"type": "object", "properties": {"n": {"type": "integer"}}}
SID = "11111111-2222-3333-4444-555555555555"


class Grants(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "tools").mkdir()
        (self.dir / "tools/t.json").write_text(json.dumps({"tools": [
            {"name": "search", "description": "Search.", "class": "read", "area": "mail", "inputSchema": SCHEMA,
             "command": ["echo", "{}"]},
            {"name": "propose", "description": "Propose.", "class": "read", "area": "mail", "needs": "modify",
             "inputSchema": SCHEMA, "command": ["echo", "{}"]},
            {"name": "send", "title": "Send", "description": "Send.", "class": "act", "area": "mail", "inputSchema": SCHEMA,
             "command": ["echo", "{}"]}]}))
        self.file = self.dir / "access.json"
        access.set_value("mail", "modify", "no", self.file)
        env = mock.patch.dict(os.environ, {grants.SESSION_ENV: SID})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("NIGHTDRIVE_MCP_HUB", None)
        self.cards, self.answer = [], True
        self.reg = self.registry()

    def registry(self):
        reg = registry.Registry(core=self.dir / "tools", active=self.dir / "none", access_file=self.file,
                                log=self.fail)
        reg.grants = grants.Grants(self.dir / "grants.json")
        reg.confirm = SimpleNamespace(ask=self.ask)
        return reg

    def ask(self, tool, arguments):
        self.cards.append(tool.name)
        if tool.name == grants.NAME:
            self.card = tool
            return self.answer
        return True

    def request(self):
        return self.reg.call(grants.NAME, {"area": "mail", "right": "modify", "why": "Lähetän vastauksen."})

    def listed(self, reg=None):
        return {t["name"] for t in (reg or self.reg).list()}

    def test_off_line_and_listing(self):
        self.assertEqual(self.listed(), {"search", grants.NAME})
        line = self.reg.off_line()
        self.assertIn("mail (Mail): modify", line)
        self.assertIn(grants.NAME, line)
        enum = next(t for t in self.reg.list() if t["name"] == grants.NAME)["inputSchema"]["properties"]["area"]
        self.assertEqual(enum["enum"], ["mail"])

    def test_nothing_off_lists_no_request(self):
        access.set_value("mail", "modify", "ask", self.file)
        self.assertEqual(self.listed(), {"search", "send", "propose"})
        self.assertEqual(self.reg.off_line(), "")

    def test_card(self):
        self.request()
        self.assertIn("Lähetän vastauksen.", self.card.arguments["why"])
        self.assertIn("Send", self.card.arguments["tools"])
        self.assertIn("still ask on their own card", self.card.grant["note"])   # send is an act tool

    def test_once(self):
        said = self.request()["content"][0]["text"]
        self.assertIn("next call", said)
        self.assertIn("send", self.listed())
        self.reg.call("send", {"n": 1})
        self.assertEqual(self.cards, [grants.NAME, "send"])   # an act tool's own card still asks
        self.assertNotIn("send", self.listed())
        with self.assertRaises(registry.UnknownTool):
            self.reg.call("send", {"n": 2})
        self.assertEqual(access.load(self.file).value("mail", "modify"), "no")

    def test_once_expires(self):
        self.request()
        with mock.patch.object(grants.time, "time", return_value=grants.time.time() + grants.ONCE_TTL + 1):
            self.assertNotIn("send", self.listed())

    def test_session(self):
        self.answer = "session"
        self.request()
        self.reg.call("send", {})
        self.reg.call("send", {})
        # The next turn of the same conversation: a server of its own
        self.assertIn("send", self.listed(self.registry()))
        self.assertNotIn(grants.NAME, self.listed(self.registry()))
        with mock.patch.dict(os.environ, {grants.SESSION_ENV: "another"}):
            self.assertNotIn("send", self.listed(self.registry()))
        self.assertEqual(access.load(self.file).value("mail", "modify"), "no")
        # Asked again: allowed already, no card
        self.assertIn("allowed already", self.request()["content"][0]["text"])
        self.assertEqual(self.cards.count(grants.NAME), 1)

    def test_session_without_id_lives_in_the_server(self):
        del os.environ[grants.SESSION_ENV]
        self.answer = "session"
        self.request()
        self.assertIn("send", self.listed())
        self.assertNotIn("send", self.listed(self.registry()))
        self.assertFalse((self.dir / "grants.json").exists())

    def test_always(self):
        self.answer = "always"
        self.request()
        rules = access.load(self.file)
        self.assertEqual(rules.value("mail", "modify"), "allow")
        right = next(a for a in rules.summary(self.reg.load()[0].values())["areas"] if a["id"] == "mail")["rights"]["modify"]
        self.assertTrue(right["granted"])
        self.assertIn("send", self.listed(self.registry()))
        # Taken back in Access: the mark goes with it
        access.set_value("mail", "modify", "no", self.file)
        self.assertNotIn("granted", json.loads(self.file.read_text()))
        self.assertNotIn("send", self.listed())

    def test_deny(self):
        self.answer = False
        with self.assertRaisesRegex(ToolError, "didn't allow.*Don't try it another way"):
            self.request()
        self.assertNotIn("send", self.listed())
        self.assertEqual(access.load(self.file).value("mail", "modify"), "no")

    def test_needs(self):
        # An app's conversation with only the read tools: propose is hidden by its needs, and that is what is off
        with mock.patch.dict(os.environ, {registry.ONLY: "search,propose"}):
            self.assertEqual(self.listed(), {"search", grants.NAME})
            self.assertIn("mail (Mail): modify", self.reg.off_line())
            said = self.request()["content"][0]["text"]
            self.assertIn("propose", said)
            self.assertEqual(self.listed(), {"search", "propose"})

    def test_deny_holds(self):
        self.answer = False
        with self.assertRaises(ToolError):
            self.request()
        with self.assertRaisesRegex(ToolError, "a moment ago"):
            self.request()
        self.assertEqual(self.cards, [grants.NAME])
        with mock.patch.object(grants.time, "time", return_value=grants.time.time() + grants.DENY_HOLD + 1):
            self.answer = True
            self.request()
        self.assertEqual(self.cards, [grants.NAME, grants.NAME])

    def test_list_that_cannot_be_read_holds_read(self):
        data = json.loads(self.file.read_text())
        data["options"] = {"mail": {"blocked": ["bank.fi", "not an address"]}}
        self.file.write_text(json.dumps(data))
        self.reg.log = lambda text: None   # the broken list is logged, as it should be
        self.assertNotIn("mail (Mail): read", self.reg.off_line())
        with self.assertRaisesRegex(ToolError, "can't be read whole"):
            self.reg.call(grants.NAME, {"area": "mail", "right": "read", "why": "x"})
        self.reg.grants.add("mail", "read", "session")   # not even a grant made some other way opens it
        self.assertNotIn("search", self.listed())
        access.grant("mail", "read", self.file)
        self.assertEqual(access.load(self.file).value("mail", "read"), "no")
        self.assertEqual(self.cards, [])

    def test_bad_requests(self):
        with self.assertRaisesRegex(ToolError, "needs why"):
            self.reg.call(grants.NAME, {"area": "mail", "right": "modify", "why": " "})
        with self.assertRaisesRegex(ToolError, "no tools"):
            self.reg.call(grants.NAME, {"area": "mail", "right": "delete", "why": "x"})
        self.assertEqual(self.cards, [])

    def test_hub_refuses(self):
        with mock.patch.dict(os.environ, {"NIGHTDRIVE_MCP_HUB": "1"}):
            with self.assertRaisesRegex(ToolError, "Hub.*Settings › Claude › Access"):
                self.request()
        self.assertEqual(self.cards, [])

    def test_list_changed_after_a_grant(self):
        lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                 {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                 {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "search", "arguments": {}}},
                 {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {
                     "name": grants.NAME, "arguments": {"area": "mail", "right": "modify", "why": "x"}}},
                 {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "send", "arguments": {}}}]
        out = io.StringIO()
        server.Server(self.reg).serve(io.StringIO("".join(json.dumps(m) + "\n" for m in lines)), out)
        got = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertTrue(got[0]["result"]["capabilities"]["tools"]["listChanged"])
        self.assertIn("Off in Access now", got[0]["result"]["instructions"])
        said = [m.get("id", m.get("method")) for m in got]
        # Nothing changes with a search; the grant lists send, and the once grant's call takes it away again
        self.assertEqual(said, [1, 2, 3, 4, "notifications/tools/list_changed", 5, "notifications/tools/list_changed"])


if __name__ == "__main__":
    unittest.main()
