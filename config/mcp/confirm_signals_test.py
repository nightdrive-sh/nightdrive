#!/usr/bin/env python3
"""The confirmation card on the signal bus (#3757): `python3 config/mcp/confirm_signals_test.py`. A card that shows
passes claude.card.waiting, and its end claude.card.answered with the answer (allow, all, deny, timeout, gone), on a
bus of the test's own (config/signals/testbus.py); with no bus running, the card works as before."""

import os
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "signals"))

import confirm  # noqa: E402
import testbus  # noqa: E402
from run import ToolError  # noqa: E402


class Tool:
    def __init__(self):
        self.name, self.cls, self.right, self.area = "mail_send", "act", "act", "mail"
        self.options, self.dir = {}, HERE
        self.spec = {"class": "act", "inputSchema": {"type": "object", "properties": {}}}


class CardSignals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bus = testbus.Bus().start()
        cls.env = os.environ.get("XDG_RUNTIME_DIR")
        os.environ["XDG_RUNTIME_DIR"] = cls.bus.root

    @classmethod
    def tearDownClass(cls):
        if cls.env is None:
            os.environ.pop("XDG_RUNTIME_DIR", None)
        else:
            os.environ["XDG_RUNTIME_DIR"] = cls.env
        cls.bus.stop()

    def ask(self, said):
        """confirm.ask with the card's show and answer stood in for: what it returned or raised, and its signals."""
        real = confirm.show, confirm.wait
        confirm.show = lambda request, queue=True: request["id"]

        def wait(cid, name, timeout, **kw):
            if isinstance(said, Exception):
                raise said
            return said
        confirm.wait = wait
        try:
            try:
                got = confirm.ask(Tool(), {})
            except ToolError as e:
                got = e
        finally:
            confirm.show, confirm.wait = real
        for _ in range(100):   # datagrams: the broker takes them a moment later
            recent = self.bus.ask({"op": "recent", "n": 2, "patterns": ["claude.card.*"]})["signals"]
            if len(recent) == 2 and recent[-1]["t"] == "claude.card.answered" and recent[-1]["data"]["id"] != getattr(self, "last", None):
                break
            time.sleep(0.01)
        self.last = recent[-1]["data"]["id"]
        return got, recent

    def test_allow(self):
        got, (waiting, answered) = self.ask(True)
        self.assertIs(got, True)
        self.assertEqual(waiting["t"], "claude.card.waiting")
        self.assertEqual(waiting["data"], {"id": answered["data"]["id"], "tool": "mail_send", "area": "mail"})
        self.assertEqual(waiting["src"], "mcp")
        self.assertEqual((answered["data"]["answer"], answered["data"]["allowed"]), ("allow", True))

    def test_deny_and_all(self):
        got, (_, answered) = self.ask(False)
        self.assertIs(got, False)
        self.assertEqual((answered["data"]["answer"], answered["data"]["allowed"]), ("deny", False))
        _, (_, answered) = self.ask("rest")
        self.assertEqual((answered["data"]["answer"], answered["data"]["allowed"]), ("all", True))

    def test_timeout_and_gone(self):
        got, (_, answered) = self.ask(ToolError("mail_send wasn't run: the user didn't answer the confirmation card in 60 s."))
        self.assertIsInstance(got, ToolError)
        self.assertEqual((answered["data"]["answer"], answered["data"]["allowed"]), ("timeout", False))
        _, (_, answered) = self.ask(ToolError("mail_send wasn't run: the call was cancelled, and its card closed."))
        self.assertEqual(answered["data"]["answer"], "gone")

    def test_no_bus(self):
        os.environ["XDG_RUNTIME_DIR"] = "/nonexistent"
        try:
            confirm.bus("claude.card.waiting", {"id": "x"})   # nothing raised, nothing waited for
        finally:
            os.environ["XDG_RUNTIME_DIR"] = self.bus.root


if __name__ == "__main__":
    unittest.main()
