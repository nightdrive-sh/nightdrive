#!/usr/bin/env python3
"""A source that shows its own notification (#3778): `python3 config/signals/rules_shown_test.py`. A template with
shown_by is a default rule the user can mute or replace, but the bus never shows it (nor the fallback): the source asks
`signals shows TOPIC` first. And the core's templates of #3778 fill in as their sources showed them. On a bus of its
own, with notify-send's stand-in: nothing shows on the desktop."""
import json
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import actions  # noqa: E402
import catalog  # noqa: E402
import rules_defaults  # noqa: E402
import rules_match  # noqa: E402
import rules_shown  # noqa: E402
from testbus import Bus, CLI  # noqa: E402

RULES_CLI = os.path.realpath(os.path.join(HERE, "../hypr/scripts/rules"))
OWN = {"name": "fake.linked", "kind": "event", "area": "signals", "summary": "A fake device connected.",
       "data": {"name": "which"}, "notify": {"title": "{name}", "body": "Connected", "shown_by": "fake-notify"}}
BUS = {"name": "fake.done", "kind": "event", "area": "signals", "summary": "A fake thing finished.",
       "data": {"name": "what"}, "notify": {"title": "{name} is done"}}


def never(*_):
    return None


class Shows(unittest.TestCase):
    def test_muted_and_instead(self):
        entries = [OWN]
        self.assertTrue(rules_shown.shows("fake.linked", {"name": "Sony"}, entries, set(), []))
        self.assertFalse(rules_shown.shows("fake.linked", {}, entries, {"default:fake.linked"}, []))
        self.assertFalse(rules_shown.shows("other.topic", {}, entries, set(), []))       # no template: nothing
        mine = {"id": "r1", "on": "fake.*", "do": [], "instead": True,
                "if": [{"field": "name", "op": "contains", "value": "sony"}]}
        self.assertFalse(rules_shown.shows("fake.linked", {"name": "Sony WH"}, entries, set(), [mine]))
        self.assertTrue(rules_shown.shows("fake.linked", {"name": "Mouse"}, entries, set(), [mine]))
        self.assertTrue(rules_shown.shows("fake.linked", {"name": "Sony"}, entries, set(),
                                          [{**mine, "instead": False}]))

    def test_its_when(self):
        entries = [{**OWN, "notify": {**OWN["notify"], "when": [{"field": "name", "op": "ne", "value": "Mouse"}]}}]
        self.assertTrue(rules_shown.shows("fake.linked", {"name": "Sony"}, entries, set(), []))
        self.assertFalse(rules_shown.shows("fake.linked", {"name": "Mouse"}, entries, set(), []))

    def test_checked(self):
        areas = catalog.areas()
        self.assertEqual(catalog.check_entry(OWN, areas), [])
        bad = catalog.check_entry({**OWN, "notify": {**OWN["notify"], "shown_by": 1}}, areas)
        self.assertTrue(any("shown_by" in p for p in bad), bad)


class CoreTemplates(unittest.TestCase):
    """The sources moved onto the bus in #3778 show what they showed themselves."""

    @classmethod
    def setUpClass(cls):
        entries, cls.problems = catalog.load()
        cls.rules = rules_defaults.rules(entries)

    def filled(self, topic, data):
        r = self.rules[topic]
        msg = {"t": topic, "data": data}
        return rules_match.matches(r, msg, never), actions.filled(r["do"][0], msg)

    def test_sleep_failed(self):
        ok, a = self.filled("sleep.failed", {"device": "dev", "error": "-16", "text": "Dev refused to sleep."})
        self.assertTrue(ok)
        argv = actions.notify_of(a)
        for word in ("-u", "critical", "string:x-dunst-stack-tag:sleep-failed", "The computer can't sleep",
                     "Dev refused to sleep.", "--action=default=Show the log"):
            self.assertIn(word, argv)
        self.assertEqual(argv[argv.index("-a") + 1], "Nightdrive")

    def test_update_available(self):
        ok, a = self.filled("update.available", {"commits": 3, "channel": "dev", "changes": "3 new changes"})
        self.assertTrue(ok)
        argv = actions.notify_of(a)
        self.assertIn("3 new changes waiting", argv)
        self.assertIn("string:x-dunst-stack-tag:update", argv)
        self.assertIn("--action=0=Update", argv)
        self.assertEqual(a["actions"][0]["run"][:2], ["nightdrive", "terminal"])

    def test_shown_by_their_sources(self):
        for topic in ("bluetooth.connected", "bluetooth.disconnected", "network.down", "network.portal",
                      "battery.low", "app.crashed"):
            self.assertTrue(self.rules[topic].get("shown_by"), topic)


class OnTheBus(unittest.TestCase):
    def setUp(self):
        self.bus = Bus()
        plugin = os.path.join(self.bus.root, ".local/share/nightdrive/plugins/fake")
        os.makedirs(plugin)
        with open(os.path.join(plugin, "signals.json"), "w") as f:
            json.dump({"signals": [OWN, BUS]}, f)
        self.shown = os.path.join(self.bus.root, "shown")
        stand_in = os.path.join(self.bus.root, "notify")
        with open(stand_in, "w") as f:
            f.write('#!/bin/sh\nprintf "%s|" "$@" >> "$(dirname "$0")/shown"\necho >> "$(dirname "$0")/shown"\n')
        os.chmod(stand_in, 0o755)
        self.bus.env["NIGHTDRIVE_RULES_NOTIFY"] = stand_in

    def tearDown(self):
        self.bus.stop()

    def shown_lines(self, n, timeout=5):
        end = time.monotonic() + timeout
        got = []
        while time.monotonic() < end:
            if os.path.exists(self.shown):
                with open(self.shown) as f:
                    got = f.read().splitlines()
                if len(got) >= n:
                    break
            time.sleep(0.02)
        return got

    def cli(self, *args):
        return subprocess.run(list(args), env=self.bus.env, capture_output=True, text=True, timeout=20)

    def test_the_bus_leaves_it_to_its_source(self):
        self.bus.start()
        self.bus.datagram({"t": "fake.linked", "data": {"name": "Sony"}})
        self.bus.datagram({"t": "fake.done", "data": {"name": "Build"}})   # a template the bus shows: the marker
        got = self.shown_lines(1)
        time.sleep(0.3)
        got = self.shown_lines(2, timeout=0.2)
        self.assertEqual(len(got), 1, got)
        self.assertIn("|Build is done|", got[0])
        self.assertEqual(self.cli(CLI, "shows", "fake.linked", "--json", '{"name": "Sony"}').returncode, 0)
        self.assertEqual(self.cli(RULES_CLI, "mute", "default:fake.linked").returncode, 0)
        self.assertEqual(self.cli(CLI, "shows", "fake.linked").returncode, 1)
        self.assertEqual(self.cli(RULES_CLI, "unmute", "default:fake.linked").returncode, 0)
        r = self.cli(RULES_CLI, "add", "fake.linked", "--instead", "--notify", "Mine: {name}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.cli(CLI, "shows", "fake.linked").returncode, 1)

    def test_no_fallback(self):
        r = self.cli(CLI, "emit", "fake.linked", "name=Offline", "--or-notify")
        self.assertEqual(r.returncode, 1)
        time.sleep(0.3)
        self.assertFalse(os.path.exists(self.shown))


if __name__ == "__main__":
    unittest.main()
