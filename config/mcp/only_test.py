#!/usr/bin/env python3
"""A server for a few tools (registry.only, #5070): `.github/ci/check.py --test config/mcp/only_test.py`. With
NIGHTDRIVE_MCP_ONLY only the tools it names are listed or can be called, an empty one means none, and it never shows what
Access hides."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import registry  # noqa: E402
import server  # noqa: E402


class Only(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.access = Path(tmp.name) / "access.json"
        self.reg = registry.Registry(active=Path(tmp.name) / "none", access_file=self.access, log=lambda t: None)

    def names(self, only=None):
        env = {} if only is None else {registry.ONLY: only}
        with mock.patch.dict(os.environ, env):
            return {t["name"] for t in self.reg.list()}

    def test_listed(self):
        every = self.names()
        self.assertGreater(len(every), 10)
        self.assertEqual(self.names("docs_search, docs_read"), {"docs_search", "docs_read"})
        self.assertEqual(self.names(""), set())
        self.assertEqual(self.names("no_such_tool"), set())

    def test_others_cant_be_called(self):
        with mock.patch.dict(os.environ, {registry.ONLY: "docs_read"}), self.assertRaises(registry.UnknownTool):
            self.reg.call("docs_search", {"query": "theme"})

    def test_access_still_hides(self):
        with mock.patch.object(registry.access.Access, "decide", return_value="no"):
            self.assertEqual(self.names("docs_search"), set())

    def test_its_instructions_tell_of_no_others(self):
        def said():
            return server.Server(self.reg).initialize({"protocolVersion": "2025-06-18"})["instructions"]
        self.assertIn("docs_search", said())
        with mock.patch.dict(os.environ, {registry.ONLY: "docs_read"}):
            self.assertNotIn("docs_search", said())


if __name__ == "__main__":
    unittest.main()
