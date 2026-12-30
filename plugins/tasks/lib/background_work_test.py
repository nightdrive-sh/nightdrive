#!/usr/bin/env python3
"""What Claude runs in the background and whether its task waits for that (#6345, background_work.py): run with
`.github/ci/check.py --test plugins/tasks/lib/background_work_test.py`. An agent holds the task out of Needs you as long
as it runs; commands alone only until the youngest has run 30 min, as a local server never ends."""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))   # python3 -I leaves the script's folder out

import background_work as bw  # noqa: E402

MIN = 60_000


def given(kind, at, text="Run"):
    return {"task_id": "b1", "task_type": kind, "description": text, "start_time": at}


class Works(unittest.TestCase):
    def test_shown_in_one_short_line(self):
        works = bw.shown([given("local_agent", 5, "Review the diff"), given("local_bash", 6, "\n  cat > x <<E\nlong\nE"),
                          given("local_bash", 7, "x" * 300), {"task_id": "b9"}, "?"])
        self.assertEqual([(w["agent"], w["at"]) for w in works], [(True, 5), (False, 6), (False, 7), (False, 0)])
        self.assertEqual([w["text"] for w in works], ["Review the diff", "cat > x <<E…", "x" * bw.TEXT + "…", "b9"])
        self.assertEqual(bw.shown(None), [])

    def test_commands_wait_until_the_youngest_is_30_min_old(self):
        works = bw.shown([given("local_bash", 1), given("local_bash", 10 * MIN)])
        self.assertTrue(bw.waits(works, 40 * MIN - 1))
        self.assertFalse(bw.waits(works, 40 * MIN))
        self.assertEqual(bw.limit(works), 40 * MIN)

    def test_an_agent_has_no_limit(self):
        works = bw.shown([given("local_bash", 1), given("local_agent", 1)])
        self.assertTrue(bw.waits(works, 10_000 * MIN))
        self.assertEqual(bw.limit(works), 0)

    def test_words(self):
        a, c = given("local_agent", 1), given("local_bash", 1)
        self.assertEqual([bw.words(bw.shown(w)) for w in ([a], [c, c], [a, a, c])],
                         ["Waiting for an agent", "Waiting for 2 commands", "Waiting for 2 agents and a command"])

    def test_nothing_or_an_unknown_start_holds_nothing(self):
        self.assertFalse(bw.waits([]))
        self.assertFalse(bw.waits(bw.shown([given("local_bash", None)])))


if __name__ == "__main__":
    unittest.main()
