#!/usr/bin/env python3
"""Quick tasks (#4488): `.github/ci/check.py --test plugins/tasks/lib/quick_test.py`. A notification put off with
Later is one, in a folder no list shows; a step of the user's own on an open task is one too, read from the task, so a
tick in either place is a tick in both; a task due later keeps its steps out until then; done goes back with its undo;
every change rewrites the cache the sessions bar watches."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

MAIL = {"title": "Anna: the offer", "body": "Can you look at it today?",
        "app": {"name": "Mail", "entry": "nightmail", "icon": "nightdrive-mail"},
        "open": ["nightmail", "show", "abc123"], "clear": {"topic": "mail.sent", "match": {"thread": "t1"}}}


class Quick(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_")) and k != "CLAUDECODE"}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"),
                        NIGHTDRIVE_TASKS_NO_SIGNALS="1")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *argv, stdin=None):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env=self.env, timeout=30, input=stdin if stdin is not None else "")

    def ok(self, *argv, stdin=None):
        p = self.run_cli(argv[0], "--json", *argv[1:], stdin=stdin)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def rows(self, *extra):
        return self.ok("quick", "list", *extra)["rows"]

    def cache(self):
        return json.loads((self.home / "state/nightdrive/tasks/quick.json").read_text())["rows"]

    def later(self):
        return self.ok("quick", "add", "--stdin", stdin=json.dumps(MAIL))

    def test_later_is_kept_with_what_opens_it(self):
        r = self.later()
        self.assertEqual((r["kind"], r["title"], r["open"], r["clear"]["topic"], r["app"]["name"]),
                         ("later", "Anna: the offer", ["nightmail", "show", "abc123"], "mail.sent", "Mail"))
        self.assertEqual([x["id"] for x in self.rows()], [r["id"]])
        self.assertEqual([x["id"] for x in self.cache()], [r["id"]])
        # No list: not among the lists, nor a task of any list
        self.assertEqual(self.ok("lists"), [])
        self.assertEqual(self.ok("list", "--view", "all")["tasks"], [])

    def test_the_icon_is_kept_as_it_is_made(self):
        # The Lucide icon of what it came from (#4518): the card's (Notifs.qml's --glyph), as a name
        self.ok("quick", "add", "--app", "Remind", "--entry", "x", "--glyph", "lucide:alarm-clock", "Laundry")
        self.ok("quick", "add", "--stdin", stdin=json.dumps(dict(MAIL, icon="mail")))
        self.ok("quick", "add", "--app", "Slack", "--entry", "slack", "--icon", "slack", "Mikko")     # only its own
        self.ok("quick", "add", "--app", "Odd", "--entry", "odd", "--glyph", "/no/../name", "Kept without it")
        got = {r["title"]: r["icon"] for r in self.rows()}
        self.assertEqual(got, {"Laundry": "alarm-clock", "Anna: the offer": "mail", "Mikko": "", "Kept without it": ""})
        self.assertEqual({r["title"]: r["icon"] for r in self.cache()}, got)

    def test_a_notification_starting_with_a_dash_is_kept(self):
        # Notifs.qml's Later sends this shape on stdin (#4758): as --body -x / --app -foo argparse took them for
        # options and exited 2, and the notification was gone with no quick task
        d = {"title": "--force", "body": "-x", "icon": "",
             "app": {"name": "-foo", "entry": "", "icon": "", "wmclass": "-w"}}
        r = self.ok("quick", "add", "--stdin", stdin=json.dumps(d))
        self.assertEqual((r["title"], r["body"], r["app"]["name"]), ("--force", "-x", "-foo"))
        self.assertEqual([x["title"] for x in self.rows()], ["--force"])

    def test_a_steps_icon_is_its_sort(self):
        n = str(self.ok("add", "Ship it")["number"])
        self.ok("edit", "--step", "Update the Hub", "--cmd", "nightdrive hub update", n)
        for text in ("Send it to TestFlight", "Make the build", "Look at the lamp"):
            self.ok("edit", "--step", text, n)
        self.assertEqual([r["icon"] for r in self.rows()], ["terminal", "upload", "package", "list-checks"])
        self.ok("step", "--tick", "1", n)           # a rewrite keeps the others'
        self.assertEqual([r["icon"] for r in self.rows()], ["upload", "package", "list-checks"])
        # One from before has none, and isn't given one afterwards
        f = next(p for p in (self.home / "tasks").rglob("*.ics") if "STEPS" in p.read_text())
        raw = f.read_text().replace("\r\n ", "").replace("\n ", "")
        f.write_bytes(raw.replace('\\, "icon": "upload"', "").replace("\r\n", "\n").replace("\n", "\r\n").encode())
        self.ok("step", "--tick", "3", n)
        self.assertEqual([r["icon"] for r in self.rows()], ["", "list-checks"])

    def test_done_and_its_undo(self):
        r = self.later()
        d = self.ok("quick", "done", r["id"][:8])
        self.assertTrue(d["done"])
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.cache(), [])
        self.ok("restore", d["undo"])
        self.assertEqual([x["id"] for x in self.rows()], [r["id"]])
        self.assertEqual(len(self.cache()), 1)      # the undo rewrote it too
        # The add's own undo takes it away
        self.ok("restore", r["undo"])
        self.assertEqual(self.rows(), [])

    def test_a_step_is_one_and_ticks_both_ways(self):
        t = self.ok("add", "Ship it")
        n = str(t["number"])
        self.ok("edit", "--step", "Update the Hub", "--cmd", "nightdrive hub update", n)
        self.ok("edit", "--step", "Restart Quickshell", n)
        rows = self.rows()
        self.assertEqual([(x["kind"], x["title"], x["task"]["number"]) for x in rows],
                         [("step", "Update the Hub", t["number"]), ("step", "Restart Quickshell", t["number"])])
        self.assertEqual(rows[0]["cmd"], "nightdrive hub update")
        self.assertEqual(rows[0]["open"], ["tasks", "task", n])
        self.assertEqual(len(self.cache()), 2)      # the edit rewrote it
        # Ticked here: ticked on the task
        self.ok("quick", "done", rows[0]["id"])
        self.assertTrue(self.ok("show", n)["steps"][0]["done"])
        self.assertEqual([x["title"] for x in self.rows()], ["Restart Quickshell"])
        # Ticked in Tasks: gone here, and from the cache the change rewrote
        self.ok("step", "--tick", "2", n)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.cache(), [])

    def test_a_done_tasks_steps_go(self):
        n = str(self.ok("add", "Ship it")["number"])
        self.ok("edit", "--step", "Update the Hub", n)
        self.ok("done", "--anyway", "--steps-done", n)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.cache(), [])

    def test_a_step_names_the_same_one_after_another_goes(self):
        n = str(self.ok("add", "Ship it")["number"])
        self.ok("edit", "--step", "One", n)
        self.ok("edit", "--step", "Two", n)
        two = self.rows()[1]["id"]
        self.ok("step", "--remove", "1", n)
        self.ok("quick", "done", two)
        self.assertEqual([(s["text"], bool(s["done"])) for s in self.ok("show", n)["steps"]], [("Two", True)])

    def test_the_last_step_removed_leaves_the_cache(self):
        # The task has no steps after the change, but had one before (#4695)
        n = str(self.ok("add", "Ship it")["number"])
        self.ok("edit", "--step", "Only one", n)
        self.assertEqual(len(self.cache()), 1)
        self.ok("step", "--remove", "1", n)
        self.assertEqual(self.cache(), [])

    def test_an_inner_tasks_steps_go_with_its_done(self):
        # done --with-inner: the change's answer is the task above, the steps were the inner one's (#4695)
        top = str(self.ok("add", "Effort")["number"])
        inner = str(self.ok("add", "--parent", top, "Inside")["number"])
        self.ok("edit", "--step", "Restart it", inner)
        self.assertEqual(len(self.cache()), 1)
        self.ok("done", "--anyway", "--steps-done", "--with-inner", top)
        self.assertEqual(self.cache(), [])

    def test_a_removed_lists_steps_go(self):
        n = str(self.ok("add", "--list", "Work", "Ship it")["number"])
        self.ok("edit", "--step", "Restart it", n)
        self.assertEqual(len(self.cache()), 1)
        r = self.ok("list-remove", "--with-tasks", "Work")
        self.assertEqual(self.cache(), [])
        self.ok("restore", r["undo"])       # and its undo brings it back
        self.assertEqual(len(self.cache()), 1)

    def test_done_twice_is_done_already(self):
        # A double click, or Run's command succeeding after the step was ticked: no crash, exit 0 (#4695)
        n = str(self.ok("add", "Ship it")["number"])
        self.ok("edit", "--step", "One", n)
        sid = self.rows()[0]["id"]
        self.ok("quick", "done", sid)
        again = self.ok("quick", "done", sid)
        self.assertEqual((again["done"], again.get("already"), again.get("undo")), (True, True, None))
        r = self.later()
        self.ok("quick", "done", r["id"])
        self.assertTrue(self.ok("quick", "done", r["id"])["already"])
        self.assertEqual(self.rows(), [])
        # Open still finds a ticked step, the row a screen may still show: it opens its task (a stand-in tasks)
        local = self.home / ".local/bin"
        local.mkdir(parents=True)
        (local / "tasks").write_text('#!/bin/sh\necho "$@" > "$HOME/stand-in"\n')
        (local / "tasks").chmod(0o755)
        self.env["PATH"] = "/usr/bin:/bin"
        self.assertEqual(self.ok("quick", "open", sid)["opened"], ["tasks", "task", n])

    def test_a_task_due_later_holds_its_steps(self):
        n = str(self.ok("add", "--due", "tomorrow 18:00", "At home")["number"])
        self.ok("edit", "--step", "Plug in the speaker", n)
        self.assertEqual(self.rows(), [])
        held = self.rows("--all")
        self.assertEqual(len(held), 1)
        self.assertTrue(held[0]["until"].endswith("18:00"), held[0]["until"])
        self.assertEqual(self.cache()[0]["until"], held[0]["until"])     # the bar tells by until itself

    def test_wrong_ones_are_refused(self):
        bad = [{"title": "  "}, {"title": "x"},                     # no title; nothing that opens it
               {"title": "x", "open": "nightmail show"},           # an argv is a list
               {"title": "x", "open": ["a"], "clear": {"match": {}}}]
        for d in bad:
            self.assertNotEqual(self.run_cli("quick", "add", "--json", "--stdin", stdin=json.dumps(d)).returncode, 0, d)
        self.assertNotEqual(self.run_cli("quick", "done", "nope").returncode, 0)
        self.assertEqual(self.rows(), [])

    def run_and_wait(self, qid):
        # A stand-in terminal: runs what comes after its --, then leaves a mark, as the real one's window would close
        term = self.home / "term"
        term.write_text('#!/bin/sh\nwhile [ "$1" != "--" ]; do shift; done; shift\n"$@"\necho $? > "$HOME/ran"\n')
        term.chmod(0o755)
        self.env["NIGHTDRIVE_QUICK_TERMINAL"] = str(term)
        self.ok("quick", "run", qid)
        for _ in range(100):
            if (self.home / "ran").is_file():
                break
            time.sleep(0.1)
        code = (self.home / "ran").read_text().strip()
        (self.home / "ran").unlink()
        return code

    def test_run_clears_only_on_success(self):
        # A command's quick task (#4492): exit 0 clears it, a failure keeps it
        n = str(self.ok("add", "Ship it")["number"])
        self.ok("edit", "--step", "Fails", "--cmd", "exit 3", n)
        self.ok("edit", "--step", "Works", "--cmd", "echo 'it, works' > \"$HOME/out\"", n)
        fails, works = self.rows()
        self.assertEqual(self.run_and_wait(fails["id"]), "3")
        self.assertEqual(self.run_and_wait(works["id"]), "0")
        self.assertEqual((self.home / "out").read_text(), "it, works\n")
        self.assertEqual([x["title"] for x in self.rows()], ["Fails"])
        self.assertEqual([bool(st["done"]) for st in self.ok("show", n)["steps"]], [False, True])
        # Nothing to run: refused
        r = self.later()
        self.assertNotEqual(self.run_cli("quick", "run", r["id"]).returncode, 0)

    def test_run_finds_commands_in_local_bin(self):
        # Quickshell's PATH may lack ~/.local/bin, where `nightdrive` is: Run puts it first, as a login shell does
        # (#4510). A stand-in, never the real nightdrive restart
        local = self.home / ".local/bin"
        local.mkdir(parents=True)
        (local / "nightdrive").write_text('#!/bin/sh\necho "$@" > "$HOME/stand-in"\n')
        (local / "nightdrive").chmod(0o755)
        self.env["PATH"] = "/usr/bin:/bin"
        n = str(self.ok("add", "Land it")["number"])
        self.ok("edit", "--step", "Restart", "--cmd", "nightdrive restart", n)
        self.assertEqual(self.run_and_wait(self.rows()[0]["id"]), "0")
        self.assertEqual((self.home / "stand-in").read_text(), "restart\n")
        self.assertEqual(self.rows(), [])

    def test_open_runs_its_link_and_keeps_it(self):
        # Opening alone doesn't clear it (decision 4)
        r = self.ok("quick", "add", "--open", json.dumps(["sh", "-c", 'echo opened > "$HOME/opened"']), "Look at it")
        self.ok("quick", "open", r["id"])
        for _ in range(100):
            if (self.home / "opened").is_file():
                break
            time.sleep(0.1)
        self.assertEqual((self.home / "opened").read_text(), "opened\n")
        self.assertEqual([x["id"] for x in self.rows()], [r["id"]])

    def test_open_finds_tasks_in_local_bin(self):
        # A step opens its task with a bare `tasks`, in ~/.local/bin, which the sessions bar's PATH (Quickshell's)
        # may lack: its click did nothing (#4513). A stand-in tasks says what it was asked
        local = self.home / ".local/bin"
        local.mkdir(parents=True)
        (local / "tasks").write_text('#!/bin/sh\necho "$@" > "$HOME/stand-in"\n')
        (local / "tasks").chmod(0o755)
        n = str(self.ok("add", "Send the build")["number"])
        self.ok("edit", "--step", "Send it to TestFlight", n)
        self.env["PATH"] = "/usr/bin:/bin"
        self.ok("quick", "open", self.rows()[0]["id"])
        for _ in range(100):
            if (self.home / "stand-in").is_file() and (self.home / "stand-in").read_text():
                break
            time.sleep(0.1)
        self.assertEqual((self.home / "stand-in").read_text(), f"task {n}\n")
        # One it can't start says so, where it said nothing
        r = self.ok("quick", "add", "--open", json.dumps(["no-such-opener"]), "Nowhere")
        p = self.run_cli("quick", "open", r["id"])
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("no-such-opener", p.stderr)

    def rules(self):
        f = self.home / ".local/state/nightdrive/rules.json"
        return json.loads(f.read_text())["rules"] if f.is_file() else []

    def test_a_mail_clears_itself_on_the_reply(self):
        # Its clear becomes a one-shot rule (#4492): on mail.sent in its thread, `tasks quick done --by auto`
        r = self.later()
        self.assertTrue(r["armed"])
        rule, = self.rules()
        self.assertEqual((rule["id"], rule["on"], rule["once"]), ("quick-" + r["id"], "mail.sent", True))
        self.assertEqual(rule["if"], [{"field": "thread", "op": "eq", "value": "t1"}])
        sys.path.insert(0, str(HERE.parents[2] / "config/signals"))
        import rules_match
        self.assertTrue(rules_match.matches(rule, {"t": "mail.sent", "data": {"thread": "t1"}}, {}))
        self.assertFalse(rules_match.matches(rule, {"t": "mail.sent", "data": {"thread": "t2"}}, {}))
        # The runner runs its argv: cleared, by auto
        argv = rule["do"][0]["argv"]
        p = subprocess.run(argv, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.rows(), [])

    def test_clearing_by_hand_takes_its_rule(self):
        r = self.later()
        d = self.ok("quick", "done", r["id"])
        self.assertEqual(self.rules(), [])
        self.ok("restore", d["undo"])                  # back open: its rule again
        self.assertEqual([x["id"] for x in self.rules()], ["quick-" + r["id"]])
        self.ok("restore", r["undo"])                  # its add undone: no rule left behind
        self.assertEqual(self.rules(), [])

    def test_its_flags_too(self):
        r = self.ok("quick", "add", "--app", "Slack", "--wmclass", "chrome-app.slack.com", "--body", "@jari", "Reply to Mikko")
        self.assertEqual((r["title"], r["app"]["wmclass"], r["open"]), ("Reply to Mikko", "chrome-app.slack.com", []))

    def test_a_list_named_so_stays_a_list(self):
        self.ok("list-new", "Quick tasks")
        self.later()
        self.assertEqual([l["name"] for l in self.ok("lists")], ["Quick tasks"])
        self.assertEqual(len(self.rows()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
