#!/usr/bin/env python3
"""Landing, what waits to land, and taken back (#3921, landing.py): run with `.github/ci/check.py --test
plugins/tasks/lib/landing_test.py`. A run's first prompt asks nothing about landing (#4066): the task waits in Needs
you with Try and Land (to_land in `list --json`, `land --ready`), or the run lands by itself where the project's Land
is auto; tasks_land asks on the card only for another task's branch; `tasks unland` reverts a task's
landings in its checkout's branch, keeping what came after, and stops on a conflict with nothing written."""

import json
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import worktree_test  # noqa: E402


@unittest.skipUnless(shutil.which("git"), "needs git")
class Landing(worktree_test.Worktree):
    # Its tests only: the base's run here too as they are, not again
    test_a_run_works_and_lands_from_its_worktree = test_a_conflict_stops_with_its_files = None
    test_the_checkouts_own_changes_stop_it = test_a_done_task_not_landed_keeps_its_worktree = None
    test_switched_off_runs_in_the_checkout = None

    def landed(self, text="two\n"):
        self.started()
        self.write(self.wt / "a.txt", text)
        self.commit(self.wt, "Second (#1)")
        out = self.tasks("land", "--json", "1")
        self.assertTrue(out["landed"])
        return out

    def test_the_first_prompt_asks_nothing_or_lands_by_itself(self):
        _, call = self.started()
        self.assertIn("you don't ask about it", call["argv"][-1])
        self.assertIn("no question about trying or landing (no AskUserQuestion", call["argv"][-1])
        self.assertNotIn("card", call["argv"][-1])
        # A finished run leaves its message in Inbox too (#3970), on top of the PM's report
        self.assertIn("inbox_post", call["argv"][-1])
        self.assertEqual(self.tasks("folder", "--json", "--land", "auto", "Nightdrive")["land"], "auto")
        self.tasks("add", "--list", "Nightdrive", "--", "Another")
        log = self.fake_claude()
        self.tasks("start", "--json", "2")
        prompt = self.calls(log, 2)[1]["argv"][-1]
        self.assertIn("This project lands by itself", prompt)
        self.assertNotIn("AskUserQuestion", prompt)
        self.assertEqual(self.tasks("folder", "--json", "--land", "ask", "Nightdrive")["land"], "ask")

    def test_the_land_option_is_the_projects_word(self):
        # Made from the checkout's branch (dev here), else the project's own word (#3991)
        _, call = self.started()
        self.assertIn('with Try and "Vie deviin" buttons', call["argv"][-1])
        out = self.tasks("folder", "--json", "--land-word", "  Julkaise ", "Nightdrive")
        self.assertEqual((out["land_word"], out["base"]), ("Julkaise", "dev"))
        self.tasks("add", "--list", "Nightdrive", "--", "Another")
        log = self.fake_claude()
        self.tasks("start", "--json", "2")
        prompt = self.calls(log, 2)[1]["argv"][-1]
        self.assertIn('"Julkaise" lands it in dev', prompt)
        self.assertEqual(self.tasks("folder", "--json", "--land-word", "", "Nightdrive")["land_word"], "")

    def test_the_default_word_follows_the_branch(self):
        import landing
        self.assertEqual(landing.default_word("main"), "Vie main-haaraan")
        self.assertEqual(landing.default_word("dev"), "Vie deviin")
        self.assertEqual(landing.default_word("main", "en"), "Land in main")

    def test_only_its_own_run_lands_without_the_card(self):
        self.env.pop("NIGHTDRIVE_TASK", None)
        self.assertEqual(self.tasks("land", "--asks", "1").strip(), "yes")
        self.env["NIGHTDRIVE_TASK"] = "1"
        self.assertEqual(self.tasks("land", "--asks", "#1").strip(), "no")
        self.env["NIGHTDRIVE_TASK"] = "2"
        self.assertEqual(self.tasks("land", "--asks", "1").strip(), "yes")

    def test_unland_reverts_and_keeps_what_came_after(self):
        out = self.landed()
        self.write(self.repo / "b.txt", "later\n")
        self.commit(self.repo, "Later")
        card = self.tasks("unland", "--card", "--json", "1")
        self.assertIn("Second (#1)", card["Reverts"])
        self.assertEqual(card["From"], f"dev in {self.repo}")
        # Through the `tasks` command, as tasks_unland and tasks_land's undo run it (mcp.json): it didn't know unland,
        # and printed its usage (#4692)
        p = subprocess.run([str(HERE.parent / "bin/tasks"), "unland", "--json", "--head", out["full"][:7], "--", "1"],
                           capture_output=True, text=True, env=self.env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        done = json.loads(p.stdout)
        self.assertEqual(done["reverted"], out["commits"])
        self.assertEqual((self.repo / "a.txt").read_text(), "one\n")
        self.assertEqual((self.repo / "b.txt").read_text(), "later\n")
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%s"), "Unland #1: revert 1 commit")
        self.assertEqual(self.git(self.repo, "status", "--porcelain"), "")
        self.assertIn("no landing to take back", self.tasks("unland", "1", ok=False).stderr)

    def test_state_says_ready_landed_or_nothing(self):
        # Inbox's Land button reads it (#3971): what lands, and whether it has
        self.started()
        self.assertEqual(self.tasks("land", "--state", "--json", "1")["state"], "nothing")
        self.write(self.wt / "a.txt", "two\n")
        self.commit(self.wt, "Second (#1)")
        st = self.tasks("land", "--state", "--json", "1")
        self.assertEqual((st["state"], [c.split(" ", 1)[1] for c in st["commits"]], st["base"]), ("ready", ["Second (#1)"], "dev"))
        out = self.tasks("land", "--json", "1")
        st = self.tasks("land", "--state", "--json", "1")
        self.assertEqual((st["state"], st["landed"]), ("landed", [out["full"][:9]]))
        self.tasks("unland", "--json", "1")
        self.write(self.wt / "c.txt", "more\n")
        self.commit(self.wt, "Third (#1)")
        self.assertEqual(self.tasks("land", "--state", "--json", "1")["state"], "ready")

    def test_a_conflicting_unland_writes_nothing(self):
        self.landed()
        self.write(self.repo / "a.txt", "three\n")
        self.commit(self.repo, "Over it")
        head = self.git(self.repo, "rev-parse", "HEAD")
        self.assertIn("conflicts with what came after it in: a.txt", self.tasks("unland", "1", ok=False).stderr)
        self.assertEqual(self.git(self.repo, "rev-parse", "HEAD"), head)
        self.assertEqual((self.repo / "a.txt").read_text(), "three\n")

    def test_two_landings_go_newest_first(self):
        self.landed()
        self.write(self.wt / "c.txt", "more\n")
        self.commit(self.wt, "Third (#1)")
        self.assertTrue(self.tasks("land", "--json", "1")["landed"])
        out = self.tasks("unland", "--json", "1")
        self.assertEqual([c.split(" ", 1)[1] for c in out["reverted"]], ["Third (#1)", "Second (#1)"])
        self.assertEqual(len(out["commits"]), 2)
        self.assertFalse((self.repo / "c.txt").exists())
        self.assertEqual((self.repo / "a.txt").read_text(), "one\n")

    def waiting(self):
        """Task 1's row in `list --json`: to_land and land_word while its branch waits"""
        rows = self.tasks("list", "--json", "--view", "all")["tasks"]
        return next(r for r in rows if r["number"] == 1)

    def test_a_branch_waits_in_needs_you_until_the_users_land(self):
        # #4066: the run ends without asking; the row says what waits, and Land leaves the task Ready
        self.started()
        self.assertNotIn("to_land", self.waiting())
        self.write(self.wt / "a.txt", "two\n")
        self.commit(self.wt, "Second (#1)")
        self.write(self.wt / "b.txt", "two\n")
        self.commit(self.wt, "Third (#1)")
        row = self.waiting()
        self.assertEqual((row["to_land"], row["land_word"]), (2, "Vie deviin"))
        # Its last commit's time, ms: when it began to wait, for Needs you's order (#4083)
        self.assertLess(abs(row["land_at"] / 1000 - time.time()), 600)
        self.tasks("edit", "--waiting", "Try or Vie deviin", "1")
        out = self.tasks("land", "--json", "--ready", "1")
        self.assertTrue(out["landed"] and out["ready"])
        self.assertEqual((self.repo / "b.txt").read_text(), "two\n")
        row = self.waiting()
        self.assertEqual((row.get("to_land"), row["ready"], row["waiting"], row["done"]), (None, True, "", False))

    def test_landed_its_ready_keeps_its_place_in_needs_you(self):
        # #4195: Needs you lists the oldest arrival first; landing made the task Ready as of now, so its row dropped to
        # the bottom as Done took Land's place. Its Ready is as old as its wait to land: the branch's last commit,
        # read before the rebase restamps it, the earlier than its waiting (now)
        self.started()
        self.write(self.wt / "a.txt", "two\n")
        self.env["GIT_COMMITTER_DATE"] = "2026-11-30T09:00:00Z"
        try:
            self.commit(self.wt, "Second (#1)")
        finally:
            del self.env["GIT_COMMITTER_DATE"]
        self.tasks("edit", "--waiting", "Try or Vie deviin", "1")
        self.assertEqual(self.waiting()["land_at"], 1_796_029_200_000)
        self.assertTrue(self.tasks("land", "--json", "--ready", "1")["landed"])
        row = self.waiting()
        self.assertEqual((row["ready"], row["ready_at"]), (True, "20261130T090000Z"))

    def test_a_branch_of_documentation_alone_has_no_try(self):
        # #4187: Land still, but Try would only open a terminal with nothing in it to try
        self.started()
        (self.wt / "docs").mkdir()
        self.write(self.wt / "docs/how.md", "How\n")
        self.write(self.wt / "README.md", "More\n")
        self.commit(self.wt, "Docs (#1)")
        row = self.waiting()
        self.assertEqual((row["to_land"], row["to_try"]), (1, False))
        self.write(self.wt / "a.txt", "two\n")
        self.commit(self.wt, "Code (#1)")
        self.assertEqual((self.waiting()["to_land"], self.waiting()["to_try"]), (2, True))

    def test_a_done_task_or_one_with_nothing_new_doesnt_wait(self):
        self.started()
        self.write(self.wt / "a.txt", "two\n")
        self.commit(self.wt, "Second (#1)")
        self.tasks("done", "--anyway", "1")      # it asks first (#4700): worktree_test's own
        self.assertNotIn("to_land", self.waiting())

    def other_repo(self):
        """A second repo on main, with task 1's worktree in it too, as #4198's run made one in nightdrive-companion"""
        other = self.home / "companion"
        other.mkdir()
        self.git(other, "init", "-q", "-b", "main")
        self.write(other / "c.txt", "one\n")
        self.commit(other, "First")
        wt = self.wt.parent / "companion-1"
        self.git(other, "worktree", "add", "-q", "-b", "task/1", str(wt), "main")
        self.write(wt / "c.txt", "two\n")
        self.commit(wt, "Companion (#1)")
        return other, wt

    def test_a_task_in_two_repos_has_a_land_for_each(self):
        # #4212: #4198's page said "Vie main-haaraan" (the companion's branch) and its press landed dotfiles' branch,
        # which had landed already: "task/4198 has nothing that dev doesn't have"
        self.started()
        self.write(self.wt / "a.txt", "two\n")
        self.commit(self.wt, "Dotfiles (#1)")
        other, _ = self.other_repo()
        self.tasks("folder", "--json", "--land-word", "Julkaise", "Nightdrive")   # the project's own repo's only
        row = self.waiting()
        self.assertEqual([(x["repo"], x["land_word"], x["to_land"]) for x in row["lands"]],
                         [("companion", "Vie main-haaraan · companion", 1), ("dotfiles", "Julkaise · dotfiles", 1)])
        # Done asks about both, each with its repo (#4700): the window from held, a terminal and Companion from waits
        self.assertEqual([x["held"] for x in row["lands"]], ["1 commit not in main of companion", "1 commit not in dev of dotfiles"])
        self.assertEqual(sorted(self.tasks("show", "--json", "1")["waits"]),
                         ["1 commit not in dev of dotfiles", "1 commit not in main of companion"])
        self.assertEqual(self.tasks("land", "--state", "--json", "--repo", "companion", "1")["base"], "main")
        out = self.tasks("land", "--json", "--ready", "--repo", "dotfiles", "1")
        self.assertEqual((out["landed"], out["repo"], out["base"]), (True, "dotfiles", "dev"))
        self.assertEqual((self.repo / "a.txt").read_text(), "two\n")
        # The landed repo's button is gone; the other names its repo still, as the task has a worktree in both
        row = self.waiting()
        self.assertEqual([(x["repo"], x["land_word"]) for x in row["lands"]], [("companion", "Vie main-haaraan · companion")])
        self.assertEqual(row["land_word"], "Vie main-haaraan · companion")
        st = self.tasks("land", "--state", "--json", "--repo", "dotfiles", "1")
        self.assertEqual((st["state"], st["repo"]), ("landed", "dotfiles"))
        # Land without a repo, as before (Ctrl L, an old button): the one that still waits, not the landed one
        out = self.tasks("land", "--json", "1")
        self.assertEqual((out["landed"], out["repo"], out["base"]), (True, "companion", "main"))
        self.assertEqual((other / "c.txt").read_text(), "two\n")
        self.assertNotIn("to_land", self.waiting())
        self.assertIn("no worktree of elsewhere", self.tasks("land", "--repo", "elsewhere", "1", ok=False).stderr)

    def test_the_users_land_on_a_conflict_tells_its_session(self):
        log = self.started()[1] and self.home / "calls.jsonl"
        self.write(self.wt / "a.txt", "mine\n")
        self.commit(self.wt, "Mine (#1)")
        self.write(self.repo / "a.txt", "theirs\n")
        self.commit(self.repo, "Theirs")
        err = self.tasks("land", "--ready", "1", ok=False).stderr
        self.assertIn("Its session resolves it and lands it", err)
        self.until(lambda: "Vie deviin button stopped" in self.tasks("thread", "1")
                   or "Vie deviin button stopped" in log.read_text())
        self.assertFalse(self.waiting()["ready"])


if __name__ == "__main__":
    unittest.main()
