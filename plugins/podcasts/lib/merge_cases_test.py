#!/usr/bin/env python3
"""merge.py and podfeed.py against the Hub's side (#5739): its shared cases, which the iOS app runs too, and its copy of
podfeed.py, which must be the same file. Needs the Hub's checkout (~/Projects/nightdrive-hub, or NIGHTDRIVE_HUB_SRC) and
skips itself without one, as in CI, where merge_test.py covers merge.py on its own.

    .github/ci/check.py --test plugins/podcasts/lib/merge_cases_test.py
"""
import json
import os
import sys
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
import merge  # noqa: E402
import podfeed  # noqa: E402

SRC = Path(os.environ.get("NIGHTDRIVE_HUB_SRC") or Path.home() / "Projects/nightdrive-hub")
CASES = SRC / "tests/cases/podcasts_merge.json"


@unittest.skipUnless(CASES.is_file(), f"no Hub checkout with {CASES}")
class SharedCasesTest(unittest.TestCase):
    def test_merges(self):
        for c in json.loads(CASES.read_text())["cases"]:
            with self.subTest(c["name"]):
                out = merge.merge(c["path"], *(None if c[k] is None else c[k].encode() for k in ("base", "mine", "theirs")))
                self.assertEqual(None if out is None else json.loads(out), c["expect"])

    def test_ids(self):
        for c in json.loads(CASES.read_text())["ids"]:
            self.assertEqual((podfeed.feed_url(c["given"]), podfeed.feed_id(c["address"]) if c["address"] else ""),
                             (c["address"], c["id"]))

    def test_the_parser_is_the_hubs(self):
        self.assertEqual((LIB / "podfeed.py").read_bytes(), (SRC / "hub/podcasts/feed.py").read_bytes(),
                         "change both together")


if __name__ == "__main__":
    unittest.main()
