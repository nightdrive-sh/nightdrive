#!/usr/bin/env python3
"""What an action printed, read from its log, and its end told to the window (#5050): `.github/ci/check.py --test
plugins/tasks/lib/action_log_test.py`."""

import contextlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import action_end  # noqa: E402
import action_log  # noqa: E402
import action_run  # noqa: E402
import action_state  # noqa: E402
import action_store  # noqa: E402
import file_lock  # noqa: E402
import store  # noqa: E402


class Log(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.log = self.home / "a.log"

    def wrote(self, said, command="make list"):
        self.log.write_bytes((action_log.head("List · 2026-12-13 18:20 · /p", command) + said).encode())
        return self.log

    def test_its_own_two_lines_are_left_out(self):
        for command in ("make list", "cd web\n./publish.sh"):
            self.assertEqual(action_log.read(self.wrote("a\n\n  b  1\n", command), command), ("a\n\n  b  1", False))
        # The action was changed since: the two lines go all the same, and only they
        self.assertEqual(action_log.read(self.wrote("a\n$ other\nb\n"), "other"), ("a\n$ other\nb", False))
        self.assertEqual(action_log.read(self.home / "none", "x"), ("", False))

    def test_whether_it_printed(self):
        self.assertTrue(action_log.printed(self.wrote("a"), "make list"))
        for said in ("", "\n \n", "\x1b[0m\n"):
            self.assertFalse(action_log.printed(self.wrote(said), "make list"), repr(said))
        self.assertFalse(action_log.printed("", "x") or action_log.printed(self.home / "none", "x"))

    def test_what_a_terminal_draws_is_left_out(self):
        said = "\x1b[1;32mok\x1b[0m\r\n 1%\r 50%\r100%\r\n\x1b]0;title\x07\x1b]8;;http://x\x1b\\link\x1b]8;;\x1b\\\tend\x07\n"
        self.assertEqual(action_log.read(self.wrote(said), "make list")[0], "ok\n100%\nlink\tend")

    def test_a_long_one_gives_its_end(self):
        said, cut = action_log.read(self.wrote("".join(f"line {i} ä\n" for i in range(500))), "make list", most=101)
        self.assertTrue(cut)
        self.assertEqual(said.splitlines()[-1], "line 499 ä")
        self.assertTrue(all(x.startswith("line ") for x in said.splitlines()), said)

    def test_its_lock_is_free_as_its_end_is_told(self):
        """Telling may take seconds, and one started again at that would give up waiting for the lock (#5079)"""
        a, states, held = {"id": "ab12", "name": "List", "kind": "command", "command": "true", "terminal": False}, {}, []
        lock = self.home / ".ab12.lock"
        with mock.patch.object(action_store, "by_id", return_value=a), mock.patch.object(action_state, "LOGS", self.home), \
                mock.patch.object(action_state, "of", lambda aid: dict(states.get(aid, {}))), \
                mock.patch.object(action_state, "save", states.__setitem__), mock.patch.object(action_run, "project", return_value="Club"), \
                mock.patch.object(store, "locked", contextlib.nullcontext), \
                mock.patch.object(action_run, "in_background", side_effect=lambda *_: held.append(file_lock.held_elsewhere(lock)) or 0), \
                mock.patch.object(action_end, "tell", side_effect=lambda *_: held.append(file_lock.held_elsewhere(lock))):
            (self.home / "ab12.log").write_text("")
            self.assertEqual(action_run.run("ab12", str(self.home)), 0)
        self.assertEqual(held, [True, False])
        self.assertNotIn("running", states["ab12"])

    def tell(self, answer, env=None, **action):
        """What the window and the bus were told, with qs a stand-in that answers so"""
        (self.home / "qs").write_text("")
        bin_ = self.home / "bin"
        bin_.mkdir(exist_ok=True)
        for name, text in (("qs", f'printf "%s\\n" "$@" >> {self.home}/qs; [[ $* != *"--pid 99"* ]] && echo "{answer}"'),
                           ("signals", f'printf "%s" "$4" > {self.home}/told')):
            (bin_ / name).write_text(f"#!/bin/bash\n{text}\n")
            (bin_ / name).chmod(0o755)
        a = {"id": "ab12", "name": "List", "kind": "command", "command": "make list", "show_result": True, **action}
        with mock.patch.dict(os.environ, {"PATH": f"{bin_}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(self.home),
                                          "NIGHTDRIVE_SIGNALS": str(bin_ / "signals")}):
            for k in ("NIGHTDRIVE_TASKS_NO_SIGNALS", "NIGHTDRIVE_TASKS_WINDOW"):
                os.environ.pop(k, None)
            os.environ.update(env or {})
            action_end.tell(a, "Club", 0, "List done", "Club", self.wrote("Example Member\n"), "user")
        told = self.home / "told"
        return (self.home / "qs").read_text().splitlines(), json.loads(told.read_text()) if told.exists() else None

    def test_the_window_is_told_first(self):
        ipc, told = self.tell("seen")
        self.assertEqual(ipc[:7], ["ipc", "--any-display", "-p", str(HERE.parent / "app"), "call", "tasks", "actionEnded"])
        self.assertEqual(json.loads(ipc[7]), {"id": "ab12", "title": "List done", "result": "ok", "printed": True, "show": True})
        self.assertTrue(told["seen"])
        ipc, told = self.tell("", show_result=False)
        self.assertEqual((json.loads(ipc[7])["show"], told["seen"]), (False, False))

    def test_the_window_that_started_it(self):
        def to(**env):
            ipc = self.tell("seen", env)[0]
            return [ipc[i + 1:ipc.index("call", i)] for i, x in enumerate(ipc) if x == "ipc"]
        open_now = ["--any-display", "-p", str(HERE.parent / "app")]
        self.assertEqual(to(NIGHTDRIVE_TASKS_WINDOW="42"), [["--pid", "42"]])
        self.assertEqual(to(NIGHTDRIVE_TASKS_WINDOW="99"), [["--pid", "99"], open_now])      # started again since
        # A test window's, on tasks of its own: never the user's, which runs from the same folder
        self.assertEqual(to(NIGHTDRIVE_TASKS_WINDOW="99", NIGHTDRIVE_TASKS_NO_SIGNALS="1"), [["--pid", "99"]])
        self.assertEqual(to(NIGHTDRIVE_TASKS_NO_SIGNALS="1"), [])

    def test_what_it_printed_isnt_told(self):
        ipc, told = self.tell("")
        self.assertNotIn("Example Member", json.dumps([ipc, told]))

    def test_its_notification_opens_the_result(self):
        entry = next(s for s in json.loads((HERE.parent / "signals.json").read_text())["signals"]
                     if s["name"] == "tasks.action.ended")
        self.assertEqual(entry["notify"]["when"], [{"field": "seen", "op": "eq", "value": False}])
        # One is the card's click, which draws no button: the other is the button
        self.assertEqual([(b["label"], b["run"], b.get("click", False)) for b in entry["notify"]["actions"]],
                         [("Open", ["tasks", "result", "{id}"], c) for c in (True, False)])


if __name__ == "__main__":
    unittest.main()
