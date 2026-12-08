#!/usr/bin/env python3
"""Nightdrive's own notifications as default rules (#3776): `python3 config/signals/rules_defaults_test.py`. A
catalogue entry's notify template is checked; on a bus it shows its notification with the signal's fields, unless
muted or a rule of the user's says instead; with no bus, `signals emit --or-notify` shows the same one itself. The
notifications go to a stand-in for notify-send that writes its arguments down, never to the desktop."""
import json
import os
import subprocess
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import catalog  # noqa: E402
import rules_defaults  # noqa: E402
from testbus import Bus, CLI  # noqa: E402

RULES_CLI = os.path.realpath(os.path.join(HERE, "../hypr/scripts/rules"))
# Sent on another signal (#3287), as Today's morning invitation is on day.first_unlock: its command writes a file
SENT = {"name": "fake.morning", "kind": "event", "area": "signals", "summary": "A fake invitation.", "data": {},
        "sent_on": {"on": "fake.start", "run": ["sh", "-c", 'printf x >> "$HOME/sent"']}}
ENTRY = {"name": "fake.done", "kind": "event", "area": "apps-files", "summary": "A fake thing finished.",
         "data": {"name": "what"}, "notify": {"title": "{name} is done", "body": "from {@src}", "icon": "lucide:check"}}


class TemplateTest(unittest.TestCase):
    def test_problems(self):
        areas = catalog.areas()
        self.assertEqual(catalog.check_entry(ENTRY, areas), [])
        for n, text in (({"body": "x"}, "a title"), ({"title": "x", "urgency": "loud"}, "urgency"),
                        ({"title": "x", "actions": [{"label": "Open"}]}, "actions"),
                        ({"title": "x", "sound": 1}, "unknown key")):
            got = catalog.check_entry({**ENTRY, "notify": n}, areas)
            self.assertTrue(any(text in p for p in got), (n, got))
        self.assertTrue(catalog.check_entry({**ENTRY, "name": "fake.request", "kind": "request"}, areas))

    def test_rules(self):
        entries = [ENTRY, {"name": "other", "summary": "x"}]
        got = rules_defaults.rules(entries)
        self.assertEqual(list(got), ["fake.done"])
        r = got["fake.done"]
        self.assertEqual((r["id"], r["by"], r["do"][0]["type"]), ("default:fake.done", "default", "notify"))
        self.assertEqual(rules_defaults.rules(entries, {"default:fake.done"}), {})

    def test_sent_on(self):
        areas = catalog.areas()
        self.assertEqual(catalog.check_entry(SENT, areas), [])
        for bad in ({"on": "fake.start"}, {"on": "Not A Topic", "run": ["x"]}, {"on": "a.b", "run": []},
                    {"on": "a.b", "run": ["x"], "more": 1}):
            self.assertTrue(catalog.check_entry({**SENT, "sent_on": bad}, areas), bad)
        self.assertTrue(catalog.check_entry({**SENT, "kind": "state"}, areas))
        got = rules_defaults.triggers([SENT, ENTRY])
        self.assertEqual(list(got), ["fake.start"])
        r, = got["fake.start"]
        self.assertEqual((r["id"], r["sends"], r["do"][0]["type"]), ("default:fake.morning", "fake.morning", "run"))
        self.assertEqual(rules_defaults.triggers([SENT], {"default:fake.morning"}), {})
        self.assertEqual(rules_defaults.rules([SENT]), {})   # no notify template: no notification rule


class OnTheBus(unittest.TestCase):
    def setUp(self):
        self.bus = Bus()
        plugin = os.path.join(self.bus.root, ".local/share/nightdrive/plugins/fake")
        os.makedirs(plugin)
        with open(os.path.join(plugin, "signals.json"), "w") as f:
            json.dump({"signals": [ENTRY, SENT]}, f)
        # notify-send's stand-in: one line of its arguments per notification
        self.shown = os.path.join(self.bus.root, "shown")
        stand_in = os.path.join(self.bus.root, "notify")
        with open(stand_in, "w") as f:
            f.write('#!/bin/sh\nprintf "%s|" "$@" >> "$(dirname "$0")/shown"\necho >> "$(dirname "$0")/shown"\n')
        os.chmod(stand_in, 0o755)
        self.bus.env["NIGHTDRIVE_RULES_NOTIFY"] = stand_in

    def tearDown(self):
        self.bus.stop()

    def lines(self, n, timeout=5):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if os.path.exists(self.shown):
                with open(self.shown) as f:
                    got = f.read().splitlines()
                if len(got) >= n:
                    return got
            time.sleep(0.02)
        return got if os.path.exists(self.shown) else []

    def rules(self, *args):
        return subprocess.run([RULES_CLI, *args], env=self.bus.env, capture_output=True, text=True, timeout=20)

    def test_shown_muted_and_instead(self):
        self.bus.start()
        self.bus.datagram({"t": "fake.done", "src": "fake", "data": {"name": "Build"}})
        line, = self.lines(1)
        self.assertIn("|Build is done|from fake|", line)
        self.assertIn("string:x-nightdrive-src:signals", line)
        listed = json.loads(self.rules("list", "--json").stdout)["defaults"]
        # The core's own (disk.low, #3773) are listed too: only the fake plugin's is this test's
        self.assertIn(("default:fake.done", False), [(r["id"], r["muted"]) for r in listed])
        self.assertEqual(self.rules("mute", "default:fake.done").returncode, 0)
        self.assertEqual(self.rules("remove", "default:fake.done").returncode, 1)
        self.bus.datagram({"t": "fake.done", "data": {"name": "Muted"}})
        self.assertEqual(self.rules("unmute", "default:fake.done").returncode, 0)
        r = self.rules("add", "fake.done", "--instead", "--notify", "Mine: {name}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.bus.datagram({"t": "fake.done", "data": {"name": "Again"}})
        got = self.lines(2)
        self.assertEqual(len(got), 2, got)
        self.assertIn("|Mine: Again|", got[1])
        self.assertNotIn("Muted", "".join(got))

    def test_sent_on_runs_and_mutes(self):
        self.bus.start()
        sent = os.path.join(self.bus.root, "sent")
        self.bus.datagram({"t": "fake.start"})
        end = time.monotonic() + 10
        while not os.path.exists(sent) and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(os.path.exists(sent), "the sent_on command never ran")
        listed = json.loads(self.rules("list", "--json").stdout)["defaults"]
        self.assertIn(("default:fake.morning", "fake.start"), [(r["id"], r["on"]) for r in listed])
        self.assertEqual(self.rules("mute", "default:fake.morning").returncode, 0)
        time.sleep(1.2)   # the engine looks at the muted file now and then (STAT_EVERY)
        self.bus.datagram({"t": "fake.start", "id": "again"})
        time.sleep(1)
        with open(sent) as f:
            self.assertEqual(f.read(), "x")

    def test_fallback_without_a_bus(self):
        r = subprocess.run([CLI, "emit", "fake.done", "name=Offline", "--src", "fake", "--or-notify"],
                           env=self.bus.env, capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 1)
        self.assertIn("shown here", r.stderr)
        line, = self.lines(1)
        self.assertIn("|Offline is done|from fake|", line)

    def test_fallback_of_a_name_that_is_not_utf8(self):
        """The command and emit_or_notify both show it, with ? for the bytes D-Bus would refuse (#4684)."""
        subprocess.run([CLI, "emit", "fake.done", b"name=k\xe4ynti", "--src", "fake", "--or-notify"],
                       env=self.bus.env, capture_output=True, timeout=10)
        self.assertIn("|k?ynti is done|from fake|", self.lines(1)[0])
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import rules_defaults as r; "
                "print(r.emit_or_notify('fake.done', {'name': 'p\\udce4iv\\udce4'}, 'fake'))")
        r = subprocess.run([sys.executable, "-c", code, HERE], env=self.bus.env, capture_output=True, text=True,
                           timeout=10)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "False"), r.stderr)
        self.assertIn("|p?iv? is done|from fake|", self.lines(2)[1])


if __name__ == "__main__":
    unittest.main()
