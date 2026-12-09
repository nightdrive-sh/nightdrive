#!/usr/bin/env python3
"""What a mail rule fills in for Claude (#4822): a rule's reminder ("No reply: {subject}") and notification
("{subject}") keep the signal they were filled from, and remind_list, remind_done's answer and notifications_recent
leave their text out when Access closes Mail or blocks the sender, as alarm_list does an alarm's (claude_view.py).
With Mail open they show it as before, and the user's own commands always do.

The rule runs through the runner (actions.run_job) into a throwaway home; Claude's tools run as their templates say,
remind's through its real command. The banner, remind.came and notify-send are stubbed: nothing shows or reaches a bus."""
import importlib.machinery, importlib.util, json, os, subprocess, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import actions  # noqa: E402
import claude_view  # noqa: E402
import rules_store, rules_wait  # noqa: E402,F401  rules_store first: it imports rules_wait

SCRIPTS = os.path.realpath(os.path.join(HERE, "../hypr/scripts"))
TOOLS = os.path.realpath(os.path.join(HERE, "../mcp/tools"))
sys.path.insert(0, SCRIPTS)
import remind_open  # noqa: E402
sys.path.insert(0, os.path.realpath(os.path.join(HERE, "../mcp")))
import access  # noqa: E402  its FILE is the home's at import: each test's own below

SUBJECT = "Secret offer"
MAIL = {"t": "mail.sent", "data": {"to": "matti@example.com", "subject": SUBJECT, "thread": "thread:1",
                                   "id": "m1@example.com"}}
REMIND = {"id": "r0000000a", "on": "mail.sent", "label": "No reply", "do": [{"type": "remind", "text": "No reply: {subject}"}]}
NOTIFY = {"id": "r0000000b", "on": "mail.sent", "label": "Sent", "do": [{"type": "notify", "title": "{subject}"}]}
OWN = {"id": "r0000000c", "on": "mail.sent", "label": "Plain", "do": [{"type": "remind", "text": "Sent something"}]}


def tool(file, name):
    with open(os.path.join(TOOLS, file)) as f:
        return next(t for t in json.load(f)["tools"] if t["name"] == name)


def load(name):
    loader = importlib.machinery.SourceFileLoader(name, os.path.join(SCRIPTS, name))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = d.name
        self.env = {**os.environ, "HOME": self.home, "NIGHTDRIVE_RULES_LOCK": os.path.join(self.home, "no-lock"),
                    "NIGHTDRIVE_SIGNALS": "/bin/true"}
        for p in (mock.patch.dict(os.environ, self.env), mock.patch.object(remind_open, "OPEN", None),
                  mock.patch.object(remind_open, "DONE", None),
                  mock.patch.object(access, "FILE", access.Path(self.home) / ".config/nightdrive/claude-access.json")):
            p.start()
            self.addCleanup(p.stop)

    def access(self, mail, blocked=()):
        d = os.path.join(self.home, ".config/nightdrive")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "claude-access.json"), "w") as f:
            json.dump({"version": 2, "level": "normal", "areas": {"mail": {"read": mail}}}, f)
        self.blocked = list(blocked)

    def claude_env(self):
        return {**self.env, "NIGHTDRIVE_MCP": "1", "NIGHTDRIVE_MCP_OPTIONS": json.dumps({"apps": []}),
                "NIGHTDRIVE_MCP_OPTIONS_FROM": json.dumps({"mail": {"blocked": self.blocked}})}


class Reminders(Base):
    def setUp(self):
        super().setUp()
        sent = []
        with mock.patch.object(remind_open, "banner", lambda *a, **k: True), \
                mock.patch.object(remind_open, "came", lambda *a, **k: None), \
                mock.patch.object(actions.subprocess, "run", lambda argv, **k: sent.append(argv)):
            for rule in (REMIND, OWN):
                self.assertEqual(actions.run_job(rule, MAIL), 0)
        self.assertEqual(sent, [])

    def remind(self, name, **args):
        """A remind tool's command as the MCP server runs it, through the real `remind`."""
        spec = tool("remind.json", name)
        self.assertIn("mail", spec["options_from"])     # the server hands it Mail's blocked list (run.environment)
        argv = [a.format(**args) for a in spec["command"] if isinstance(a, str)]
        self.assertEqual(argv[:2], ["nightdrive", "remind"])
        r = subprocess.run([os.path.join(SCRIPTS, "remind"), *argv[2:]], env=self.claude_env(), capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def mine(self):
        r = subprocess.run([os.path.join(SCRIPTS, "remind"), "list"], env=self.env, capture_output=True, text=True,
                           timeout=30)
        return r.stdout

    def closed(self):
        listed = self.remind("remind_list")
        self.assertNotIn(SUBJECT, listed)
        rows = {r["id"]: r for r in json.loads(listed)["reminders"]}
        self.assertEqual((rows["rule-r0000000a"]["message"], rows["rule-r0000000a"]["hidden"]),
                         (claude_view.HIDDEN_REMINDER, True))
        self.assertEqual(rows["rule-r0000000c"]["message"], "Sent something")   # nothing filled: the rule's own text
        self.assertNotIn("hidden", rows["rule-r0000000c"])
        done = self.remind("remind_done", id="rule-r0000000a")
        self.assertNotIn(SUBJECT, done)
        self.assertTrue(json.loads(done)["done"]["hidden"])
        with open(os.path.join(self.home, ".local/state/nightdrive/reminders-done.json")) as f:
            self.assertIn(f"No reply: {SUBJECT}", f.read())      # the user's own reopen has it whole

    def test_mail_closed(self):
        self.access("no")
        self.assertIn(f"No reply: {SUBJECT}", self.mine())     # the user's own list has it all
        self.closed()

    def test_a_blocked_sender(self):
        """Mail says so by the message; without notmuch (CI) it can't say, and that hides too."""
        self.access("allow", blocked=["example.com"])
        self.closed()

    def test_mail_open(self):
        self.access("allow")
        rows = {r["id"]: r for r in json.loads(self.remind("remind_list"))["reminders"]}
        self.assertEqual(rows["rule-r0000000a"]["message"], f"No reply: {SUBJECT}")
        self.assertNotIn("signal", rows["rule-r0000000a"])
        self.assertIn(f"No reply: {SUBJECT}", self.remind("remind_done", id="rule-r0000000a"))

    def test_later_keeps_its_signal(self):
        """Put off by Later, it waits as a time row that keeps the signal, and so does its open row when it comes."""
        self.access("no")
        rm = load("remind")
        with mock.patch.object(rm, "arm", lambda r: (True, "")), mock.patch.object(rm, "disarm", lambda rid: None), \
                mock.patch("sys.stdout"):
            remind_open.cmd_later(rm.Host(), type("A", (), {"id": "rule-r0000000a", "choice": "15", "json": True})())
        listed = self.remind("remind_list")
        self.assertNotIn(SUBJECT, listed)
        self.assertTrue(json.loads(listed)["reminders"][-1]["hidden"])

    def test_one_kept_before_signals_hides(self):
        with remind_open.rows() as open_:
            for r in open_:
                r.pop("signal")
        self.access("allow")
        self.assertNotIn(SUBJECT, self.remind("remind_list"))


class Notifications(Base):
    def rows(self, rule):
        """The history row Notifs.qml keeps of the rule's notification, its cause from notify-send's hint."""
        sent = []
        with mock.patch.object(actions.subprocess, "run", lambda argv, **k: sent.append(argv) or
                               subprocess.CompletedProcess(argv, 0, "", "")):
            self.assertEqual(actions.run_job(rule, MAIL), 0)
        argv = sent[0]
        hints = dict(argv[i + 1].split(":", 2)[1:] for i, x in enumerate(argv) if x == "-h")
        row = {"app": "Nightdrive", "summary": argv[-2], "body": argv[-1], "time": 0}
        return [{**row, "cause": hints["x-nightdrive-cause"]} if "x-nightdrive-cause" in hints else row]

    def recent(self, rows):
        spec = tool("notifications.json", "notifications_recent")
        self.assertEqual(spec["command"][:4], ["nightdrive", "notifications", "list", "--json"])
        n = load("notifications")
        out = []
        with mock.patch.dict(os.environ, self.claude_env()), \
                mock.patch.object(n, "ipc", lambda *a: json.dumps(rows) if a == ("rows",) else "false"), \
                mock.patch("builtins.print", lambda s: out.append(s)):
            n.cmd_list(type("A", (), {"limit": 10, "json": True})())
        return json.loads(out[0])

    def test_mail_closed(self):
        self.access("no")
        got = self.recent(self.rows(NOTIFY))
        self.assertEqual((got["notifications"], got["left_out"]), ([], 1))

    def test_a_blocked_sender(self):
        self.access("allow", blocked=["example.com"])
        self.assertEqual(self.recent(self.rows(NOTIFY))["notifications"], [])

    def test_mail_open(self):
        self.access("allow")
        got = self.recent(self.rows(NOTIFY))
        self.assertEqual([r["summary"] for r in got["notifications"]], [SUBJECT])
        self.assertNotIn("_cause", got["notifications"][0])

    def test_nothing_filled_has_no_cause(self):
        self.access("no")
        plain = {**NOTIFY, "do": [{"type": "notify", "title": "Mail went"}]}
        self.assertEqual([r["summary"] for r in self.recent(self.rows(plain))["notifications"]], ["Mail went"])


class Causes(unittest.TestCase):
    def test_a_waits_is_its_kept_signal(self):
        kept = rules_wait.kept_signal(MAIL)
        wait = {"id": "wait-1", "app": "wait", "row": {"id": "1", "signal": kept}, "on_expire": []}
        self.assertEqual(actions.cause_of({"type": "remind", "text": "No reply: x"}, wait, {}), kept)
        self.assertIsNone(actions.cause_of({"type": "remind", "text": "x"}, {**wait, "row": {"id": "1"}}, {}))

    def test_a_rows_text_is_its_own(self):
        row = {"id": "remind-1", "app": "remind", "row": {"id": "1", "message": "{subject}"}}
        self.assertEqual(actions.cause_of({"type": "remind", "text": "{subject}"}, row, MAIL), {})

    def test_a_rules_put_off_before_signals_were_kept(self):
        """Later on one recorded without its signal: the bus's firing of its time row can't tell, so it stays hidden."""
        row = {"id": "remind-rule-r1", "app": "remind", "row": {"id": "rule-r1", "message": "No reply: x"}}
        self.assertIsNone(actions.cause_of({"type": "remind", "text": "No reply: x"}, row, {}))

    def test_a_senders_own_text_has_no_cause(self):
        """A rule's failure, an alarm raised by a command: no hint, so notifications_recent keeps showing them."""
        self.assertNotIn("x-nightdrive-cause", " ".join(actions.notify_argv("A rule failed: x", "y")))
        self.assertIn("string:x-nightdrive-cause:null", actions.notify_argv("T", "x", cause=None))

    def test_the_banners_fallback_carries_it(self):
        """remind's own notification, when the banner can't show (restore at login, fire): a rule's has its cause."""
        sent = []
        with mock.patch.object(remind_open.subprocess, "run", lambda argv, **k: sent.append(argv)):
            remind_open.notify("No reply: x", "", {"id": "rule-r1", "signal": MAIL})
            remind_open.notify("Tea", "", {"id": "abc"})
            remind_open.notify("Plain", "", {"id": "rule-r2", "signal": {}})
        hinted = [any(a.startswith("string:x-nightdrive-cause:") for a in argv) for argv in sent]
        self.assertEqual(hinted, [True, False, False])
        # A rule's is the bus's own: no notification.received with its text on the bus (Notifs.qml's announce)
        self.assertEqual(["string:x-nightdrive-src:signals" in argv for argv in sent], [True, False, True])


if __name__ == "__main__":
    unittest.main()
