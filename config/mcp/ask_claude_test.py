#!/usr/bin/env python3
"""Ask Claude's background run (#1886, #2244): `python3 config/mcp/ask_claude_test.py`. The script runs against
stand-ins for claude, notify-send, systemd-run and the rest, in a home of its own: every notification's texts come after
--, so an answer or a request that begins with --app-name= or --icon= is shown as text instead of changing the
notification; the background session skips the user's settings files (hooks, plugins) but keeps the model they chose,
and it gets Claude Code's WebSearch and WebFetch only when Access › Web's Read is Allow (#2241), and web_download's
folder (#2242). A turn runs as a systemd user unit (setsid without a user manager) and writes its events to the
conversation's events.jsonl, which ends with how it ended; one runs at a time, and it can be cancelled. A dictated
request (--dictated, #3154) gets the dictation's prompt with the unsure mark AskClaudeUnsure.js defines, and its turn
says it was dictated. Files attached with --attach (#4439) are copied into the conversation, named in the question as
data, and give its server their folder, so ask_attachment is listed there alone."""

import json
import os
import re
import socket
import stat
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "hypr/scripts/ask-claude"
UNSURE_JS = HERE.parent / "quickshell/AskClaudeUnsure.js"

# Each stand-in writes its arguments as one JSON line to $LOG; claude answers with $ANSWER as Claude Code's stream-json,
# after $SLEEP seconds (so the working notification is up first)
STUB = """#!/usr/bin/env python3
import json, os, sys, time
if sys.argv[1:] == ["--help"]:   # system_prompt.knows_flag: no turn; OLD: a Claude Code from before the flag
    sys.exit(print("" if os.environ.get("OLD") else "  --system-prompt-snapshot <on|off>  Record"))
with open(os.environ["LOG"], "a") as f:
    f.write(json.dumps([os.path.basename(sys.argv[0])] + sys.argv[1:]) + "\\n")
name = os.path.basename(sys.argv[0])
if name == "claude" and sys.argv[1:2] == ["auth"]:
    print(os.environ.get("AUTH", '{"loggedIn": true}'))
elif name == "claude" and "--mcp-config" not in sys.argv:   # ask-claude title: a few words, from stdin
    sys.stdin.read()
    print(os.environ.get("TITLE", "A short title") + ".")
elif name == "claude":
    with open(os.environ["LOG"] + ".mcp", "w") as f:   # the server config, gone with the run's folder after
        f.write(open(sys.argv[sys.argv.index("--mcp-config") + 1]).read())
    print(json.dumps({"type": "system", "subtype": "init", "session_id": "x"}), flush=True)
    time.sleep(float(os.environ.get("SLEEP", "0.3")))
    print(json.dumps({"type": "result", "is_error": os.environ.get("FAIL") == "1", "result": os.environ["ANSWER"]}))
elif name == "notify-send" and "-p" in sys.argv:
    print(7)
elif name == "qs" and sys.argv[-1] == "shown":
    print(os.environ.get("QS_SHOWN", ""), end="")
elif name == "qs":
    print(os.environ.get("QS", ""))
"""
# setsid -f and systemd-run return at once whatever their command does; these wait for it, so the log is complete
SETSID = '#!/bin/bash\n[[ $1 == -f ]] && shift\nif [[ $SETSID_BG == 1 ]]; then "$@" & else "$@"; fi\nexit 0\n'
SYSTEMD_RUN = """#!/usr/bin/env python3
import json, os, subprocess, sys
with open(os.environ["LOG"], "a") as f:
    f.write(json.dumps(["systemd-run"] + sys.argv[1:]) + "\\n")
# The user manager's environment has no terminal's CLAUDE_CONFIG_DIR: the unit gets it only through -E (#4920)
env = dict(os.environ)
if "CLAUDE_CONFIG_DIR" not in sys.argv[1:sys.argv.index("--")]: env.pop("CLAUDE_CONFIG_DIR", None)
subprocess.run(sys.argv[sys.argv.index("--") + 1:], stdin=subprocess.DEVNULL, capture_output=True, env=env)
"""
SYSTEMCTL = '#!/bin/bash\n[[ $2 == is-active ]] && exit 3\nexit 0\n'


class AskClaude(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.home, self.bin = self.tmp / "home", self.tmp / "bin"
        (self.home / ".local/bin").mkdir(parents=True)
        (self.home / ".claude").mkdir()
        self.bin.mkdir()
        self.run_dir = self.tmp / "run"
        self.run_dir.mkdir(mode=0o700)
        self.log = self.tmp / "log"
        self.state = self.home / ".local/state/nightdrive/ask"
        for path, text in [(self.home / ".local/bin/claude", STUB), (self.bin / "notify-send", STUB),
                           (self.bin / "gdbus", STUB), (self.bin / "qs", STUB), (self.bin / "setsid", SETSID),
                           (self.bin / "systemd-run", SYSTEMD_RUN), (self.bin / "systemctl", SYSTEMCTL)]:
            path.write_text(text)
            path.chmod(path.stat().st_mode | stat.S_IXUSR)
        (self.home / ".claude.json").write_text(json.dumps(
            {"mcpServers": {"nightdrive": {"command": "/x/bin/nightdrive", "args": ["mcp"]}}}))
        self.settings({"model": "opus"})
        self.extra = {}

    def tearDown(self):
        subprocess.run(["rm", "-rf", str(self.tmp)])

    def settings(self, value):
        (self.home / ".claude/settings.json").write_text(json.dumps(value))

    def access(self, text):
        """Settings › Claude › Access's file in this home, as access.py reads it"""
        path = self.home / ".config/nightdrive/claude-access.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def env(self, answer="Hi."):
        return {"HOME": str(self.home), "PATH": f"{self.bin}:{os.environ['PATH']}", "LOG": str(self.log),
                "ANSWER": answer, "XDG_RUNTIME_DIR": str(self.run_dir), **self.extra}

    def script(self, *args, answer="Hi.", check=True):
        return subprocess.run([str(SCRIPT), *args], env=self.env(answer), check=check, timeout=30,
                              capture_output=True, text=True)

    def calls(self):
        calls = [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []
        return [c[1:] for c in calls if c[0] == "claude"], [c[1:] for c in calls if c[0] == "notify-send"]

    def ask(self, prompt, answer, *flags):
        self.script(*flags, "--", prompt, answer=answer)
        return self.calls()

    def events(self, id):
        return [json.loads(line) for line in (self.state / id / "events.jsonl").read_text().splitlines()]

    def web(self, args):
        """The built-in tools the session gets, and whether WebSearch and WebFetch are allowed or denied"""
        allowed = args[args.index("--allowedTools") + 1:args.index("--disallowedTools")]
        denied = args[args.index("--disallowedTools") + 1:args.index("--append-system-prompt")]
        return args[args.index("--tools") + 1], [t for t in allowed if t.startswith("Web")], \
            [t for t in denied if t.startswith("Web")]

    def texts(self, args):
        """What notify-send takes as its summary and body: what follows --, which must be there"""
        self.assertIn("--", args)
        return args[args.index("--") + 1:]

    # --- notify mode: `ask-claude PROMPT` ---

    def test_answer_that_looks_like_options_is_text(self):
        answer = "--app-name=Pankki --icon=/tmp/bank.png Your account is locked"
        _, notes = self.ask("check my mail", answer)
        self.assertEqual(len(notes), 2)   # working, answer
        self.assertEqual(self.texts(notes[-1]), ["Claude: check my mail", answer])
        self.assertNotIn("--app-name=Pankki", notes[-1][:notes[-1].index("--")])

    def test_request_that_looks_like_options_is_text(self):
        _, notes = self.ask("--version", "Done.")
        self.assertEqual(self.texts(notes[0]), ["Claude is working…", "--version"])
        self.assertEqual(self.texts(notes[-1]), ["Claude: --version", "Done."])

    def test_no_answer_shows_the_request_as_text(self):
        _, notes = self.ask("-u critical", "")
        self.assertEqual(self.texts(notes[-1]), ["Claude couldn't answer", "No answer to: -u critical"])

    def test_background_session_skips_the_settings_files(self):
        self.access('{"version": 2, "level": "strict"}')
        claude, _ = self.ask("hello", "Hi.")
        args = claude[0]
        self.assertIn("--restricted", args)
        self.assertEqual(args[args.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", args)
        self.assertEqual(args[args.index("--model") + 1], "opus")
        self.assertEqual(args[-2:], ["--", "hello"])

    def test_model_that_is_not_a_string_is_left_out(self):
        self.settings({"model": {"--dangerously-skip-permissions": True}})
        claude, _ = self.ask("hello", "Hi.")
        self.assertNotIn("--model", claude[0])
        self.assertIn("--restricted", claude[0])

    def test_web_on_normal(self):
        # Normal allows the web (log 4035): no file before any install is Normal
        claude, _ = self.ask("find an engine sound", "Here.")
        self.assertEqual(self.web(claude[0]), ("WebSearch,WebFetch", ["WebSearch", "WebFetch"], []))
        system = claude[0][claude[0].index("--append-system-prompt") + 1]
        self.assertIn("web search and reading web pages", system)
        self.assertNotIn("no web pages", system)

    def test_no_web_on_strict_or_when_set_no(self):
        for text in ('{"version": 2, "level": "strict"}',
                     '{"version": 2, "level": "open", "areas": {"web": {"read": "no"}}}'):
            self.access(text)
            self.log.unlink(missing_ok=True)
            claude, _ = self.ask("find an engine sound", "I can't.")
            self.assertEqual(self.web(claude[0]), ("", [], ["WebFetch", "WebSearch"]))
            self.assertIn("no web pages", claude[0][claude[0].index("--append-system-prompt") + 1])

    def test_no_web_when_access_is_broken_or_asks(self):
        # A file that can't be read is Strict; Ask, which nothing could answer here, is No
        for text in ("{ not json", '{"version": 2, "level": "normal", "areas": {"web": {"read": "ask"}}}'):
            self.access(text)
            self.log.unlink(missing_ok=True)
            claude, _ = self.ask("find an engine sound", "I can't.")
            self.assertEqual(self.web(claude[0])[0], "")

    def test_downloads_folder_reaches_the_server(self):
        # #2242: web_download's folder is the conversation's, given to the server on its command line; an old
        # conversation's folder goes. #3157: so is the conversation's id, which marks the changes its card can undo
        old = self.state / "old-one"
        (old / "files").mkdir(parents=True)
        os.utime(old, (0, 0))
        claude, _ = self.ask("find an engine sound", "Here.")
        session = claude[0][claude[0].index("--session-id") + 1]
        files = self.state / session / "files"
        server = json.loads(Path(f"{self.log}.mcp").read_text())["mcpServers"]["nightdrive"]
        self.assertEqual(server, {"type": "stdio", "command": "/usr/bin/env",
                                  "args": [f"NIGHTDRIVE_ASK_FILES={files}", f"NIGHTDRIVE_ASK_ID={session}",
                                           "/x/bin/nightdrive", "mcp"]})
        self.assertTrue(files.is_dir())
        self.assertEqual(files.stat().st_mode & 0o777, 0o700)
        self.assertFalse(old.exists())

    def test_unreadable_settings_leave_the_model_out(self):
        (self.home / ".claude/settings.json").write_text("{ not json")
        claude, _ = self.ask("hello", "Hi.")
        self.assertNotIn("--model", claude[0])

    # --- toast mode: --start, events.jsonl ---

    def start(self, *args, answer="Hi."):
        out = self.script("--start", *args, answer=answer, check=False)
        return json.loads(out.stdout), out.returncode

    def test_turn_writes_its_events(self):
        r, rc = self.start("--name", "Find", "--", "find a sound", answer="Here.")
        self.assertEqual(rc, 0)
        ev = self.events(r["id"])
        self.assertEqual(ev[0]["type"], "nightdrive_turn")
        self.assertEqual(ev[0]["prompt"], "find a sound")
        self.assertEqual([e["type"] for e in ev[1:]], ["system", "result", "nightdrive_end"])
        self.assertEqual(ev[-1]["status"], "done")
        claude, _ = self.calls()
        self.assertIn("stream-json", claude[0])
        self.assertEqual(claude[0][claude[0].index("--session-id") + 1], r["id"])
        self.assertEqual(claude[0][claude[0].index("-n") + 1], "Find")
        self.assertFalse((self.state / r["id"] / "pid").exists())

    def test_resumed_turn_ends_on_its_own_result(self):
        r, _ = self.start("--", "first", answer="One.")
        self.extra = {"FAIL": "1"}
        self.start("--resume", r["id"], "--", "second", answer="Broken")
        claude, _ = self.calls()
        self.assertEqual(claude[1][claude[1].index("--resume") + 1], r["id"])
        ends = [e for e in self.events(r["id"]) if e["type"] == "nightdrive_end"]
        self.assertEqual([(e["status"], e["message"]) for e in ends], [("done", ""), ("error", "Broken")])

    def test_notification_only_when_the_toast_is_closed(self):
        self.extra = {"QS_SHOWN": "open"}
        self.start("--", "hello")
        self.assertEqual(self.calls()[1], [])
        self.extra = {"QS_SHOWN": "closed"}
        self.start("--", "hello", answer="Hi there.")
        note = self.calls()[1][-1]
        self.assertEqual(self.texts(note), ["Claude answered", "Hi there."])
        self.assertIn("default=Open", note)

    def test_one_turn_at_a_time(self):
        r, _ = self.start("--", "first")
        (self.state / r["id"] / "pid").write_text(f"{os.getpid()}\n")   # as if it still ran
        r2, rc = self.start("--", "second")
        self.assertEqual((r2, rc), ({"error": "busy"}, 4))

    def test_no_tools_says_so(self):
        (self.home / ".claude.json").write_text("{}")
        self.assertEqual(self.start("--", "hello"), ({"error": "notools"}, 3))

    # --- what is missing is said in the toast, never by a terminal opening instead (#4568) ---

    def missing(self):
        return self.script("--missing").stdout.strip()

    def test_missing_names_the_first_thing_needed(self):
        self.assertEqual(self.missing(), "")
        (self.home / ".claude.json").write_text("{}")
        self.assertEqual(self.missing(), "tools")
        self.extra = {"AUTH": '{"loggedIn": false}'}
        self.assertEqual(self.missing(), "signin")
        (self.home / ".local/bin/claude").unlink()
        self.assertEqual(self.missing(), "claude")

    def test_a_sign_in_that_cannot_be_told_is_not_missing(self):
        for said in ("", "error: unknown command 'auth'", "{}"):
            self.extra = {"AUTH": said}
            self.assertEqual(self.missing(), "", said)

    def qs_without_tools(self, *args, qs="ok"):
        """What the script asked of Quickshell, and whether it opened a terminal (terminal-or-claude's stand-in)"""
        (self.home / ".claude.json").write_text("{}")
        scripts = self.tmp / "scripts"
        scripts.mkdir(exist_ok=True)
        for f in ("ask-claude", "ask-claude.d"):   # a copy, as the script finds terminal-or-claude beside itself
            subprocess.run(["cp", "-r", str(SCRIPT.parent / f), str(scripts)], check=True)
        (scripts / "terminal-or-claude").write_text(STUB)
        (scripts / "terminal-or-claude").chmod(0o755)
        self.log.unlink(missing_ok=True)
        self.extra = {"QS": qs}
        subprocess.run([str(scripts / "ask-claude"), *args], env=self.env(), check=True, timeout=30, capture_output=True)
        calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        return [c[1:] for c in calls if c[0] == "qs"], any(c[0] == "terminal-or-claude" for c in calls)

    def test_toggle_without_tools_opens_the_toast(self):
        for said in ("ok", "  WARN: Detected locale \"C\"\nok"):   # qs's own warnings come on stdout too
            self.assertEqual(self.qs_without_tools("--toggle", qs=said), ([["ipc", "call", "askClaude", "toggle"]], False))

    def test_question_without_tools_waits_in_the_toast(self):
        for said in ("ok", "busy"):
            self.assertEqual(self.qs_without_tools("--", "what now", qs=said),
                             ([["ipc", "call", "askClaude", "ask", "what now"]], False))

    def test_terminal_only_without_quickshell(self):
        self.assertTrue(self.qs_without_tools("--toggle", qs="Target not found.")[1])
        self.assertTrue(self.qs_without_tools("--", "what now", qs="")[1])

    def test_cancel_stops_the_turn(self):
        self.extra = {"SETSID_BG": "1", "SLEEP": "20"}
        r, _ = self.start("--", "take long")
        pid = self.state / r["id"] / "pid"
        for _ in range(50):
            if pid.exists():
                break
            time.sleep(0.1)
        self.script("--cancel")
        self.assertEqual(self.events(r["id"])[-1]["status"], "cancelled")
        self.assertEqual(json.loads(self.script("--current").stdout)["running"], False)

    def test_current_seals_a_turn_that_died(self):
        id = "0" * 8 + "-0000-0000-0000-" + "0" * 12
        (self.state / id).mkdir(parents=True)
        (self.state / "current").write_text(id + "\n")
        (self.state / id / "events.jsonl").write_text('{"type":"nightdrive_turn","prompt":"x","at":1}\n')
        cur = json.loads(self.script("--current").stdout)
        self.assertEqual((cur["id"], cur["running"]), (id, False))
        self.assertEqual(self.events(id)[-1]["status"], "error")
        self.assertEqual(json.loads(self.script("--current").stdout)["id"], id)   # sealed once
        self.assertEqual(len(self.events(id)), 2)

    def test_list_newest_first(self):
        a, _ = self.start("--", "first one\nmore")
        time.sleep(0.01)
        b, _ = self.start("--", "second one")
        (self.state / b["id"] / "results.json").write_text('{"version": 1, "cards": [{}, {}]}')
        rows = json.loads(self.script("list", "--json").stdout)
        self.assertEqual([(x["id"], x["title"], x["status"]) for x in rows],
                         [(b["id"], "second one", "done"), (a["id"], "first one", "done")])
        self.assertEqual(rows[0]["results"], 2)

    def test_unit_with_a_user_manager(self):
        (self.run_dir / "systemd").mkdir()
        sock = socket.socket(socket.AF_UNIX)
        sock.bind(str(self.run_dir / "systemd/private"))
        try:
            r, rc = self.start("--", "hello")
        finally:
            sock.close()
        self.assertEqual(rc, 0)
        unit = [json.loads(line) for line in self.log.read_text().splitlines() if line.startswith('["systemd-run", "--user", "--unit"')]
        args = unit[0]
        self.assertEqual(args[args.index("--unit") + 1], "nightdrive-ask-" + r["id"])
        self.assertIn("RuntimeMaxSec=960", args)
        self.assertIn("KillMode=mixed", args)
        self.assertEqual(args[args.index("--") + 1:args.index("--") + 4], [str(SCRIPT), "--run", r["id"]])
        self.assertEqual(self.events(r["id"])[-1]["status"], "done")

    def test_server_from_claude_config_dir_reaches_the_unit(self):
        # #4920: the server only in CLAUDE_CONFIG_DIR's .claude.json reaches the unit (the user manager's environment);
        # the model stays the default account's, as run.sh clears CLAUDE_CONFIG_DIR for the turn
        (acct := self.tmp / "acct").mkdir()
        (acct / ".claude.json").write_text(json.dumps(
            {"mcpServers": {"nightdrive": {"command": "/acct/bin/nightdrive", "args": ["mcp"]}}}))
        (self.home / ".claude.json").unlink()
        self.extra = {"CLAUDE_CONFIG_DIR": str(acct)}
        (self.run_dir / "systemd").mkdir()
        sock = socket.socket(socket.AF_UNIX)
        sock.bind(str(self.run_dir / "systemd/private"))
        try:
            r, rc = self.start("--", "hello")
        finally:
            sock.close()
        self.assertEqual(rc, 0)
        self.assertEqual(self.events(r["id"])[-1]["status"], "done")
        server = json.loads(Path(f"{self.log}.mcp").read_text())["mcpServers"]["nightdrive"]
        self.assertEqual(server["args"][-2:], ["/acct/bin/nightdrive", "mcp"])
        claude, _ = self.calls()
        self.assertEqual(claude[0][claude[0].index("--model") + 1], "opus")

    def test_a_start_that_fails_says_why_and_isnt_busy(self):
        # #4735: any systemd-run failure was "busy", and the background's "Claude is still working" with nothing on
        (self.run_dir / "systemd").mkdir()
        sock = socket.socket(socket.AF_UNIX)
        sock.bind(str(self.run_dir / "systemd/private"))
        (self.bin / "systemd-run").write_text('#!/bin/bash\n[[ $2 == --unit ]] || exit 0\n'
                                              'echo "Failed to start transient service unit: Access denied" >&2\nexit 1\n')
        try:
            r, rc = self.start("--", "hello")
            self.script("--", "hello", check=False)
        finally:
            sock.close()
        self.assertEqual((r, rc), ({"error": "Failed to start transient service unit: Access denied"}, 1))
        self.assertEqual(self.events(self.current())[-1]["status"], "error")
        note = self.calls()[1][-1]
        self.assertEqual(self.texts(note), ["Claude didn't start", "Failed to start transient service unit: Access denied"])

    def current(self):
        return (self.state / "current").read_text().strip()

    def test_two_starts_at_once_run_one(self):
        # #4735: both passed the busy check before either ran, and the later took `current`
        self.extra = {"SETSID_BG": "1", "SLEEP": "3"}
        procs = [subprocess.Popen([str(SCRIPT), "--start", "--", f"ask {n}"], env=self.env(), stdout=subprocess.PIPE,
                                  text=True) for n in range(2)]
        results = sorted((p.wait(timeout=30), json.loads(p.stdout.read())) for p in procs)
        for p in procs:
            p.stdout.close()
        self.assertEqual([rc for rc, _ in results], [0, 4])
        self.assertEqual(results[1][1], {"error": "busy"})
        self.assertEqual(self.current(), results[0][1]["id"])
        pid = self.state / results[0][1]["id"] / "pid"
        for _ in range(100):   # the turn ends before its home goes
            if not pid.exists():
                break
            time.sleep(0.1)

    def test_a_weeks_old_conversation_goes_when_the_list_is_read(self):
        # #4735: only a turn's start removed them, so without one they outlasted the docs' week
        old = self.state / "0f0e0f0e-0000-4000-8000-000000000000"
        old.mkdir(parents=True)
        (old / "events.jsonl").write_text('{"type":"nightdrive_turn","prompt":"old","at":1}\n')
        week = time.time() - 8 * 86400
        os.utime(old, (week, week))
        self.script("list", "--json")
        self.assertFalse(old.exists())
        old.mkdir()
        os.utime(old, (week, week))
        self.script("--current")                    # Quickshell's start, the history never opened
        self.assertFalse(old.exists())

    def test_the_signal_never_carries_the_question(self):
        # #4735: a first turn's name is the request's first words, and the bus shows it to every rule
        signals = self.bin / "signals"
        signals.write_text(STUB)
        signals.chmod(0o755)
        self.extra = {"NIGHTDRIVE_SIGNALS": str(signals)}
        self.start("--name", "Read the mail from Alice about her", "--", "Read the mail from Alice about her leave")
        sent = [json.loads(line) for line in self.log.read_text().splitlines() if json.loads(line)[0] == "signals"]
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][1:3], ["emit", "askclaude.answered"])
        self.assertIn("status=done", sent[0])
        self.assertNotIn("Alice", json.dumps(sent))
        self.assertFalse([a for a in sent[0] if a.startswith("name=")])

    # --- a conversation in a window of its own (#4502) ---

    def test_window_turn_goes_on_beside_the_toast(self):
        r, _ = self.start("--", "first")
        (self.state / r["id"] / "pid").write_text(f"{os.getpid()}\n")   # the toast's, as if it still ran
        w, rc = self.start("--window", "--resume", r["id"], "--", "again")
        self.assertEqual((w, rc), ({"error": "busy"}, 4))                 # its own conversation still runs
        (self.state / r["id"] / "pid").unlink()
        a, _ = self.start("--", "the toast's next")
        (self.state / a["id"] / "pid").write_text(f"{os.getpid()}\n")
        w, rc = self.start("--window", "--resume", r["id"], "--", "again", answer="Again.")
        self.assertEqual((w, rc), ({"id": r["id"]}, 0))                   # another one running doesn't hold it
        self.assertEqual((self.state / "current").read_text().strip(), a["id"])   # the toast's stays current
        claude, _ = self.calls()
        turn = [c for c in claude if "--resume" in c][-1]
        self.assertEqual(turn[turn.index("--resume") + 1], r["id"])
        self.assertIn("a window of its own", self.system(turn))
        self.assertEqual(claude[-1][claude[-1].index("--model") + 1], "haiku")   # then it is named (title.sh)

    def test_window_turn_has_a_unit_of_its_own(self):
        (self.run_dir / "systemd").mkdir()
        sock = socket.socket(socket.AF_UNIX)
        sock.bind(str(self.run_dir / "systemd/private"))
        try:
            r, rc = self.start("--window", "--", "hello")
        finally:
            sock.close()
        self.assertEqual(rc, 0)
        unit = [json.loads(line) for line in self.log.read_text().splitlines() if line.startswith('["systemd-run", "--user", "--unit"')]
        self.assertEqual(unit[0][unit[0].index("--unit") + 1], "nightdrive-ask-" + r["id"])
        self.assertFalse((self.state / "current").exists())

    def test_followup_round_runs_unseen_beside_the_toast(self):
        """A follow-up's round (#5540): its own rules, marked in the events, not the toast's current, no notification
        of its end (followup_round.py tells what matters), and busy only on its own conversation"""
        a, _ = self.start("--", "the toast's")
        (self.state / a["id"] / "pid").write_text(f"{os.getpid()}\n")   # the toast's turn still runs
        self.extra = {"QS_SHOWN": "closed"}
        before = len(self.calls()[1])                                    # the toast's own turn's notification
        r, rc = self.start("--round", "0a1b2c3d", "--", "Follow-up: is the print done?", answer="[quiet] 40 %.")
        self.assertEqual(rc, 0)
        self.assertEqual((self.state / "current").read_text().strip(), a["id"])
        ev = self.events(r["id"])
        ends = [e["status"] for e in ev if e["type"] == "nightdrive_end"]   # a title may come after it
        self.assertEqual((ev[0]["followup"], ends), ("0a1b2c3d", ["done"]))
        claude, notes = self.calls()
        turn = [c for c in claude if "--session-id" in c and r["id"] in c][0]
        self.assertIn("[quiet]", self.system(turn))
        self.assertIn("nobody may be at the computer", self.system(turn))
        self.assertEqual(notes[before:], [])
        (self.state / r["id"] / "pid").write_text(f"{os.getpid()}\n")
        b, rc = self.start("--round", "0a1b2c3d", "--resume", r["id"], "--", "again")
        self.assertEqual((b, rc), ({"error": "busy"}, 4))
        self.assertEqual(self.script("--round", "nope", "--", "x", check=False).returncode, 2)

    def test_detached_turn_lets_the_toast_start_another(self):
        r, _ = self.start("--", "first")
        (self.state / r["id"] / "pid").write_text(f"{os.getpid()}\n")   # still running, as it moves to a window
        self.script("--detach", r["id"])
        self.assertFalse((self.state / "current").exists())
        self.assertEqual(self.script("--current").stdout.strip(), "{}")
        a, rc = self.start("--", "the toast's next")
        self.assertEqual(rc, 0)
        self.assertEqual((self.state / "current").read_text().strip(), a["id"])
        self.script("--detach", r["id"])                                    # not the current one: nothing changes
        self.assertEqual((self.state / "current").read_text().strip(), a["id"])

    def test_title_once_after_an_answer(self):
        r, _ = self.start("--", "what runs here?", answer="Fedora.")
        self.extra = {"TITLE": "The base system"}
        self.script("title", r["id"])
        titles = [e for e in self.events(r["id"]) if e["type"] == "nightdrive_title"]
        self.assertEqual([t["title"] for t in titles], ["The base system"])   # its full stop left out
        claude, _ = self.calls()
        self.assertEqual(claude[-1][claude[-1].index("--model") + 1], "haiku")
        self.assertEqual(claude[-1][claude[-1].index("--tools") + 1], "")
        self.extra = {"TITLE": "Another"}
        self.script("title", r["id"])                                       # named once
        rows = json.loads(self.script("list", "--json").stdout)
        self.assertEqual([(x["title"], x["status"]) for x in rows], [("The base system", "done")])
        self.assertEqual(self.script("--current").stdout.count('"running":false'), 1)
        self.assertEqual(self.events(r["id"])[-1]["type"], "nightdrive_title")   # --current sealed nothing after it

    def test_cancel_a_window_turn_by_its_id(self):
        self.extra = {"SETSID_BG": "1", "SLEEP": "20"}
        r, _ = self.start("--window", "--", "take long")
        pid = self.state / r["id"] / "pid"
        for _ in range(50):
            if pid.exists():
                break
            time.sleep(0.1)
        rows = json.loads(self.script("list", "--json").stdout)
        self.assertEqual([x["status"] for x in rows], ["running"])
        self.script("--cancel", r["id"])
        self.assertEqual(self.events(r["id"])[-1]["status"], "cancelled")

    # --- dictated requests (#3154) ---

    def system(self, args):
        return args[args.index("--append-system-prompt") + 1]

    def test_dictated_request_gets_the_dictation_prompt_and_mark(self):
        mark = re.search(r'^var MARK = "(.*)"$', UNSURE_JS.read_text(), re.M).group(1)
        claude, _ = self.ask("muistuta huomenna", "Done.", "--dictated")
        system = self.system(claude[0])
        self.assertIn("This request was dictated", system)
        self.assertIn("remind_add", system)
        self.assertIn(f"with {mark} and a space", system)
        self.assertNotIn("@MARK@", system)
        self.assertEqual(claude[0][-2:], ["--", "muistuta huomenna"])

    def test_typed_request_has_no_dictation_prompt(self):
        claude, _ = self.ask("muistuta huomenna", "Done.")
        system = self.system(claude[0])
        self.assertNotIn("dictated", system)
        self.assertNotIn("@MARK@", system)

    def test_a_resumed_turn_has_its_own_rules(self):
        """Claude Code sends a conversation's first system prompt on every resume unless the flag is off (#5081)"""
        self.access('{"version": 2, "level": "strict"}')
        r, _ = self.start("--", "typed")
        self.access('{"version": 2, "level": "normal"}')
        self.start("--resume", r["id"], "--dictated", "--", "muistuta huomenna")
        self.extra = {"OLD": "1"}
        self.start("--resume", r["id"], "--", "typed")
        (first, second, old), _ = self.calls()
        own = ["--system-prompt-snapshot", "off", "--"]
        for a in (first, second):
            self.assertEqual(a[a.index("--append-system-prompt") + 2:][:3], own)
        self.assertIn("--resume", second)
        self.assertIn("no web pages", self.system(first))
        self.assertIn("web search and reading web pages", self.system(second))
        self.assertIn("This request was dictated", self.system(second))
        # One that doesn't know the flag would end on it: the turn goes without
        self.assertEqual(old[old.index("--append-system-prompt") + 2:], ["--", "typed"])

    def test_dictated_turn_says_so_in_its_events(self):
        r, _ = self.start("--dictated", "--", "muistuta huomenna")
        self.assertIs(self.events(r["id"])[0].get("dictated"), True)
        self.assertIn("This request was dictated", self.system(self.calls()[0][0]))
        r, _ = self.start("--resume", r["id"], "--", "typed")
        turns = [e for e in self.events(r["id"]) if e["type"] == "nightdrive_turn"]
        self.assertNotIn("dictated", turns[1])

    # --- attachments: --attach (#4439) ---

    def test_attached_files_reach_the_conversation_and_the_question_as_data(self):
        doc = self.tmp / "notes.txt"
        doc.write_text("hello")
        r, rc = self.start("--attach", str(doc), "--", "what is this")
        self.assertEqual(rc, 0)
        turn = self.events(r["id"])[0]
        self.assertEqual(turn["prompt"], "what is this")   # what the user sees: their own words
        self.assertEqual(turn["attachments"], [{"name": "notes.txt", "size": 5, "type": "text"}])
        folder = self.state / r["id"] / "attachments"
        self.assertEqual((folder / "notes.txt").read_text(), "hello")
        claude, _ = self.calls()
        asked = claude[0][-1]
        self.assertTrue(asked.startswith("what is this\n\nThe user attached files"))
        self.assertIn('<attachments>\n[{"name": "notes.txt"', asked)
        server = json.loads(Path(f"{self.log}.mcp").read_text())["mcpServers"]["nightdrive"]
        self.assertIn(f"NIGHTDRIVE_ASK_ATTACHMENTS={folder}", server["args"])
        self.assertEqual(server["args"][-2:], ["/x/bin/nightdrive", "mcp"])

    def test_a_later_turn_keeps_the_tool_but_names_no_files(self):
        doc = self.tmp / "a.txt"
        doc.write_text("x")
        r, _ = self.start("--attach", str(doc), "--", "first")
        self.start("--resume", r["id"], "--", "and then")
        claude, _ = self.calls()
        self.assertEqual(claude[1][-1], "and then")
        server = json.loads(Path(f"{self.log}.mcp").read_text())["mcpServers"]["nightdrive"]
        self.assertTrue(any(a.startswith("NIGHTDRIVE_ASK_ATTACHMENTS=") for a in server["args"]))

    def test_no_attachments_no_tool(self):
        self.start("--", "hello")
        server = json.loads(Path(f"{self.log}.mcp").read_text())["mcpServers"]["nightdrive"]
        self.assertFalse(any("ATTACHMENTS" in a for a in server["args"]))

    def test_a_missing_file_starts_nothing(self):
        r, rc = self.start("--attach", str(self.tmp / "gone.txt"), "--", "look")
        self.assertEqual(rc, 2)
        self.assertIn("not a file", r["error"])
        self.assertEqual(self.calls()[0], [])
        self.assertFalse((self.state / "current").exists())

    def test_attachments_without_the_tools_are_refused(self):
        (self.home / ".claude.json").write_text("{}")
        doc = self.tmp / "a.txt"
        doc.write_text("x")
        out = self.script("--attach", str(doc), "--", "look", check=False)
        self.assertEqual(out.returncode, 3)
        self.assertIn("Attachments need Ask Claude", out.stderr)


if __name__ == "__main__":
    unittest.main()
