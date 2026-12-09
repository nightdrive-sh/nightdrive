#!/usr/bin/env python3
"""A run whose commit still waits isn't Ready (#4303): `.github/ci/check.py --test plugins/tasks/lib/uncommitted_test.py`.

A throwaway project folder, a git repo with no worktree, where a fake run wrote a file (an Edit in its transcript) and
ended "✅ #1 tehty, odottaa committia": its row has uncommitted, Status.js shows Uncommitted in Needs you, not Review,
and the user's `tasks done` refuses (no terminal to ask in) until --anyway or the commit. Others' changes in the tree
don't count, nor a run in a worktree of Tasks'. A task with waiting set asks too. Work's DO prompt says what waits is
asked and set as waiting before the ✅; in a worktree only set as waiting (#4316)."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from archive_test import NODE, status  # noqa: E402

SID = "4303aaaa-1111-2222-3333-444444444444"
GIT = ["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]


class Uncommitted(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name).resolve()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "NIGHTDRIVE_", "GIT_")) and k != "CLAUDECODE"}
        self.env.update(HOME=str(self.home), NIGHTDRIVE_TASKS_DIR=str(self.home / "tasks"),
                        XDG_STATE_HOME=str(self.home / "state"), XDG_CONFIG_HOME=str(self.home / "config"),
                        XDG_DATA_HOME=str(self.home / "data"), NIGHTDRIVE_TASKS_NO_SIGNALS="1")
        self.repo = self.home / "project"
        self.repo.mkdir()
        self.git("init", "-q")
        (self.repo / "app.py").write_text("one\n")
        (self.repo / "other.py").write_text("one\n")
        self.git("add", ".")
        self.git("commit", "-qm", "first")
        self.task = self.ok("add", "Ship it")
        self.n = str(self.task["number"])

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(GIT + list(args), cwd=self.repo, check=True, capture_output=True, env=self.env)

    def cli(self, *argv, **env):
        return subprocess.run([sys.executable, str(HERE / "cli.py"), *argv], capture_output=True, text=True,
                              env={**self.env, **env}, timeout=30, stdin=subprocess.DEVNULL)

    def ok(self, *argv, **env):
        p = self.cli(argv[0], "--json", *argv[1:], **env)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def run_in(self, where, wrote, last="Done the change.\n✅ #1 tehty, odottaa committia"):
        """A fake run of the task in where: its session, its folder (runs' settings), and a transcript whose Edit
        wrote the paths in wrote, ending with last"""
        code = f"import runs; runs.remember({SID!r}, dir={str(where)!r})"
        subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(HERE)!r}); {code}"],
                       check=True, env=self.env)
        ics = next((self.home / "tasks").rglob(f"{self.task['id']}.ics"))
        ics.write_text(ics.read_text().replace("END:VTODO", f"X-NIGHTDRIVE-SESSION:{SID}\r\nEND:VTODO"))
        folder = self.home / ".claude/projects/-project"
        folder.mkdir(parents=True, exist_ok=True)
        lines = [{"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": f"t{i}", "name": "Edit", "input": {"file_path": str(p), "old_string": "one",
                                                                          "new_string": "two"}}]}}
            for i, p in enumerate(wrote)]
        lines.append({"type": "assistant", "message": {"content": [{"type": "text", "text": last}]}})
        (folder / f"{SID}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))

    def row(self):
        return next(r for r in self.ok("list", "--view", "all")["tasks"] if r["id"] == self.task["id"])

    def state(self, r):
        return status([["state", r, [], {}]])[0]["kind"]

    def test_uncommitted_shows_waits_not_ready_until_the_commit(self):
        (self.repo / "app.py").write_text("two\n")
        self.run_in(self.repo, [self.repo / "app.py"])
        self.ok("done", self.n, NIGHTDRIVE_MCP="1")        # Claude's done: ready
        r = self.row()
        self.assertTrue(r["ready"])
        self.assertEqual(r["uncommitted"], {"count": 1, "folder": str(self.repo).replace(str(self.home), "~", 1),
                                            "files": ["app.py"]})
        if NODE:
            self.assertEqual(self.state(r), "uncommitted")
            got = status([["needsYou", r, {"kind": "uncommitted"}, "2026-12-03T10:00"],
                          ["label", "uncommitted"], ["subline", r, {"kind": "uncommitted", "uncommitted": r["uncommitted"]}],
                          ["waitsStill", r]])
            self.assertEqual(got[:2], [True, "Uncommitted"])
            self.assertEqual(got[2], "1 file uncommitted in ~/project")
            self.assertEqual(got[3], ["1 file uncommitted in ~/project"])
        # The user's Done asks first: with no terminal to ask in, it refuses and says how
        self.assertEqual(self.ok("show", self.n)["waits"], ["1 file uncommitted in ~/project"])
        p = self.cli("done", self.n)
        self.assertEqual(p.returncode, 1)
        self.assertIn("1 file uncommitted in ~/project", p.stderr)
        self.assertIn("--anyway", p.stderr)
        self.assertFalse(self.row()["done"])
        # Committed: Ready, and Done goes through
        self.git("commit", "-qam", "the change")
        r = self.row()
        self.assertIsNone(r["uncommitted"])
        if NODE:
            self.assertEqual(self.state(r), "ready")
        self.assertTrue(self.ok("done", self.n)["done"])

    def test_companion_has_it_live(self):
        # Companion's GET /api/tasks/live (tasklive.py): the same field, by uid, for its Status.js
        (self.repo / "app.py").write_text("two\n")
        self.run_in(self.repo, [self.repo / "app.py"])
        lib = HERE.parents[2] / "config/companion/lib"
        tasks = [{"uid": self.task["id"], "done": False, "session": SID, "ready_at": ""}]
        code = (f"import sys, json; sys.path.insert(0, {str(lib)!r}); import tasklive; "
                f"print(json.dumps(tasklive._uncommitted({tasks!r}, {{{self.task['id']!r}: ('✅ #1 tehty', '')}})))")
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env=self.env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)[self.task["id"]]["count"], 1)

    def test_anyway_goes_through(self):
        (self.repo / "app.py").write_text("two\n")
        self.run_in(self.repo, [self.repo / "app.py"])
        self.assertTrue(self.ok("done", "--anyway", self.n)["done"])

    def test_a_check_without_tasks_done_is_uncommitted_too(self):
        # Only the ✅ line, no tasks_done: Finished would be Ready's word; it is Uncommitted
        (self.repo / "app.py").write_text("two\n")
        self.run_in(self.repo, [self.repo / "app.py"])
        r = self.row()
        self.assertFalse(r["ready"])
        self.assertEqual(r["uncommitted"]["count"], 1)
        if NODE:
            self.assertEqual(self.state(r), "uncommitted")

    def test_others_changes_dont_count(self):
        # other.py changed in the shared tree, not by the run; app.py the run wrote and committed already
        (self.repo / "other.py").write_text("theirs\n")
        self.run_in(self.repo, [self.repo / "app.py"])
        self.ok("done", self.n, NIGHTDRIVE_MCP="1")
        self.assertIsNone(self.row()["uncommitted"])
        self.assertTrue(self.ok("done", self.n)["done"])

    def test_status_leaves_the_index_alone(self):
        # tasks list reads the live checkout's status: refreshing its index there took index.lock, and another
        # session's commit at that moment failed (#4709)
        import uncommitted
        st = (self.repo / "app.py").stat()
        os.utime(self.repo / "app.py", ns=(st.st_atime_ns, st.st_mtime_ns + 10**10))   # same text, a stale index
        index = self.repo / ".git/index"
        before = index.stat().st_mtime_ns, index.read_bytes()
        uncommitted._status.clear()
        self.assertEqual(uncommitted._changed(str(self.repo)), set())
        self.assertEqual((index.stat().st_mtime_ns, index.read_bytes()), before)

    def test_a_new_file_counts(self):
        (self.repo / "new.py").write_text("new\n")
        self.run_in(self.repo, [self.repo / "new.py"])
        self.assertEqual(self.row()["uncommitted"]["files"], ["new.py"])

    def test_a_worktree_run_is_lands(self):
        # A run in a worktree of Tasks' has Land for its commits: no question here
        wt = self.home / "data/nightdrive/worktrees/project-1"
        subprocess.run(GIT + ["worktree", "add", "-q", "-b", "task/1", str(wt)], cwd=self.repo, check=True,
                       capture_output=True, env=self.env)
        (wt / "app.py").write_text("two\n")
        self.run_in(wt, [wt / "app.py"])
        self.assertIsNone(self.row()["uncommitted"])

    def test_waiting_asks_too(self):
        self.ok("edit", "--waiting", "the release", self.n)
        p = self.cli("done", self.n)
        self.assertEqual(p.returncode, 1)
        self.assertIn("#1 still waits: the release.", p.stderr)
        # show --json says so too, for Companion's Done buttons on a run's view and an Inbox message
        self.assertEqual(self.ok("show", self.n)["waits"], ["the release"])
        self.assertTrue(self.ok("done", "--anyway", self.n)["done"])

    def test_claudes_done_isnt_asked(self):
        (self.repo / "app.py").write_text("two\n")
        self.run_in(self.repo, [self.repo / "app.py"])
        r = self.ok("done", self.n, NIGHTDRIVE_MCP="1")
        self.assertEqual((r["done"], r["ready"]), (False, True))


class Prompt(unittest.TestCase):
    def test_do_asks_what_waits_before_the_check(self):
        import work
        said = " ".join(work.DO.format(n=1, title="T", note="", waits=work.WAITS).split())
        for words in ("AskUserQuestion", "set the task's waiting", "only when nothing waits any more",
                      "after the commit and the release", "I mark the task done"):
            self.assertIn(words, said)
        self.assertLess(said.index("waits for me"), said.index("starting with ✅"))

    def test_a_worktree_run_sets_waiting_but_asks_nothing(self):
        # It commits unasked and doesn't ask about landing (#4066), so no AskUserQuestion in its prompt (#4316)
        import work
        said = " ".join(work.DO.format(n=1, title="T", note="", waits=work.WAITS_WORKTREE).split())
        self.assertNotIn("AskUserQuestion", said)
        for words in ("set the task's waiting", "only when nothing waits any more", "I mark the task done"):
            self.assertIn(words, said)
        self.assertLess(said.index("waits for me"), said.index("starting with ✅"))


if __name__ == "__main__":
    unittest.main()
