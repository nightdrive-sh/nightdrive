#!/usr/bin/env python3
"""Another app's own conversation (#4117, chat.py): run with `.github/ci/check.py --test plugins/tasks/lib/chat_test.py`.
A KEY of the app's own names it; its first line starts a session in the folder given, named as given, with the app's
rules as the system prompt; later lines resume it there; it stays out of the sessions bar; new ends it, and the next
line starts another. Claude Code is work_test.py's fake."""

import json
import os
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import chat  # noqa: E402
import handoff_test  # noqa: E402
import work_test  # noqa: E402

KEY = "story:4f1c"


class Chat(unittest.TestCase):
    setUp, tearDown, tasks, fake_claude, calls, until = (getattr(work_test.Work, n) for n in (
        "setUp", "tearDown", "tasks", "fake_claude", "calls", "until"))
    fakes, ended, events = (getattr(handoff_test.Handoff, n) for n in ("fakes", "ended", "events"))

    def story(self, name="Cold Start"):
        folder = self.home / "Stories" / name
        folder.mkdir(parents=True)
        return folder

    def say(self, *text, folder=None, name="Cold Start · Story", system="You help write {name}."):
        return self.tasks("chat", "--json", "--dir", str(folder or self.home), "--name", name, "--system", system,
                          "say", KEY, *text)

    def test_what_it_may_not_run(self):
        """An app's rules deny tools on every turn, auto mode or not, and its tools know whose conversation it is (#4789)"""
        log = self.fakes()
        rule = "Bash(nightforge print:*)"
        sid = self.tasks("chat", "--json", "--dir", str(self.home), "--deny", rule, "--deny", "Bash(nightforge stop:*)",
                         "say", KEY, "Print it")["session"]
        first = self.calls(log, 1)[0]
        a = first["argv"]
        self.assertEqual(a[a.index("--permission-mode") + 1], "auto")
        denied = a[a.index("--disallowedTools") + 1:a.index("--disable-slash-commands")]
        self.assertIn(rule, denied)
        self.assertIn("Bash(nightforge stop:*)", denied)
        self.assertEqual(first["chat"], KEY)
        self.ended(sid, 1)
        self.tasks("chat", "--json", "--dir", str(self.home), "--deny", rule, "say", KEY, "Again")
        self.assertIn(rule, self.calls(log, 2)[1]["argv"])         # a resumed turn too

    def test_held_to_its_folder(self):
        """--sandbox: its commands in Claude Code's sandbox, which they can't leave, the folder's own settings not read, and
        an edit outside it asked, not auto mode's; without it none of that (#4901)"""
        log = self.fakes()
        sid = self.tasks("chat", "--json", "--dir", str(self.home), "--sandbox", "say", KEY, "Make it")["session"]
        a = self.calls(log, 1)[0]["argv"]
        settings = json.loads(a[a.index("--settings") + 1])["sandbox"]
        self.assertEqual({k: settings[k] for k in ("enabled", "failIfUnavailable", "allowUnsandboxedCommands")},
                         {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False})
        self.assertEqual(settings["network"]["allowedDomains"], [])
        self.assertEqual(a[a.index("--setting-sources") + 1], "user")
        self.assertEqual(a[a.index("--permission-mode") + 1], "acceptEdits")
        self.assertIn("--strict-mcp-config", a)                               # Tasks' own server alone
        denied = a[a.index("--disallowedTools") + 1:]
        self.assertIn("SendMessage", denied)
        self.ended(sid, 1)
        self.tasks("chat", "--json", "--dir", str(self.home), "--sandbox", "say", KEY, "Again")
        self.assertIn("--settings", self.calls(log, 2)[1]["argv"])           # a resumed turn too
        self.ended(sid, 2)
        self.tasks("chat", "--json", "--dir", str(self.home), "say", "story:other", "Hi")
        a = self.calls(log, 3)[2]["argv"]
        self.assertNotIn("--settings", a)
        self.assertNotIn("--strict-mcp-config", a)
        self.assertNotIn("SendMessage", a)
        # A hold written before there was a sandbox wants what one without it does: not let go with its commands
        import turn
        self.assertNotIn("sandbox", turn.started_as({"mode": "do", "deny": []}))
        self.assertTrue(turn.started_as({"mode": "do", "sandbox": True})["sandbox"])
        self.assertEqual(a[a.index("--permission-mode") + 1], "auto")

    def test_its_own_work_unasked(self):
        """--allow: rules it runs unasked, which the sandbox alone would still ask (a sed -i, a compound command), on
        every turn; refused without --sandbox, where a rule's command could write anywhere (#5529)"""
        log = self.fakes()
        rules = ["Bash(nightforge design:*)", "Bash(sed:*)"]
        chat = ("chat", "--json", "--dir", str(self.home), "--sandbox", "--allow", rules[0], "--allow", rules[1])
        sid = self.tasks(*chat, "say", KEY, "Make it")["session"]
        a = self.calls(log, 1)[0]["argv"]
        self.assertEqual(a[a.index("--allowedTools") + 1:a.index("--allowedTools") + 3], rules)
        self.assertEqual(a[a.index("--permission-mode") + 1], "acceptEdits")
        self.ended(sid, 1)
        self.tasks(*chat, "say", KEY, "Again")
        self.assertIn("Bash(sed:*)", self.calls(log, 2)[1]["argv"])           # a resumed turn too
        import turn
        self.assertEqual(turn.started_as({"mode": "do", "sandbox": True, "allow": rules})["allow"], sorted(rules))
        self.assertNotIn("allow", turn.started_as({"mode": "do", "sandbox": True}))
        out = self.tasks("chat", "--dir", str(self.home), "--allow", rules[1], "say", "story:other", "Hi", ok=False)
        self.assertIn("--allow goes with --sandbox", out.stderr)
        self.assertEqual(len(self.calls(log, 2)), 2)                         # no turn for it

    def test_a_few_tools_alone(self):
        """--only-tools: of Claude Code's own tools the question alone, of MCP servers Nightdrive's with the tools named, on
        every turn, whatever the prompt asks for (#5070)"""
        log = self.fakes()
        conf = self.home / ".claude"
        conf.mkdir(exist_ok=True)
        (conf / "settings.json").write_text('{"model": "opus", "hooks": {}}')
        chat = ("chat", "--json", "--dir", str(self.home), "--only-tools", "home_layout,home_layout_set", "say", "home:pages")
        sid = self.tasks(*chat, "/code-review the workflow")["session"]      # would turn the extras on elsewhere
        self.ended(sid, 1)
        self.tasks(*chat, "Again")
        for call in self.calls(log, 2):
            a = call["argv"]
            self.assertEqual(a[a.index("--tools") + 1:a.index("--allowedTools")], ["AskUserQuestion"])
            self.assertEqual(a[a.index("--allowedTools") + 1:a.index("--model")],
                             ["mcp__nightdrive__home_layout", "mcp__nightdrive__home_layout_set",
                              "mcp__nightdrive__access_request"])
            for flag in ("--restricted", "--strict-mcp-config", "--disable-slash-commands"):
                self.assertIn(flag, a)
            self.assertEqual(a[a.index("--permission-mode") + 1], "default")
            self.assertEqual(a[a.index("--model") + 1], "opus")             # --restricted leaves the settings out
            self.assertEqual(sorted(call["mcp"]["mcpServers"]), ["nightdrive", "tasks"])
            self.assertEqual(call["mcp"]["mcpServers"]["nightdrive"]["env"], {"NIGHTDRIVE_MCP_ONLY": "home_layout,home_layout_set",
                             "NIGHTDRIVE_CHAT": "home:pages"})
        for wrong in ("", ",", "home_layout,*", "Bash(ls)"):
            self.assertIn("names of Nightdrive's tools", self.tasks("chat", "--dir", str(self.home), "--only-tools", wrong,
                                                                     "say", "home:other", "Hi", ok=False).stderr)
        import turn
        self.assertNotIn("only", turn.started_as({"mode": "do"}))
        self.assertNotEqual(turn.started_as({"mode": "do", "only": ["a"]}), turn.started_as({"mode": "do", "only": ["b"]}))

    def test_none_until_written(self):
        shown = self.tasks("chat", "--json", "show", KEY)
        self.assertEqual((shown["session"], shown["thread"], shown["running"]), ("", [], False))
        self.assertIn("no session", self.tasks("chat", "stop", KEY, ok=False).stderr)
        # A folder that isn't there: it says so, and no session is kept for it
        self.assertIn("isn't a folder", self.tasks("chat", "--dir", str(self.home / "gone"), "say", KEY, "Hi",
                                                    ok=False).stderr)
        self.assertEqual(self.tasks("chat", "--json", "show", KEY)["session"], "")

    def test_turns_in_its_folder(self):
        folder = self.story()
        log = self.fakes()
        out = self.say("Who", "is", "Jack?", folder=folder)
        self.assertFalse(out["resumed"])
        first = self.calls(log, 1)[0]
        a = first["argv"]
        self.assertEqual((first["cwd"], first["task"], first["pm"]), (str(folder), None, None))
        self.assertEqual(a[a.index("-n") + 1], "Cold Start · Story")
        self.assertEqual(a[a.index("--append-system-prompt") + 1], "You help write {name}.\n\n" + chat.CARD_RULE)
        self.assertEqual(first["compact"], "200k")            # a long conversation, compacted as a PM's
        self.assertEqual(a[-1], "Who is Jack?")
        sid = out["session"]
        self.ended(sid, 1)
        shown = self.tasks("chat", "--json", "show", KEY)
        self.assertEqual((shown["session"], shown["name"], shown["last"], shown["running"]),
                         (sid, "Cold Start · Story", "ok", False))
        self.assertEqual([l["role"] for l in shown["thread"]], ["assistant"])
        # The next line resumes it in the folder it began in, whatever folder is given now
        self.assertFalse(self.say("And Darlene?", folder=self.home)["queued"])
        second = self.calls(log, 2)[1]
        a = second["argv"]
        self.assertEqual((a[a.index("--resume") + 1], a[-1], second["cwd"]), (sid, "And Darlene?", str(folder)))
        self.ended(sid, 2)
        # Not a task's or a PM's: the sessions bar leaves it to its app's window
        self.assertEqual(self.tasks("runs", "--sessions", "--json"), [])

    def test_changed_rules_reach_a_resumed_turn(self):
        """Claude Code sends a conversation's first system prompt again on a resume unless told not to (#5078)"""
        log = self.fakes()
        for n, rules in enumerate(("Size 10 mm.", "Size 20 mm."), 1):
            sid = self.say("Draw it", system=rules)["session"]
            a = self.calls(log, n)[n - 1]["argv"]
            self.assertEqual("--resume" in a, n == 2)
            self.assertEqual(a[a.index("--append-system-prompt") + 1], rules + "\n\n" + chat.CARD_RULE)
            self.assertEqual(a[a.index("--system-prompt-snapshot") + 1], "off")
            self.ended(sid, n)
        # Nothing to keep fresh without rules: Claude Code's own way
        self.tasks("chat", "--json", "--dir", str(self.home), "say", "story:other", "Hi")
        self.assertNotIn("--system-prompt-snapshot", self.calls(log, 3)[2]["argv"])

    def test_card_rule_only_with_a_shell(self):
        """Bash's description is the permission card's title, in the user's language (#5530): said after an app's rules,
        not to a conversation without a shell or one given no rules"""
        self.assertEqual(chat.ruled("Rules.", ()), "Rules.\n\n" + chat.CARD_RULE)
        self.assertEqual(chat.ruled("Rules.", ("home_layout",)), "Rules.")
        self.assertEqual(chat.ruled("", ()), "")

    def test_claude_code_without_the_flag(self):
        """An older one ends on a flag it doesn't know: it runs without, its rules still given (#5078)"""
        self.env["FAKE_OLD"] = "1"
        log = self.fakes()
        sid = self.say("Draw it")["session"]
        a = self.calls(log, 1)[0]["argv"]
        self.assertIn("--append-system-prompt", a)
        self.assertNotIn("--system-prompt-snapshot", a)
        self.ended(sid, 1)
        self.assertEqual(self.tasks("chat", "--json", "show", KEY)["last"], "ok")

    def test_list_by_its_beginning(self):
        """The conversations whose key begins so, with whether each runs: an app whose record of its key is in a folder
        the conversation may write finds every one of the folder's (#4901)"""
        folder = self.story()
        self.fakes()
        work_test.turns_end(self.home, 0)
        self.tasks("chat", "--json", "--dir", str(folder), "say", "forge:/t/clip#a", "Hi")
        self.tasks("chat", "--json", "--dir", str(folder), "say", "forge:/t/box", "Hi")
        self.until(lambda: self.tasks("chat", "--json", "show", "forge:/t/clip#a")["running"])
        listed = self.tasks("chat", "--json", "list", "forge:/t/clip")["chats"]
        self.assertEqual([(c["key"], c["running"]) for c in listed], [("forge:/t/clip#a", True)])
        self.assertEqual(self.tasks("chat", "--json", "list", "story:")["chats"], [])
        self.assertIn("forge:/t/box", self.tasks("chat", "list", "forge:"))

    def test_queued_while_it_runs_and_stop(self):
        folder = self.story()
        self.fakes()
        work_test.turns_end(self.home, 0)
        self.env["NIGHTDRIVE_TASKS_QUEUE_ONLY"] = "1"   # the queue itself (#4308: what a running turn can't take)
        sid = self.say("Draft the first talk", folder=folder)["session"]
        self.until(lambda: self.tasks("chat", "--json", "show", KEY)["running"])
        out = self.say("Shorter, please", folder=folder)
        self.assertTrue(out["queued"])
        changed = self.tasks("chat", "--json", "--replace", "Shorter, please", "say", KEY, "Much shorter")
        self.assertTrue(changed["replaced"])
        shown = self.tasks("chat", "--json", "show", KEY)
        self.assertEqual([(l["text"], l["pending"]) for l in shown["thread"] if l.get("pending") == "queued"],
                         [("Much shorter", "queued")])
        self.assertTrue(self.tasks("chat", "--json", "stop", KEY)["stopped"])
        self.until(lambda: not self.tasks("chat", "--json", "show", KEY)["running"])
        self.assertEqual(self.tasks("chat", "--json", "show", KEY)["session"], sid)

    def test_new_session(self):
        folder = self.story()
        log = self.fakes()
        sid = self.say("Hi", folder=folder)["session"]
        self.ended(sid, 1)
        out = self.tasks("chat", "--json", "new", KEY)
        self.assertEqual(out["session"], sid)
        shown = self.tasks("chat", "--json", "show", KEY)
        self.assertEqual((shown["session"], shown["thread"], shown["earlier"]), ("", [], 1))
        again = self.say("Hello again", folder=folder)
        self.assertNotEqual(again["session"], sid)
        self.assertIn("--session-id", self.calls(log, 2)[1]["argv"])
        # Another key is another conversation
        other = self.tasks("chat", "--json", "show", "story:other")
        self.assertEqual(other["session"], "")

    def test_what_the_app_added(self):
        """The app's things added in it (#5469): a card at the end of what was said by then, by the app's refs, apart
        from the tasks' card; none before a session, and a ref without its title is refused"""
        self.assertIn("no session", self.tasks("chat", "added", KEY, "p1", "Hook", ok=False).stderr)
        sid = self.say("Hi", folder=self.story())["session"]
        self.ended(sid, 1)
        # Its transcript as Claude Code leaves it, stamped: the card's place is found by the time
        said = self.home / ".claude/projects/-chat" / f"{sid}.jsonl"
        said.parent.mkdir(parents=True, exist_ok=True)
        at = time.time()
        with open(said, "w", encoding="utf-8") as f:
            for n, (role, content) in enumerate([("user", "Hi"), ("assistant", [{"type": "text", "text": "Proposed."}])]):
                stamp = datetime.fromtimestamp(at - 60 + n, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
                f.write(json.dumps({"type": role, "timestamp": stamp, "message": {"role": role, "content": content}}) + "\n")
        out = self.tasks("chat", "--json", "added", KEY, "--", "p1", "Pipe hook", "p2", "Lid")
        self.assertEqual((out["session"], out["added"]), (sid, 2))
        self.assertIn("a ref and a title", self.tasks("chat", "added", KEY, "p3", ok=False).stderr)
        thread = self.tasks("chat", "--json", "show", KEY)["thread"]
        self.assertEqual([(l["role"], l["kind"]) for l in thread], [("user", "text"), ("assistant", "text"), ("assistant", "added")])
        self.assertEqual(thread[-1]["from"], {"kind": "items", "items": [{"ref": "p1", "title": "Pipe hook"},
                                                                         {"ref": "p2", "title": "Lid"}]})
        self.assertEqual(thread[-1]["text"], "Added 2: Pipe hook, Lid")
        self.assertTrue(self.tasks("chat", "show", KEY).rstrip().endswith("[Added 2: Pipe hook, Lid]"))
        # A name that isn't UTF-8 (a file Files moved, #5471) is kept, and so is what comes after it
        odd = os.fsdecode(b"/x/caf\xe9")
        self.assertEqual(self.tasks("chat", "--json", "added", KEY, "--", odd, "cafe", "p4", "After")["added"], 2)
        items = self.tasks("chat", "--json", "show", KEY)["thread"][-1]["from"]["items"]
        self.assertEqual([i["ref"] for i in items][-2:], [odd, "p4"])

    def test_a_card_never_fails_its_app(self):
        """claude_chat.added is only a card: a NUL in a title (argv can't hold one) is False, never an error that would
        tell the user an accept failed that was made (#5471)"""
        sys.path.append(str(HERE.parents[2] / "config" / "quickshell" / "kit"))
        import claude_chat
        os.environ["NIGHTDRIVE_CLAUDE"] = sys.executable
        try:
            self.assertFalse(claude_chat.added(KEY, [("p1", "Hook\0")]))
        finally:
            del os.environ["NIGHTDRIVE_CLAUDE"]

    def test_answer_names_its_ask(self):
        """The card's Allow names the ask it showed (#4705): with no turn waiting it is refused, and the option goes
        through to runs.answer, which refuses another ask's (permit_test)"""
        self.say("Hi", folder=self.story())
        err = self.tasks("chat", "--json", "--request", "abc", "permit", KEY, "allow", ok=False).stderr
        self.assertIn("isn't asking", err)
        import chat
        from unittest import mock
        with mock.patch.object(chat, "own", return_value="sid"), \
                mock.patch.object(chat.runs, "answer", return_value={"tool": "Bash"}) as answer:
            chat.permit(KEY, True, request="abc")
        seen = [c.args for c in answer.call_args_list]
        self.assertEqual(seen, [("sid", True, (), "", "abc")])


if __name__ == "__main__":
    unittest.main()
