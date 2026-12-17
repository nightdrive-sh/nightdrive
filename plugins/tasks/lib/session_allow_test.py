#!/usr/bin/env python3
"""Allow for this session (#4956, session_allow.py, permit.py): run with `.github/ci/check.py --test
plugins/tasks/lib/session_allow_test.py`. A card answered so allows the same kind of call for the rest of the session:
its answer carries Claude Code's session rule, a later call of that kind gets no card (a later turn's process too),
and one of another kind still asks. Claude Code is work_test.py's fake, and permit.py is run as Claude Code runs it."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import permit_test  # noqa: E402
import session_allow as sa  # noqa: E402


class Kind(unittest.TestCase):
    def test_commands(self):
        k = sa.kind("Bash", {"command": "~/.local/bin/tasks edit 3359 --note-append 'Still relevant: yes'"})
        self.assertEqual((k["kind"], k["value"]), ("prefix", "~/.local/bin/tasks edit"))
        self.assertEqual(k["label"], "Bash: ~/.local/bin/tasks edit …")
        self.assertEqual(k["rule"], {"toolName": "Bash", "ruleContent": "~/.local/bin/tasks edit:*"})
        self.assertEqual(sa.kind("Bash", {"command": "git push origin dev"})["value"], "git push")
        self.assertEqual(sa.kind("Bash", {"command": "touch /tmp/x"})["value"], "touch")     # an argument, not a sub
        self.assertEqual(sa.kind("Bash", {"command": "tasks 12"})["kind"], "exact")       # no subcommand: as written
        # Not one plain command, or one that runs what it is given: only as written
        for c in ("python3 -c 'print(1)'", "bash x.sh", "sudo dnf install x", "ls && rm -rf x", "echo $HOME",
                  "env A=1 rm x", "/usr/bin/python3 x.py", "find . -delete"):
            k = sa.kind("Bash", {"command": c})
            self.assertEqual((k["kind"], k["value"]), ("exact", c), c)
            self.assertIsNone(k["rule"])           # matched from the session's file, as written
        self.assertIn("only as written", sa.kind("Bash", {"command": "ls | wc"})["label"])
        self.assertIsNone(sa.kind("Bash", {"command": "  "}))

    def test_other_tools(self):
        k = sa.kind("Edit", {"file_path": "/home/u/p/src/a.py", "old_string": "a", "new_string": "b"})
        self.assertEqual((k["tool"], k["value"], k["label"]), ("Edit", "/home/u/p/src", "Edit: /home/u/p/src/…"))
        self.assertEqual(k["rule"], {"toolName": "Edit", "ruleContent": "//home/u/p/src/**"})
        self.assertEqual(sa.kind("Write", {"file_path": "b.txt"}, "/w")["value"], "/w")
        self.assertEqual(sa.kind("Grep", {"pattern": "x", "path": "/w/lib"})["value"], "/w/lib")
        k = sa.kind("WebFetch", {"url": "https://Docs.Example.com:443/a?b"})
        self.assertEqual((k["value"], k["rule"]["ruleContent"]), ("docs.example.com", "domain:docs.example.com"))
        k = sa.kind("mcp__nightdrive__mail_send", {"to": "x"})
        self.assertEqual((k["kind"], k["rule"]), ("any", {"toolName": "mcp__nightdrive__mail_send"}))
        for tool in ("AskUserQuestion", "ExitPlanMode"):
            self.assertIsNone(sa.kind(tool, {}))

    def test_matches_only_the_same_kind(self):
        k = sa.kind("Bash", {"command": "~/.local/bin/tasks edit 1 --note-append x"})
        for c in ("~/.local/bin/tasks edit 2 --due fri", "~/.local/bin/tasks  edit 1"):
            self.assertTrue(sa.matches(k, "Bash", {"command": c}), c)
        for c in ("~/.local/bin/tasks done 1", "tasks edit 1", "~/.local/bin/tasks edit 1 && rm -rf ~",
                  "~/.local/bin/tasks edit $(id)", "~/.local/bin/tasks editx 1", "~/.local/bin/tasks"):
            self.assertFalse(sa.matches(k, "Bash", {"command": c}), c)
        self.assertFalse(sa.matches(k, "Write", {"command": "~/.local/bin/tasks edit 1"}))
        exact = sa.kind("Bash", {"command": "ls | wc -l"})
        self.assertTrue(sa.matches(exact, "Bash", {"command": " ls | wc -l\n"}))
        self.assertFalse(sa.matches(exact, "Bash", {"command": "ls | wc"}))
        folder = sa.kind("Edit", {"file_path": "/p/src/a.py"})
        self.assertTrue(sa.matches(folder, "Write", {"file_path": "/p/src/deep/b.py"}))
        self.assertTrue(sa.matches(folder, "MultiEdit", {"file_path": "/p/src/c.py", "edits": []}))
        for p in ("/p/srcx/a.py", "/p/a.py", "/p/src/../x.py"):
            self.assertFalse(sa.matches(folder, "Edit", {"file_path": p}), p)
        self.assertFalse(sa.matches(folder, "Read", {"file_path": "/p/src/a.py"}))     # reading isn't editing

    def test_nothing_broader_than_shown(self):
        """What the review found (#4956): each would have let a broader kind through"""
        for c in ("CI=1 python3 x.py", "FOO=1 bash -c x", "python3.12 x.py", "node22 x.js", "/usr/bin/python3.11 x",
                  "pypy3 x.py", "busybox sh", "sed -n 1p f", "git -C /r status", "npm run build", "cargo run",
                  "hyprctl dispatch exec foot", "make test"):
            self.assertEqual(sa.kind("Bash", {"command": c})["kind"], "exact", c)
        star = sa.kind("Bash", {"command": "rm -rf build/*"})
        self.assertEqual((star["kind"], sa.update(star)), ("exact", []))     # no wildcard rule for Claude Code
        self.assertFalse(sa.matches(star, "Bash", {"command": "rm -rf build/ /home/u"}))
        k = sa.kind("WebFetch", {"url": "https://github.com/x"})
        for url in ("https://github.com@evil.example/x", "https://github.com:x@evil.example/", "file://github.com/x"):
            self.assertFalse(sa.matches(k, "WebFetch", {"url": url}), url)
        self.assertTrue(sa.matches(k, "WebFetch", {"url": "https://GitHub.com:443/y"}))
        grep = sa.kind("Grep", {"pattern": "x"}, "/r")
        self.assertEqual(grep["rule"], {"toolName": "Read", "ruleContent": "//r/**"})
        self.assertFalse(sa.matches(grep, "Glob", {"pattern": "/etc/*"}, "/r"))
        self.assertFalse(sa.matches(grep, "Glob", {"pattern": "../x/*"}, "/r"))
        self.assertTrue(sa.matches(grep, "Glob", {"pattern": "**/*.py"}, "/r"))
        home = str(Path.home())
        for f in (home + "/notes.txt", home + "/.config/x/y.conf", "/tmp/x", "/srv/p/.git/config", "/a.txt"):
            self.assertIsNone(sa.kind("Edit", {"file_path": f}), f)
        with tempfile.TemporaryDirectory(dir="/var/tmp" if Path("/var/tmp").is_dir() else None) as d:
            real = Path(d).resolve()
            (real / "in").mkdir()
            (real / "out").mkdir()
            (real / "in" / "link").symlink_to(real / "out")
            k = sa.kind("Edit", {"file_path": str(real / "in/a.py")})
            if k:                                   # /var/tmp itself is no folder to allow; one inside it is
                self.assertFalse(sa.matches(k, "Edit", {"file_path": str(real / "in/link/b.py")}))

    def test_kept(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "s.allowed.json"
            self.assertEqual(sa.kept(path), [])
            k = sa.kind("Bash", {"command": "touch /tmp/a"})
            sa.keep(path, k)
            sa.keep(path, k)
            self.assertEqual(len(sa.kept(path)), 1)
            self.assertTrue(sa.allowed(path, "Bash", {"command": "touch /tmp/b"}))
            self.assertIsNone(sa.allowed(path, "Bash", {"command": "rm /tmp/b"}))
            path.write_text("{not json")
            self.assertEqual(sa.kept(path), [])


class Answer(unittest.TestCase):
    """The card, its answer and the next calls, through permit.py and `tasks permit`"""
    setUp, tearDown, tasks, fake_claude, calls, until, project = (getattr(permit_test.CardGoes, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until", "project"))
    start, close, rpc, ask, card = (getattr(permit_test.CardGoes, n) for n in ("start", "close", "rpc", "ask", "card"))

    def reply(self, mid):
        r = json.loads(self.mcp.stdout.readline())
        self.assertEqual(r["id"], mid)
        return json.loads(r["result"]["content"][0]["text"])

    def test_same_kind_without_a_card(self):
        self.start()
        first = {"command": "~/.local/bin/tasks done 1"}
        self.ask(2, "Bash", first)
        shown = self.until(self.card)
        self.assertEqual(shown["session"], "Bash: ~/.local/bin/tasks done …")       # the card says what it allows
        out = self.tasks("permit", "--json", f"--request={shown['id']}", "1", "session")
        self.assertEqual(out["allowed"], "session")
        got = self.reply(2)
        self.assertEqual(got, {"behavior": "allow", "updatedInput": first, "updatedPermissions": [
            {"type": "addRules", "rules": [{"toolName": "Bash", "ruleContent": "~/.local/bin/tasks done:*"}],
             "behavior": "allow", "destination": "session"}]})
        # The same command again, and another of its kind: allowed at once, no card
        for mid, c in ((3, first["command"]), (4, "~/.local/bin/tasks done 7")):
            self.ask(mid, "Bash", {"command": c})
            self.assertEqual(self.reply(mid), {"behavior": "allow", "updatedInput": {"command": c}})
            self.assertIsNone(self.card())
        # Another kind still asks
        self.ask(5, "Bash", {"command": "rm -rf /tmp/x"})
        self.assertEqual(self.until(self.card)["tool"], "Bash")
        self.tasks("permit", "1", "deny")
        self.assertEqual(self.reply(5)["behavior"], "deny")

    def test_a_later_turn_too(self):
        """A new permit.py (the next turn's process) reads the session's kinds"""
        self.start()
        self.ask(2, "Bash", {"command": "touch /tmp/a"})
        self.until(self.card)
        self.tasks("permit", "1", "session")
        self.assertIn("updatedPermissions", self.reply(2))
        # The next turn's server, as Claude Code starts it; the turn's process (the fake's) still runs
        self.mcp.kill()
        self.mcp.wait(timeout=10)
        self.mcp.stdin.close()
        self.mcp.stdout.close()
        env = {**self.env, "NIGHTDRIVE_RUNS": str(self.runs)}
        self.mcp = subprocess.Popen([sys.executable, str(HERE / "permit.py"), self.sid], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, text=True, env=env)
        self.rpc(1, "initialize", {})
        self.mcp.stdout.readline()
        self.ask(3, "Bash", {"command": "touch /tmp/b"})
        self.assertEqual(self.reply(3)["behavior"], "allow")
        self.assertIsNone(self.card())

    def test_plain_allow_keeps_nothing(self):
        self.start()
        self.ask(2, "Bash", {"command": "touch /tmp/a"})
        self.until(self.card)
        self.tasks("permit", "1", "allow")
        self.assertNotIn("updatedPermissions", self.reply(2))
        self.ask(3, "Bash", {"command": "touch /tmp/a"})
        self.until(self.card)                        # asks again

    def test_a_question_has_none(self):
        self.start()
        self.ask(2, "AskUserQuestion", {"questions": [{"question": "Which?", "options": [{"label": "A"}]}]})
        shown = self.until(self.card)
        self.assertNotIn("session", shown)
        self.assertIn("asks a question", self.tasks("permit", "1", "session", ok=False).stderr)


if __name__ == "__main__":
    unittest.main()
