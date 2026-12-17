#!/usr/bin/env python3
"""The line under a row's title (#4295): `.github/ci/check.py --test plugins/tasks/lib/subline_test.py`.
app/Status.js's subline() leaves out a run's closing "✅ Valmis: #N", which the row's state already says, and shows the
line before it in that reply (list --json's last_before), else the note's first; work.last_lines() gives both lines."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# -I leaves the test's own folder off the path: archive_test runs Status.js under Node
sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_test import NODE, status  # noqa: E402

NOTE = "# Heading\nThe note's words"


def subline(last, before="", live=None, note=NOTE, waiting=""):
    task = {"last": last, "last_before": before, "note": note, "waiting": waiting, "done": False}
    return status([["subline", task, {"last": last if live is None else live}]])[0]


@unittest.skipUnless(NODE, "needs node to run app/Status.js")
class Subline(unittest.TestCase):
    def test_closing_line_gives_the_one_before(self):
        for last in ("✅ Valmis: #4295", "✅ Valmis: #12.", "Valmis: #7", "✅Valmis #3", "  ✅ Valmis: #1  ", "✅ #9 valmis", "✅"):
            self.assertEqual(subline(last, "Committed 1a2b3c on task/4295."), "Committed 1a2b3c on task/4295.", last)

    def test_closing_line_without_one_before_gives_the_note(self):
        self.assertEqual(subline("✅ Valmis: #4295"), "Heading")
        self.assertEqual(subline("✅ Valmis: #4295", note=""), "")

    def test_what_is_left_of_a_closing_line_shows(self):
        # A run's own form (#4295, Jari's picture): the mark, word and number go, what it says stays
        self.assertEqual(subline("✅ #4291 valmis: vastausluonnos odottaa", "before"), "Vastausluonnos odottaa")
        self.assertEqual(subline("✅ Valmis: #12 – viety deviin", "before"), "Viety deviin")
        self.assertEqual(subline("✅ #7 valmis.", "before"), "before")
        self.assertEqual(subline("✅ Talked it over", "before"), "Talked it over")

    def test_other_lines_stay(self):
        for last in ("#12 is blocked on the Hub", "Valmistelin muutoksen", "Reading Mail's sync code"):
            self.assertEqual(subline(last, "before"), last)

    def test_a_newer_live_line_doesnt_take_an_old_before(self):
        # A terminal's live line, newer than the task's: its line before isn't known, so the note
        self.assertEqual(subline("Something else", "before", live="✅ Valmis: #9"), "Heading")

    def test_waiting_first(self):
        self.assertEqual(subline("✅ Valmis: #1", "before", waiting="Commit it?"), "Commit it?")


class LastLines(unittest.TestCase):
    def test_last_and_before_from_the_last_reply(self):
        with tempfile.TemporaryDirectory() as home:
            os.environ["HOME"] = home
            os.environ["XDG_STATE_HOME"] = os.path.join(home, "state")
            import work
            sid = "0d0d0d0d-1111-2222-3333-444444444444"
            folder = Path(home) / ".claude/projects/-home-x"
            folder.mkdir(parents=True)
            said = lambda text: json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})
            (folder / f"{sid}.jsonl").write_text(said("Earlier.") + "\n" + said("Did it.\n\nCommitted abc.\n✅ Valmis: #1") + "\n")
            orig = work.transcript
            work.transcript = lambda s: str(folder / f"{s}.jsonl") if s == sid else ""
            try:
                self.assertEqual(work.last_lines({work.SESSION: sid}), ("✅ Valmis: #1", "Committed abc."))
                self.assertEqual(work.last_line({work.SESSION: sid}), "✅ Valmis: #1")
                self.assertEqual(work.last_lines({}), ("", ""))
            finally:
                work.transcript = orig


if __name__ == "__main__":
    unittest.main()
