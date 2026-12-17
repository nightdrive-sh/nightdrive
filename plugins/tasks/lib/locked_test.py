#!/usr/bin/env python3
"""Changes made at once (#4691, store.locked): run with `.github/ci/check.py --test plugins/tasks/lib/locked_test.py`.
Commands run side by side each keep what they changed, and no two tasks get one number. Where the race is only now and
then lost, one command is stopped between its read and its write (a gate in store.snapshot) and the other run then.
The Hub's sync against a change here is config/hub/lib/locked_sync_test.py's."""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import file_lock  # noqa: E402

AT_ONCE = 8
# A command that says it has read (GATE) and writes only once told to (GATE.go)
STOPPED = """
import os, sys, time
sys.path.insert(0, sys.argv[1])
import cli, store
was = store.snapshot
def snapshot(*x, **k):
    out = was(*x, **k)
    open(os.environ["GATE"], "w").close()
    while not os.path.exists(os.environ["GATE"] + ".go"):
        time.sleep(0.01)
    return out
store.snapshot = snapshot
cli.main(sys.argv[2:])
"""


class Locked(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NIGHTDRIVE_", "CLAUDE"))}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), GATE=str(self.home / "gate"))

    def begin(self, *argv, code=None):
        run = ["-c", code, str(HERE)] if code else [str(HERE / "cli.py")]
        p = subprocess.Popen([sys.executable, *run, *argv], env=self.env, text=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def end(self, p, ok=True):
        out, err = p.communicate(timeout=60)
        if ok:
            self.assertEqual(p.returncode, 0, err)
            return json.loads(out)
        self.assertNotEqual(p.returncode, 0, out)
        return err

    def tasks(self, *argv):
        return self.end(self.begin(argv[0], "--json", *argv[1:]))

    def at_once(self, *argvs):
        return [self.end(p) for p in [self.begin(a[0], "--json", *a[1:]) for a in argvs]]

    def stopped(self, *argv):
        """The command, once it has read the task"""
        p = self.begin(argv[0], "--json", *argv[1:], code=STOPPED)
        until = time.time() + 30
        while not (self.home / "gate").exists():
            self.assertIsNone(p.poll(), "it ended before its write")
            self.assertLess(time.time(), until)
            time.sleep(0.01)
        return p

    def go(self):
        (self.home / "gate.go").touch()

    def no_leftovers(self):
        self.assertEqual([str(p) for p in self.home.rglob(".*.tmp")], [])

    def test_added_at_once_get_numbers_of_their_own(self):
        rows = self.at_once(*[["add", f"Task {i}"] for i in range(AT_ONCE)])
        self.assertEqual(sorted(r["number"] for r in rows), list(range(1, AT_ONCE + 1)))
        self.assertEqual(len(list((self.home / "tasks").iterdir())), 1, "one list was made, not one for each")
        self.no_leftovers()

    def test_lines_added_to_one_note_at_once(self):
        self.tasks("add", "Release")
        self.at_once(*[["edit", "--note-append", f"- [ ] line {i}", "1"] for i in range(AT_ONCE)])
        note = self.tasks("show", "1")["note"]
        self.assertEqual(sorted(note.split("\n")), [f"- [ ] line {i}" for i in range(AT_ONCE)])
        self.no_leftovers()

    def test_different_commands_on_one_task(self):
        self.tasks("add", "Task")
        slow = self.stopped("edit", "--priority", "high", "1")
        rest = [self.begin(*a) for a in (["edit", "--json", "--note-append", "Claude's line", "1"],
                                         ["snooze", "--json", "--until", "2030-01-02", "1"],
                                         ["edit", "--json", "--step", "Restart it", "1"])]
        time.sleep(0.5)
        self.assertEqual([p.poll() for p in rest], [None] * 3, "they wait for the change under way")
        self.go()
        for p in [slow, *rest]:
            self.end(p)
        r = self.tasks("show", "1")
        self.assertEqual((r["priority"], r["note"], r["due"][:10], [s["text"] for s in r["steps"]]),
                         ("high", "Claude's line", "2030-01-02", ["Restart it"]))

    def test_the_editor_open_while_claude_adds_a_line(self):
        # The window's save (note_base, #4765) waits for the line being added, and so finds it to merge
        self.tasks("add", "--note", "First\n\nSecond", "Task")
        claude = self.stopped("edit", "--note-append", "Claude's line", "1")
        save = subprocess.Popen([sys.executable, str(HERE / "cli.py"), "edit", "--json", "--stdin"], env=self.env,
                                text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(save.kill)
        save.stdin.write(json.dumps({"id": "1", "note": "First, mine\n\nSecond", "note_base": "First\n\nSecond"}))
        save.stdin.close()
        save.stdin = None
        time.sleep(0.5)
        self.go()
        self.end(claude)
        self.assertTrue(self.end(save).get("merged"))
        self.assertEqual(self.tasks("show", "1")["note"], "First, mine\n\nSecond\n\nClaude's line")

    def test_undo_knows_a_change_made_right_after(self):
        self.tasks("add", "Task")
        first = self.stopped("edit", "--priority", "high", "1")
        second = self.begin("edit", "--json", "--note", "Later", "1")
        time.sleep(0.3)
        self.go()
        undo = self.end(first)["undo"]
        self.end(second)
        self.assertIn("changed since", self.end(self.begin("restore", undo), ok=False))
        self.assertEqual(self.tasks("show", "1")["note"], "Later")

    def test_replies_read_at_once_are_all_marked(self):
        for i in range(AT_ONCE):
            self.tasks("add", f"Task {i}")
        self.at_once(*[["seen", str(i + 1)] for i in range(AT_ONCE)])
        marks = json.loads((self.home / "state/nightdrive/tasks/seen.json").read_text())
        self.assertEqual(len(marks), AT_ONCE)

    def test_projects_folders_set_at_once(self):
        names = [f"P{i}" for i in range(AT_ONCE)]
        for n in names:
            self.tasks("list-new", n)
        self.at_once(*[["folder", n, str(self.home)] for n in names])
        kept = json.loads((self.home / "tasks-config/folders.json").read_text())
        self.assertEqual(len(kept), AT_ONCE)

    def test_repeating_tasks_done_together_get_numbers_of_their_own(self):
        self.tasks("add", "--repeat", "weekly:mon", "Outer")
        self.tasks("add", "--repeat", "weekly:mon", "--parent", "1", "Inner")
        self.tasks("done", "--with-inner", "1")
        rows = self.tasks("list", "--view", "all")
        rows = rows["tasks"] if isinstance(rows, dict) else rows
        self.assertEqual(sorted(r["number"] for r in rows), [1, 2, 3, 4])

    def test_done_refuses_what_came_while_it_asked(self):
        self.tasks("add", "Task")
        code = STOPPED.split("was = ")[0] + """
import done
was = done.asked
def asked(a):
    out = was(a)
    open(os.environ["GATE"], "w").close()
    while not os.path.exists(os.environ["GATE"] + ".go"):
        time.sleep(0.01)
    return out
done.asked = asked
try:
    cli.main(sys.argv[2:])
except SystemExit as e:
    print(e, file=sys.stderr)
    sys.exit(1)
"""
        p = self.begin("done", "--json", "1", code=code)
        until = time.time() + 30
        while not (self.home / "gate").exists() and time.time() < until:
            time.sleep(0.01)
        self.tasks("edit", "--step", "Restart it", "1")      # nothing is held while it asks
        self.go()
        self.assertIn("changed meanwhile", self.end(p, ok=False))
        self.assertFalse(self.tasks("show", "1")["done"])


class FileLock(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "a.lock"

    def test_again_by_the_holder_and_free_after(self):
        with file_lock.hold(self.path):
            with file_lock.hold(self.path):
                pass
            self.assertTrue(self.taken(), "the inner one's end lets go of nothing")
        self.assertFalse(self.taken())

    def taken(self):
        code = "import fcntl,sys; fcntl.flock(open(sys.argv[1]), fcntl.LOCK_EX | fcntl.LOCK_NB)"
        return subprocess.run([sys.executable, "-c", code, str(self.path)], stderr=subprocess.DEVNULL).returncode != 0

    def test_an_error_lets_go(self):
        with self.assertRaises(KeyError), file_lock.hold(self.path):
            raise KeyError
        self.assertFalse(self.taken())

    def test_threads_take_turns(self):
        n = [0]

        def add():
            for _ in range(20):
                with file_lock.hold(self.path):
                    was = n[0]
                    time.sleep(0.0005)
                    n[0] = was + 1
        threads = [threading.Thread(target=add) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(n[0], 80)

    def test_a_holder_that_never_ends_is_said(self):
        was, file_lock.WAIT_S = file_lock.WAIT_S, 0.2
        self.addCleanup(setattr, file_lock, "WAIT_S", was)
        code = ("import fcntl,sys,time; f = open(sys.argv[1], 'w'); fcntl.flock(f, fcntl.LOCK_EX);"
                "print('held', flush=True); time.sleep(60)")
        with subprocess.Popen([sys.executable, "-c", code, str(self.path)], stdout=subprocess.PIPE) as p:
            try:
                p.stdout.readline()
                with self.assertRaisesRegex(file_lock.Busy, "nothing was changed"), file_lock.hold(self.path):
                    pass
            finally:
                p.kill()
        with file_lock.hold(self.path):     # a dead holder's is free
            pass


if __name__ == "__main__":
    unittest.main()
