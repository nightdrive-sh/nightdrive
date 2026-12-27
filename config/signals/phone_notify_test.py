#!/usr/bin/env python3
"""Notifications asked for on the phone (#6165), up to the bus: a rule's notify with "phone": true passes phone.notify
from the broker and from the runner, once, with the text filled, and leaves no reminder; one without it passes none. No
rule fires on it. `rules add` refuses it with what to turn on when no phone gets notifications, and the card and the
list say it goes to the phone. The Hub's copy is without the key. Claude sees no text a rule filled.

    .github/ci/check.py --test config/signals/phone_notify_test.py
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import actions  # noqa: E402
import claude_view  # noqa: E402
import phone_notify  # noqa: E402
import rules_cli  # noqa: E402
import rules_hub  # noqa: E402
import rules_store  # noqa: E402
import rules_words  # noqa: E402
from testbus import Bus  # noqa: E402

PHONE = {"type": "notify", "title": "{from} replied", "body": "{subject}", "phone": True}


class OnTheBus(unittest.TestCase):
    def setUp(self):
        self.bus = Bus().start()
        self.addCleanup(self.bus.stop)

    def sent(self, n=1):
        end = time.monotonic() + 10
        while True:
            got = self.bus.ask({"op": "recent", "n": 100, "patterns": ["phone.notify"]})["signals"]
            if len(got) >= n or time.monotonic() > end:
                return [m["data"] for m in got]
            time.sleep(0.05)

    def mail(self):
        self.bus.datagram({"t": "mail.new", "data": {"from": "Matti", "subject": "Lunch?"}})

    def test_the_brokers_and_nothing_fires_on_it(self):
        self.bus.write_rules([{"id": "p", "on": "mail.new", "do": [PHONE]},
                              {"id": "plain", "on": "mail.new", "do": [{"type": "notify", "title": "Here only"}]},
                              {"id": "loop", "on": "phone.*", "do": [PHONE]}])
        self.mail()
        self.sent()
        time.sleep(0.3)
        self.assertEqual(self.sent(), [{"title": "Matti replied", "body": "Lunch?", "by": "rule", "rule": "p"}])

    def test_the_runners(self):
        """A once rule goes through the runner (actions.py), which has only the emit socket."""
        self.bus.write_rules([{"id": "o", "on": "mail.new", "once": True, "do": [PHONE]}])
        self.mail()
        self.assertEqual(self.sent(), [{"title": "Matti replied", "body": "Lunch?", "by": "rule", "rule": "o"}])
        self.assertFalse(os.path.exists(os.path.join(self.bus.root, ".local/state/nightdrive/reminders-open.json")))

    def test_an_expirys(self):
        self.bus.write_rules([{"id": "e", "on": "user.never", "expires": time.time() + 0.5, "do": [PHONE],
                               "on_expire": [{"type": "notify", "title": "Not home", "phone": True}]}])
        self.assertEqual([d["title"] for d in self.sent()], ["Not home"])


class Runner(unittest.TestCase):
    def test_a_waits_is_its_rules(self):
        """Each wait has an id of its own, by which the phone's hourly limit would never hold (review)."""
        rule = {"id": "wait-1f", "app": "wait", "row": {"id": "1f", "rule": "r1", "signal": {}}}
        with mock.patch.object(phone_notify, "send", return_value=True) as send, \
                mock.patch.object(actions.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")):
            actions.perform({"type": "notify", "title": "No reply", "phone": True}, rule, {})
        self.assertEqual(send.call_args[0], ("No reply", "", "rule", "r1"))

    def test_no_bus_is_told(self):
        """The card shows here, then the rule's failure: not in silence."""
        run = []
        with mock.patch.object(phone_notify, "send", return_value=False), \
                mock.patch.object(actions.subprocess, "run",
                                  lambda argv, **k: run.append(argv) or subprocess.CompletedProcess(argv, 0, "", "")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(actions.run_job({"id": "x", "on": "mail.new", "do": [{**PHONE, "title": "Hi"}]}, {}), 1)
        self.assertEqual(run[0][-2], "Hi")
        self.assertIn("A rule failed", run[1][-2])

    def test_phone_is_true_or_false(self):
        self.assertEqual(actions.problems(PHONE), [])
        self.assertTrue(actions.problems({**PHONE, "phone": "yes"}))
        self.assertTrue(actions.problems({"type": "remind", "text": "x", "phone": True}))


class Missing(unittest.TestCase):
    def test_why(self):
        with mock.patch("phones.companion_push", return_value=None), \
                mock.patch.object(importlib.util, "find_spec", return_value=object()):
            self.assertIn("nightdrive companion on", phone_notify.missing(lambda: False))
            self.assertIn("turn Notifications on", phone_notify.missing(lambda: True))
            with mock.patch("phones.companion_push", return_value={"key": "k", "subs": {"d": {}}}):
                self.assertEqual(phone_notify.missing(lambda: True), "")
        with mock.patch.object(importlib.util, "find_spec", return_value=None):
            self.assertIn("python3-cryptography", phone_notify.missing(lambda: True))


class CommandLine(unittest.TestCase):
    def setUp(self):
        rules_cli.phone_missing.cache_clear()
        self.addCleanup(rules_cli.phone_missing.cache_clear)

    def add(self, *args, missing=""):
        out, err, code = io.StringIO(), io.StringIO(), 0
        with mock.patch.object(phone_notify, "missing", return_value=missing), \
                mock.patch.object(sys, "argv", ["rules", "add", *args]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rules_cli.main()
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_the_flag(self):
        code, out, err = self.add("mail.new", "--notify", "Hi", "--phone", "--body", "{subject}", "--expires", "2h",
                                  "--on-expire", "No reply", "--check", "--json")
        self.assertEqual(code, 0, err)
        rule = json.loads(out)["rule"]
        self.assertEqual(rule["do"], [{"type": "notify", "title": "Hi", "phone": True, "body": "{subject}"}])
        self.assertTrue(rule["on_expire"][0]["phone"])
        self.assertEqual(self.add("mail.new", "--remind", "x", "--phone", "--check")[0], 2)

    def test_refused_without_a_phone(self):
        rule = json.dumps({"on": "mail.new", "do": [PHONE], "label": "Matti"})
        for args in (["--rule", rule, "--by", "claude", "--card"], ["mail.new", "--notify", "Hi", "--phone"]):
            code, _, err = self.add(*args, missing="No phone. Turn it on")
            self.assertEqual(code, 2)
            self.assertIn("Turn it on", err)
        self.assertEqual(self.add("mail.new", "--notify", "Hi", "--check", missing="No phone")[0], 0)

    def test_card_and_list_say_so(self):
        code, out, err = self.add("--rule", json.dumps({"on": "mail.new", "do": [PHONE], "label": "Matti"}), "--card")
        self.assertEqual(code, 0, err)
        card = json.loads(out)
        self.assertIn("on your phone and on this computer", card["Does"])
        self.assertIn("sleeps", card["On your phone"])
        self.assertIn("your phone too", rules_cli.describe_act(PHONE))
        self.assertNotIn("phone", rules_words.action({"type": "notify", "title": "x"}, None))


class Send(unittest.TestCase):
    """notifications_send with phone, as the MCP server runs it: shown here whatever comes of the phone, and said."""

    def send(self, missing="", dnd="false", phone=True):
        sys.path.insert(0, os.path.join(HERE, "../mcp"))
        import run as mcp_run
        with open(os.path.join(HERE, "../mcp/tools/notifications.json")) as f:
            spec = next(t for t in json.load(f)["tools"] if t["name"] == "notifications_send")
        argv = mcp_run.expand(spec["command"], {"summary": "Built", "body": "All green", "phone": phone})
        path = os.path.join(HERE, "../hypr/scripts/notifications")
        loader = importlib.machinery.SourceFileLoader("notifications_cli", path)
        cli = importlib.util.module_from_spec(importlib.util.spec_from_loader("notifications_cli", loader))
        loader.exec_module(cli)
        out, shown = io.StringIO(), []
        with mock.patch.dict(os.environ, {"NIGHTDRIVE_MCP": "1"}), mock.patch.object(cli, "ipc", lambda *a: dnd), \
                mock.patch.object(phone_notify, "missing", return_value=missing), \
                mock.patch.object(phone_notify, "send", return_value=True) as sent, \
                mock.patch.object(cli.subprocess, "run",
                                  lambda a, **k: shown.append(a) or subprocess.CompletedProcess(a, 0, "", "")), \
                mock.patch.object(sys, "argv", argv[1:]), contextlib.redirect_stdout(out):
            cli.main()
        self.assertEqual(shown[0][-2:], ["Built", "All green"])
        return json.loads(out.getvalue()), sent.call_args_list

    def test_sent(self):
        answer, sent = self.send()
        self.assertIs(answer["phone"], True)
        self.assertEqual(sent, [mock.call("Built", "All green", "claude", src="notifications")])

    def test_why_not(self):
        for kw, why in (({"missing": "Turn it on"}, "Turn it on"), ({"dnd": "true"}, "Do Not Disturb")):
            answer, sent = self.send(**kw)
            self.assertIs(answer["phone"], False)
            self.assertIn(why, answer["phone_missing"])
            self.assertEqual(sent, [])

    def test_here_only_unless_asked(self):
        for phone in (False, None):
            answer, sent = self.send(phone=phone)
            self.assertNotIn("phone", answer)
            self.assertEqual(sent, [])


class Hub(unittest.TestCase):
    RULE = {"id": "r1", "on": "clock", "at": "08:00", "do": [{**PHONE, "title": "Up"}], "hub": True, "created": 1}

    def test_its_copy_has_no_phone_key(self):
        self.assertEqual(rules_store.problems(self.RULE), [])
        self.assertEqual(rules_hub.check.whole(rules_hub.there(self.RULE)), [])
        self.assertTrue(self.RULE["do"][0]["phone"])
        self.assertFalse(phone_notify.wanted(self.RULE))


class Claude(unittest.TestCase):
    def test_no_text_a_rule_filled(self):
        view = claude_view.View.__new__(claude_view.View)
        seen = view.unlabelled({"t": "phone.notify", "data": phone_notify.data("Matti", "Lunch?", "rule", "p")})
        self.assertEqual(seen["data"], {"by": "rule", "rule": "p"})
        cmd = view.unlabelled({"t": "phone.notify", "data": phone_notify.data("Secret", "x")})
        self.assertEqual(cmd["data"], {"by": "command"})
        own = {"t": "phone.notify", "data": phone_notify.data("Built", "", "claude")}
        self.assertEqual(view.unlabelled(own), own)


if __name__ == "__main__":
    unittest.main()
