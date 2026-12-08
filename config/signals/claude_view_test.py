#!/usr/bin/env python3
"""What Claude sees of rules, alarms and the bus (claude_view.py, #4688): with Mail closed in Access, or only a sender
blocked, a mail's subject and recipient come by none of signals_recent, rules_list, alarm_list and alarm_ack, while
the user's own commands show it all. Over a bus of the tests' own, through the tools' real commands."""
import json, os, subprocess, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import alarms  # noqa: E402
import claude_view  # noqa: E402
import wire  # noqa: E402
from testbus import Bus  # noqa: E402

SCRIPTS = os.path.realpath(os.path.join(HERE, "../hypr/scripts"))
TOOLS = os.path.realpath(os.path.join(HERE, "../mcp/tools/signals.json"))
SUBJECT, TO = "Secret offer", "matti@example.com"
MAIL = {"to": TO, "subject": SUBJECT, "thread": "thread:1", "id": "m1@example.com"}
RULES = [{"id": "r0000000a", "on": "mail.sent", "label": "No reply", "do": [{"type": "remind", "text": "No reply: {subject}"}],
          "unless": {"on": "mail.new", "if": [{"field": "from", "op": "contains", "value": "{to}"}], "within": 3600}},
         {"id": "r0000000b", "on": "mail.sent", "label": "Sent", "do": [{"type": "alarm", "text": "{to}: {subject}", "title": "{subject}"}]},
         {"id": "r0000000c", "on": "user.washer", "label": "Washer", "do": [{"type": "alarm", "text": "Done in {minutes}"}]},
         {"id": "r0000000d", "on": "alarm.raised", "if": [{"field": "label", "op": "eq", "value": "Sent"}], "label": "Again",
          "do": [{"type": "alarm", "text": "Again: {text}"}]}]


class Commands(unittest.TestCase):
    def setUp(self):
        self.bus = Bus().start()
        self.addCleanup(self.bus.stop)
        with open(TOOLS) as f:
            self.tools = {t["name"]: t for t in json.load(f)["tools"]}
        self.bus.write_rules(RULES)
        self.bus.datagram({"t": "mail.sent", "data": MAIL})
        self.bus.datagram({"t": "user.washer", "data": {"minutes": 52}})
        self.bus.ask({"op": "recent"})      # a round trip: the datagrams are in

    def access(self, **read):
        """The user's own Read per area, on the Normal level."""
        d = os.path.join(self.bus.root, ".config/nightdrive")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "claude-access.json"), "w") as f:
            json.dump({"version": 2, "level": "normal", "areas": {a: {"read": v} for a, v in read.items()}}, f)

    def claude(self, name, blocked=(), **args):
        tool = self.tools[name]
        self.assertEqual(tool["options_from"], ["mail", "notifications"])
        argv = [a.format(**args) for a in tool["command"] if isinstance(a, str)]
        env = {"NIGHTDRIVE_MCP": "1", "NIGHTDRIVE_MCP_OPTIONS_FROM": json.dumps({"mail": {"blocked": list(blocked)}})}
        return self.run_(argv[1:], env)

    def run_(self, argv, env=None):
        r = subprocess.run([os.path.join(SCRIPTS, argv[0]), *argv[1:]], env={**self.bus.env, **(env or {})},
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def every(self, blocked=()):
        """All that Claude's tools give, the last one acting."""
        return {"signals_recent": self.claude("signals_recent", blocked), "rules_list": self.claude("rules_list", blocked),
                "alarm_list": self.claude("alarm_list", blocked),
                "alarm_ack": self.claude("alarm_ack", blocked, id="all")}

    def closed(self, got):
        for name, text in got.items():
            self.assertNotIn(SUBJECT, text, name)
            self.assertNotIn(TO, text, name)
        up = json.loads(got["alarm_list"])["alarms"]
        self.assertEqual({a["title"]: (a["text"], a.get("hidden", False)) for a in up},
                         {"Sent": ("", True), "Again": ("", True), "Washer": ("Done in 52", False)})
        self.assertEqual(len(json.loads(got["alarm_ack"])["ids"]), 3)
        rules = json.loads(got["rules_list"])["rules"]
        self.assertEqual(rules[:4], [{**r, **{k: v for k, v in rules[i].items() if k not in r}} for i, r in enumerate(RULES)])
        self.assertEqual((rules[4]["row"]["rule"], rules[4]["hidden"]), ("r0000000a", True))

    def test_the_users_own_show_everything(self):
        self.access(mail="no")
        wait = json.loads(self.run_(["rules", "list", "--json"]))["rules"][4]
        self.assertEqual(wait["row"]["signal"]["data"], MAIL)
        self.assertEqual((wait["on_expire"][0]["text"], wait["if"][0]["value"]), (f"No reply: {SUBJECT}", TO))
        self.assertIn(f"{TO}: {SUBJECT}", self.run_(["alarm", "list"]))
        self.assertIn(f"Again: {TO}: {SUBJECT}", self.run_(["signals", "recent", "alarm.raised"]))

    def test_mail_closed(self):
        self.access(mail="no")
        self.closed(self.every())

    def test_mail_asks(self):      # Normal's own: nothing can ask here
        self.closed(self.every())

    def test_mail_open(self):
        self.access(mail="allow")
        got = self.every()
        for name, text in got.items():
            self.assertIn(SUBJECT, text, name)
        self.assertNotIn('"signal": {', got["alarm_list"])

    def test_a_blocked_recipient(self):
        """Mail says so by the address; without notmuch (CI) it can't say, and that hides too."""
        self.access(mail="allow")
        self.closed(self.every(blocked=["example.com"]))


class Rows(unittest.TestCase):
    def view(self, *allowed):
        v = claude_view.View()
        v.allowed = {"signals", *allowed}
        return v

    def test_another_tools_rows(self):
        rows = [{"id": "remind-1", "app": "remind", "row": {"id": "1", "message": "Pills"}, "on": "wake", "once": True,
                 "do": [{"type": "remind", "text": "Pills"}], "label": "Remind: Pills"}]
        self.assertEqual(self.view("notifications").rules(rows), rows)
        self.assertEqual(self.view().rules(rows), [{"id": "remind-1", "app": "remind", "on": "wake", "once": True, "do": [],
                                                    "hidden": True}])
        fired = {"t": "rule.fired", "data": {"rule": "remind-1", "label": "Remind: Pills", "topic": "wake"}}
        self.assertEqual(self.view("notifications").signals([fired]), [fired])
        self.assertNotIn("Pills", json.dumps(self.view().signals([fired])))

    def test_reminders(self):
        own = {"t": "remind.came", "data": {"id": "1", "text": "Pills", "note": "n"}}
        made = {"t": "remind.came", "data": {"id": "rule-r1", "text": "No reply: " + SUBJECT, "note": ""}}
        self.assertEqual(self.view("notifications").signals([own, made])[0], own)
        self.assertEqual([m["data"] for m in self.view().signals([own])], [{"id": "1"}])
        self.assertEqual(self.view("notifications").signals([made])[0]["data"], {"id": "rule-r1"})
        back = {"id": "remind-rule-r1", "app": "remind", "row": {"message": SUBJECT}, "on": "timer.fired", "do": [],
                "label": "Remind: " + SUBJECT}
        self.assertNotIn(SUBJECT, json.dumps(self.view("notifications").rules([back])))

    def test_a_quick_tasks_title(self):
        r = {"id": "quick-1", "on": "mail.sent", "do": [], "label": "Quick task: " + SUBJECT}
        self.assertEqual(self.view("mail", "tasks").rules([r])[0]["label"], "Quick task")

    def test_what_cant_be_told_hides(self):
        v = self.view("mail")
        a = {"id": "a1", "title": "T", "text": "x", "label": "L", "rule": "r1"}
        self.assertEqual(v.alarms([a])[0], {**a, "title": "L", "text": "", "hidden": True})      # raised before the update
        self.assertTrue(v.alarms([{**a, "signal": {"t": "mail.new"}}])[0]["hidden"])              # too big: its data gone
        self.assertEqual(v.alarms([{**a, "signal": {}}])[0], a)                                  # an expired rule's own text
        self.assertEqual(v.alarms([{**a, "rule": ""}])[0], {**a, "rule": ""})                    # a command's

    def test_a_field_of_a_closed_area(self):
        s = {"t": "window.opened", "data": {"app": "Firefox", "title": "Bank"}}
        a = {"id": "a1", "title": "T", "text": "Bank", "label": "L", "rule": "r1", "signal": s}
        self.assertEqual(self.view("apps-files").alarms([a])[0]["text"], "")
        self.assertEqual(self.view("apps-files", "screen").alarms([a])[0]["text"], "Bank")


class Cause(unittest.TestCase):
    def test_a_deep_signal_doesnt_stop_the_alarm(self):
        deep = {}
        for _ in range(wire.MAX_DEPTH - 3):
            deep = {"x": deep}
        s = {"t": "user.x", "data": deep}
        self.assertIsNotNone(wire.normalise(dict(s), 0)[0])
        self.assertEqual(alarms.cause(s), {"t": "user.x"})


if __name__ == "__main__":
    unittest.main()
