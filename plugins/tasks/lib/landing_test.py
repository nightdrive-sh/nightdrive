#!/usr/bin/env python3
"""Landing asked once, and taken back (#3921, landing.py): run with `.github/ci/check.py --test
plugins/tasks/lib/landing_test.py`. A run's first prompt asks Try or Land in its thread, or lands by itself where the
project's Land is auto; tasks_land asks on the card only for another task's branch; `tasks unland` reverts a task's
landings in its checkout's branch, keeping what came after, and stops on a conflict with nothing written."""

import shutil
import sys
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

    def test_the_first_prompt_asks_once_or_lands_by_itself(self):
        _, call = self.started()
        self.assertIn("AskUserQuestion, options Try (you run `tasks try 1`", call["argv"][-1])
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
        self.assertIn('that option reads "Vie deviin" when you ask in Finnish, "Land in dev" in English',
                      call["argv"][-1])
        out = self.tasks("folder", "--json", "--land-word", "  Julkaise ", "Nightdrive")
        self.assertEqual((out["land_word"], out["base"]), ("Julkaise", "dev"))
        self.tasks("add", "--list", "Nightdrive", "--", "Another")
        log = self.fake_claude()
        self.tasks("start", "--json", "2")
        prompt = self.calls(log, 2)[1]["argv"][-1]
        self.assertIn('that option reads "Julkaise".', prompt)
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
        done = self.tasks("unland", "--json", "--head", out["full"][:7], "1")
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


if __name__ == "__main__":
    unittest.main()
