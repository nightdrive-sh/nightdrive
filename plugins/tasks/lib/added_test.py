#!/usr/bin/env python3
"""The tasks Claude adds, told once (added.py, added_card.py, #4481). Runs the real command against a throwaway store,
with a stand-in notify-send that writes down what it was asked to show and a stand-in `signals` (shows: yes), and no
bus: a run's adds are a card in its thread and no notification, a terminal session's are one notification that each
new one replaces, the user's own are neither."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

RUN = "11111111-2222-3333-4444-555555555555"
NOTIFY = """#!/bin/sh
printf '%s\\0' "$@" >> "$NOTIFY_LOG"
printf '\\036' >> "$NOTIFY_LOG"
"""


class Added(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        bin_ = root / "bin"
        bin_.mkdir()
        (bin_ / "notify-send").write_text(NOTIFY)
        (bin_ / "notify-send").chmod(0o755)
        (bin_ / "signals").write_text("#!/bin/sh\nexit 0\n")
        (bin_ / "signals").chmod(0o755)
        self.log = root / "notify.log"
        self.state = root / "state/nightdrive/tasks"
        self.env = {"PATH": f"{bin_}:{os.environ['PATH']}", "HOME": str(root),
                    "NIGHTDRIVE_TASKS_DIR": str(root / "tasks"), "XDG_STATE_HOME": str(root / "state"),
                    "XDG_DATA_HOME": str(root / "data"), "NIGHTDRIVE_SIGNALS": str(bin_ / "signals"),
                    "NIGHTDRIVE_TASKS_NOTICE_HERE": "1", "NOTIFY_LOG": str(self.log)}
        # A Tasks run of its own: its spec in runs/, as runs.py writes it
        (self.state / "runs").mkdir(parents=True)
        (self.state / "runs" / f"{RUN}.json").write_text(json.dumps({"sid": RUN, "number": 1}))

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, title, **env):
        out = subprocess.run([sys.executable, str(HERE / "cli.py"), "add", "--json", "--list", "Work", "--", title],
                             env={**self.env, **env}, capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def shown(self, want=0):
        """The notifications asked for, each its argv; waits a moment for want of them (spawned processes)"""
        end = time.time() + 5
        while True:
            calls = [c.split("\0")[:-1] for c in self.log.read_text().split("\x1e")[:-1]] if self.log.exists() else []
            if len(calls) >= want or time.time() > end:
                return calls
            time.sleep(0.05)

    def test_a_run_s_tasks_are_a_card_and_no_notification(self):
        made = [self.add(f"Step {n}", CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=RUN) for n in range(3)]
        time.sleep(0.5)          # time for a notification to have come, had one been spawned
        self.assertEqual(self.shown(), [])
        import added_card
        kept = [json.loads(l) for l in (self.state / "runs" / f"{RUN}.added.jsonl").read_text().splitlines()]
        self.assertEqual([k["number"] for k in kept], [t["number"] for t in made])
        self.assertEqual([k["undo"] for k in kept], [t["undo"] for t in made])
        # Among the thread's lines: after the tool calls that added them, before Claude's next words; one card
        at = kept[0]["at"]
        iso = lambda s: time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(s)) + ".000Z"
        lines = [{"role": "user", "kind": "text", "text": "Plan it", "ts": iso(at - 60)},
                 {"role": "assistant", "kind": "tool", "text": "Bash: tasks add", "ts": iso(at - 1)},
                 {"role": "assistant", "kind": "tool", "text": "Bash: tasks add", "ts": iso(at + 1)},
                 {"role": "assistant", "kind": "text", "text": "Added them.", "ts": iso(at + 30)}]
        out = added_card.merge(lines, kept)
        self.assertEqual([l["kind"] for l in out], ["text", "tool", "tool", "added", "text"])
        self.assertEqual(out[3]["text"], f"3 tasks added: #{made[0]['number']}–#{made[2]['number']}")
        self.assertEqual([t["number"] for t in out[3]["from"]["tasks"]], [t["number"] for t in made])
        self.assertEqual([t["at"] for t in out[3]["from"]["tasks"]], [k["at"] for k in kept], "for the card (#5913)")
        self.assertTrue(all("ts" not in l for l in out))

    def test_a_terminal_s_tasks_are_one_notification(self):
        made = [self.add(f"Idea {n}", CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="terminal-session") for n in range(3)]
        whole = f"Claude added 3 tasks: #{made[0]['number']}–#{made[2]['number']}"
        end = time.time() + 5
        while not any(whole in c for c in self.shown()) and time.time() < end:
            time.sleep(0.05)
        calls = self.shown()
        # Each process shows its batch as it stood, or nothing when a newer one has joined it (added.overtaken)
        self.assertTrue(1 <= len(calls) <= 3)
        tags = {next(a for a in c if a.startswith("string:x-dunst-stack-tag:")) for c in calls}
        self.assertEqual(len(tags), 1, "each replaces the one before")
        last = next(c for c in calls if whole in c)
        self.assertIn("undo=Undo", last)
        self.assertNotIn("do=Do task", last)        # Do task only on one task's
        self.assertIn(f"#{made[2]['number']} Idea 2", last[-1].splitlines())
        self.assertFalse((self.state / "runs" / "terminal-session.added.jsonl").exists())

    def test_one_task_s_notification(self):
        t = self.add("Alone", NIGHTDRIVE_MCP="1")
        call = self.shown(1)[0]
        self.assertEqual(call[-3:], ["--", f"Claude added task #{t['number']}", "Alone"])
        self.assertIn("do=Do task", call)
        self.assertIn("default=Open", call)

    def test_another_session_starts_its_own(self):
        self.add("One", CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="first")
        self.add("Two", CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="second")
        calls = self.shown(2)
        tags = [next(a for a in c if a.startswith("string:x-dunst-stack-tag:")) for c in calls]
        self.assertEqual(len(set(tags)), 2)

    def test_the_user_s_own_are_neither(self):
        self.add("Mine")
        self.add("Mine too", CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=RUN, NIGHTDRIVE_TASKS_BY="user")
        time.sleep(0.5)
        self.assertEqual(self.shown(), [])
        self.assertFalse((self.state / "runs" / f"{RUN}.added.jsonl").exists())

    def test_no_bus_no_notification_left_waiting(self):
        """A runtime folder with no bus in it, as every test has: `notify-send -w` would wait there for ever (#5831)"""
        run = Path(self.tmp.name) / "run"
        run.mkdir()
        del self.env["NIGHTDRIVE_TASKS_NOTICE_HERE"]
        self.add("Nowhere to show", CLAUDECODE="1", XDG_RUNTIME_DIR=str(run))
        # The batch is written before its process is started, so without it none was
        self.assertFalse((self.state / "added-notice.json").exists())

    def test_a_bus_is_found(self):
        import added
        run = Path(self.tmp.name) / "run"
        run.mkdir()
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(run)}):
            for name in ("DBUS_SESSION_BUS_ADDRESS", "NIGHTDRIVE_TASKS_NO_SIGNALS", added.HERE_ENV):
                os.environ.pop(name, None)
            self.assertFalse(added.may_notify())
            os.environ["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/nowhere"
            self.assertTrue(added.may_notify())
            del os.environ["DBUS_SESSION_BUS_ADDRESS"]
            (run / "bus").touch()
            self.assertTrue(added.may_notify())


class Short(unittest.TestCase):
    def test_a_cut_title_says_so(self):
        import added
        whole = "Companion: viestin kuva näkyy ketjussa pienenä kuvana, ja sen yläpuolella on tilaa"
        self.assertEqual(added.item({"id": "x", "title": whole})["title"], whole)      # the card's: 80 cut it at "on til"
        self.assertEqual(added.short(whole, 80), whole[:whole.rindex(" ")] + "…")
        self.assertEqual(added.short("a" * 100, 80), "a" * 79 + "…")
        body = added.words([{"number": 1, "title": whole}, {"number": 2, "title": "Short"}])[1]
        self.assertEqual(body.split("\n"), ["#1 " + added.short(whole, 80), "#2 Short"])


class Batch(unittest.TestCase):
    """added.join: the same session within GAP is one batch, later or another session a new one"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        import added
        self.added = added
        self.was = added.BATCH
        added.BATCH = Path(self.tmp.name) / "added-notice.json"
        os.environ["CLAUDE_CODE_SESSION_ID"] = "s1"

    def tearDown(self):
        self.added.BATCH = self.was
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
        self.tmp.cleanup()

    def test_gap(self):
        a = self.added.join({"id": "a", "number": 1, "title": "A"}, now=1000)
        b = self.added.join({"id": "b", "number": 2, "title": "B"}, now=1000 + self.added.GAP)
        self.assertEqual((b["tag"], len(b["items"])), (a["tag"], 2))
        c = self.added.join({"id": "c", "number": 3, "title": "C"}, now=1001 + 2 * self.added.GAP)
        self.assertNotEqual(c["tag"], a["tag"])
        self.assertEqual(len(c["items"]), 1)

    def test_words(self):
        items = [{"id": str(n), "number": n, "title": f"T{n}"} for n in (5, 6, 7, 8, 9, 10)]
        title, body = self.added.words(items)
        self.assertEqual(title, "Claude added 6 tasks: #5–#10")
        self.assertEqual(body.splitlines(), ["…and 2 more", "#7 T7", "#8 T8", "#9 T9", "#10 T10"])
        self.assertEqual(self.added.numbers([{"number": 3}, {"number": 9}]), "#3, #9")


class Card(unittest.TestCase):
    def test_tail_leaves_out_what_came_before_it(self):
        import added_card
        lines = [{"role": "user", "kind": "text", "text": "Go", "ts": "2026-12-07T08:00:00.000Z"}]
        first = added_card.stamp(lines[0]["ts"])
        out = added_card.merge(lines, [{"id": "x", "number": 1, "title": "Old", "at": first - 10},
                                       {"id": "y", "number": 2, "title": "New", "at": first + 10}])
        self.assertEqual([l["kind"] for l in out], ["text", "added"])
        self.assertEqual(out[1]["text"], "Task added: #2 New")

    def test_an_app_s_things_are_a_card_of_their_own(self):
        """What an app added (chat.added_things, #5469) by its ref: a card apart from the tasks' at the same place"""
        import added_card
        lines = [{"role": "user", "kind": "text", "text": "Go", "ts": "2026-12-07T08:00:00.000Z"},
                 {"role": "assistant", "kind": "text", "text": "Done", "ts": "2026-12-07T08:00:30.000Z"}]
        first = added_card.stamp(lines[0]["ts"])
        out = added_card.merge(lines, [{"id": "y", "number": 2, "title": "New", "at": first + 10},
                                       {"ref": "hook", "title": "Pipe hook", "at": first + 11},
                                       {"ref": "plate", "title": "Plate", "at": first + 40}])
        self.assertEqual([(l["kind"], l.get("from", {}).get("kind")) for l in out],
                         [("text", None), ("added", "added"), ("added", "items"), ("text", None), ("added", "items")])
        self.assertEqual(out[2]["from"]["items"], [{"ref": "hook", "title": "Pipe hook"}])
        self.assertEqual((out[2]["text"], out[4]["text"]), ("Added: Pipe hook", "Added: Plate"))

    def test_transcript_stamps(self):
        sys.path.insert(0, str(HERE.parents[2] / "config/companion/lib"))
        import transcript
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            for n, (role, content) in enumerate([("user", "Hi"), ("assistant", [{"type": "text", "text": "Hello"}])]):
                f.write(json.dumps({"type": role, "timestamp": f"2026-12-07T08:00:0{n}.000Z",
                                    "message": {"role": role, "content": content}}) + "\n")
        try:
            self.assertEqual([l.get("ts") for l in transcript.whole(f.name, stamps=True)],
                             ["2026-12-07T08:00:00.000Z", "2026-12-07T08:00:01.000Z"])
            self.assertTrue(all("ts" not in l for l in transcript.whole(f.name)))
        finally:
            os.unlink(f.name)


if __name__ == "__main__":
    unittest.main()
