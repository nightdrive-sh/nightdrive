#!/usr/bin/env python3
"""hub_merge.py against the Hub's shared cases (its tests/cases/inbox_merge.json, #4075): the iOS app's port of the
merge runs the same file, so the two can't drift apart. Needs the Hub's checkout (~/Projects/nightdrive-hub, or
NIGHTDRIVE_HUB_SRC) and skips itself without one, as in CI, where hub_merge_test.py covers hub_merge.py on its own.

    .github/ci/check.py --test config/inbox/hub_merge_cases_test.py
"""
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import hub_merge  # noqa: E402

SRC = Path(os.environ.get("NIGHTDRIVE_HUB_SRC") or Path.home() / "Projects/nightdrive-hub")
CASES = SRC / "tests/cases/inbox_merge.json"


@unittest.skipUnless(CASES.is_file(), f"no Hub checkout with {CASES}")
class SharedCasesTest(unittest.TestCase):
    def test_cases(self):
        cases = json.loads(CASES.read_text())["cases"]
        self.assertTrue(cases)
        for case in cases:
            with self.subTest(case["name"]):
                out = hub_merge.merge(*(case[k].encode() for k in ("base", "mine", "theirs")))
                self.assertEqual(None if out is None else json.loads(out), case["expect"])


if __name__ == "__main__":
    unittest.main()
