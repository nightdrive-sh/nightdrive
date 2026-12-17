#!/usr/bin/env python3
"""A source's notification keeps its look on the bus (#3777): `python3 config/signals/notify_look_test.py`. A template's
app, tag and desktop entry reach notify-send, a click button is the card's default action, a button with "if" shows
only when its field is there, and "when" decides whether the notification shows at all, on the bus and in the
fallback. The notifications go to a stand-in for notify-send, never to the desktop."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import actions  # noqa: E402
import catalog  # noqa: E402
import rules_defaults  # noqa: E402
from testbus import Bus, CLI  # noqa: E402

TEMPLATE = {"title": "{title}", "body": "{when}", "app": "Tasks", "icon": "lucide:list-checks", "tag": "tasks-{id}",
            "desktop_entry": "nightdrive-tasks", "when": [{"field": "batch", "op": "le", "value": 3}],
            "actions": [{"label": "Open", "run": ["tasks", "open"], "click": True},
                        {"label": "Join", "run": ["xdg-open", "{url}"], "if": "url"},
                        {"label": "Done", "run": ["tasks", "done", "{id}"]}]}
ENTRY = {"name": "fake.due", "kind": "event", "area": "apps-files", "summary": "A fake task is due.",
         "data": {"id": "its id", "title": "its title"}, "notify": TEMPLATE}


def stand_in(root, answer=""):
    """notify-send's stand-in: writes its arguments down, one line a notification, and answers ANSWER (a button)."""
    path = os.path.join(root, "notify")
    with open(path, "w") as f:
        f.write('#!/bin/sh\nprintf "%s|" "$@" >> "$(dirname "$0")/shown"\necho >> "$(dirname "$0")/shown"\n'
                f'printf "%s" "{answer}"\n')
    os.chmod(path, 0o755)
    return path


class Template(unittest.TestCase):
    def test_checked(self):
        areas = catalog.areas()
        self.assertEqual(catalog.check_entry(ENTRY, areas), [])
        bad = (("app", 1, "app is text"), ("when", "batch", "when is a list"),
               ("when", [{"field": "batch", "op": "near"}], "op"),
               ("actions", [{"label": "A", "run": ["a"], "click": True}] * 2, "one with"),
               ("actions", [{"label": "A", "run": ["a"]}] * 5, "at most 4"),
               ("actions", [{"label": "A", "run": ["a"], "if": ""}], "actions"))
        for k, v, text in bad:
            got = catalog.check_entry({**ENTRY, "notify": {**TEMPLATE, k: v}}, areas)
            self.assertTrue(any(text in p for p in got), (k, v, got))

    def test_rule_and_argv(self):
        r = rules_defaults.rule_of(ENTRY)
        self.assertEqual(r["if"], TEMPLATE["when"])
        msg = {"t": "fake.due", "data": {"id": "u1", "title": "Pay", "when": "Today 9:00", "batch": 1}}
        a = actions.filled(r["do"][0], msg)
        self.assertEqual([b["label"] for b in a["actions"]], ["Open", "Done"])   # no url, no Join
        argv = actions.notify_of(a)
        self.assertEqual(argv[1:3], ["-a", "Tasks"])
        self.assertIn("string:x-dunst-stack-tag:tasks-u1", argv)
        self.assertIn("string:desktop-entry:nightdrive-tasks", argv)
        self.assertIn("--action=default=Open", argv)
        self.assertIn("--action=1=Done", argv)
        self.assertEqual(argv[-3:], ["--", "Pay", "Today 9:00"])
        with_url = actions.filled(r["do"][0], {**msg, "data": {**msg["data"], "url": "https://x"}})
        self.assertEqual([b["label"] for b in with_url["actions"]], ["Open", "Join", "Done"])

    def test_later_gets_what_opens_it(self):
        # The card's Later (#4490): the click's command and the clearing signal ride along as hints, filled
        entry = {**ENTRY, "notify": {**TEMPLATE, "actions": [{"label": "Open", "run": ["nightmail", "show", "{id}"],
                                                              "click": True}],
                                     "clear": {"topic": "mail.sent", "match": {"thread": "{id}"}}, "glyph": "mail"}}
        self.assertEqual(catalog.notify_problems(entry["notify"], "event", False), [])
        r = rules_defaults.rule_of(entry)
        self.assertEqual(actions.problems(r["do"][0]), [])
        argv = actions.notify_of(actions.filled(r["do"][0], {"t": "fake.due", "data": {"id": "t:1", "batch": 1}}))
        self.assertIn("string:x-nightdrive-glyph:mail", argv)       # its quick task's icon (#4518)
        self.assertIn('string:x-nightdrive-open:["nightmail", "show", "t:1"]', argv)
        self.assertIn('string:x-nightdrive-clear:{"topic": "mail.sent", "match": {"thread": "t:1"}}', argv)
        # A clear that isn't one is refused
        bad = {**TEMPLATE, "clear": {"topic": "", "match": {"thread": 1}}}
        self.assertTrue(catalog.notify_problems(bad, "event", False))

    def test_click_runs_its_command(self):
        with tempfile.TemporaryDirectory() as root:
            old = actions.NOTIFY_SEND
            actions.NOTIFY_SEND = stand_in(root, "default")
            try:
                out = os.path.join(root, "ran")
                a = {"type": "notify", "title": "x", "actions": [
                    {"label": "Open", "run": ["sh", "-c", f"echo open > {out}"], "click": True},
                    {"label": "Done", "run": ["sh", "-c", f"echo done > {out}"]}]}
                actions.perform(a, {"id": "t"}, {"t": "fake.due", "data": {}})
                with open(out) as f:
                    self.assertEqual(f.read().strip(), "open")
            finally:
                actions.NOTIFY_SEND = old


class Scope(unittest.TestCase):
    """A button's command runs in a scope of its own when the runner is a unit's: Today's Open started its window in
    the rule's unit, and the unit's end took it at once (#4456)."""

    def test_in_service(self):
        with tempfile.TemporaryDirectory() as root:
            cg = os.path.join(root, "cgroup")
            old = os.environ.get("XDG_RUNTIME_DIR")
            os.environ["XDG_RUNTIME_DIR"] = root
            try:
                for path, manager, want in (("app.slice/nightdrive-rule-x.service", True, True),
                                            ("app.slice/run-p1.scope", True, False),
                                            ("app.slice/nightdrive-rule-x.service", False, False)):
                    with open(cg, "w") as f:
                        f.write(f"0::/user.slice/user@1000.service/{path}\n")
                    if manager:
                        os.makedirs(os.path.join(root, "systemd"), exist_ok=True)
                        open(os.path.join(root, "systemd/private"), "w").close()
                    elif os.path.exists(os.path.join(root, "systemd/private")):
                        os.remove(os.path.join(root, "systemd/private"))
                    self.assertEqual(actions.in_service(cg), want, (path, manager))
            finally:
                os.environ.pop("XDG_RUNTIME_DIR") if old is None else os.environ.update(XDG_RUNTIME_DIR=old)

    def test_today_open_in_its_own_scope(self):
        """today.morning's own template, both Opens (the card's click and the button), through systemd-run --scope."""
        with open(os.path.join(HERE, "../../plugins/today/signals.json")) as f:
            entry = json.load(f)["signals"][0]
        rule = rules_defaults.rule_of(entry)
        with tempfile.TemporaryDirectory() as root:
            bin_ = os.path.join(root, "bin")
            os.makedirs(bin_)
            for name, body in (("systemd-run", 'printf "%s|" "$@" >> "$LOG"; echo >> "$LOG"\n'
                                               'while [ "$1" != -- ]; do shift; done; shift; exec "$@"\n'),
                               ("today", 'echo "today $*" >> "$LOG"\n')):
                with open(os.path.join(bin_, name), "w") as f:
                    f.write("#!/bin/sh\n" + body)
                os.chmod(os.path.join(bin_, name), 0o755)
            log = os.path.join(root, "log")
            saved = actions.NOTIFY_SEND, actions.in_service, os.environ.get("PATH"), os.environ.get("LOG")
            os.environ.update(PATH=bin_ + ":" + os.environ.get("PATH", "/usr/bin:/bin"), LOG=log)
            actions.in_service = lambda: True
            try:
                for answer in ("default", "1"):
                    if os.path.exists(log):
                        os.remove(log)
                    actions.NOTIFY_SEND = stand_in(root, answer)
                    a = actions.filled(rule["do"][0], {"t": "today.morning", "data": {"summary": "3 events"}})
                    actions.perform(a, rule, {"t": "today.morning", "data": {}})
                    with open(log) as f:
                        lines = f.read().splitlines()
                    self.assertEqual(lines[0], "--user|--scope|--quiet|--collect|--|today|", (answer, lines))
                    self.assertEqual(lines[1], "today ", answer)
            finally:
                actions.NOTIFY_SEND, actions.in_service = saved[0], saved[1]
                for k, v in (("PATH", saved[2]), ("LOG", saved[3])):
                    os.environ.pop(k, None) if v is None else os.environ.update({k: v})


class When(unittest.TestCase):
    def setUp(self):
        self.bus = Bus()
        plugin = os.path.join(self.bus.root, ".local/share/nightdrive/plugins/fake")
        os.makedirs(plugin)
        with open(os.path.join(plugin, "signals.json"), "w") as f:
            json.dump({"signals": [ENTRY]}, f)
        self.shown = os.path.join(self.bus.root, "shown")
        self.bus.env["NIGHTDRIVE_RULES_NOTIFY"] = stand_in(self.bus.root)

    def tearDown(self):
        self.bus.stop()

    def lines(self, n, timeout=5):
        end, got = time.monotonic() + timeout, []
        while time.monotonic() < end:
            if os.path.exists(self.shown):
                with open(self.shown) as f:
                    got = f.read().splitlines()
                if len(got) >= n:
                    break
            time.sleep(0.02)
        return got

    def test_on_the_bus(self):
        self.bus.start()
        self.bus.datagram({"t": "fake.due", "src": "fake", "data": {"id": "a", "title": "Many", "batch": 5}})
        self.bus.datagram({"t": "fake.due", "src": "fake", "data": {"id": "b", "title": "Alone", "batch": 1}})
        got = self.lines(1)
        time.sleep(0.3)
        got = self.lines(1)
        self.assertEqual(len(got), 1, got)
        self.assertIn("|Alone|", got[0])
        self.assertTrue(got[0].startswith("-a|Tasks|"), got[0])

    def test_fallback(self):
        for title, batch in (("Many", 5), ("Alone", 1)):
            r = subprocess.run([CLI, "emit", "fake.due", "--json", json.dumps({"id": "c", "title": title, "batch": batch}),
                                "--src", "fake", "--or-notify"], env=self.bus.env, capture_output=True, text=True,
                               timeout=10)
            self.assertEqual(r.returncode, 1, r.stderr)
        got = self.lines(1)
        time.sleep(0.3)
        got = self.lines(1)
        self.assertEqual(len(got), 1, got)
        self.assertIn("|Alone|", got[0])


if __name__ == "__main__":
    unittest.main()
