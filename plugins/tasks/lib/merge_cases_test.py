#!/usr/bin/env python3
"""merge.py against the Hub's shared cases (its tests/cases/tasks_merge.json, #3401): the iOS app's TaskMerge.swift
runs the same file, so the two can't drift apart. Needs the Hub's checkout (~/Projects/nightdrive-hub, or
NIGHTDRIVE_HUB_SRC) and skips itself without one, as in CI, where merge_test.py covers merge.py on its own.

    .github/ci/check.py --test plugins/tasks/lib/merge_cases_test.py
"""
import json
import os
import sys
import time
import unittest
from pathlib import Path

# The cases' times in a note are local: read in UTC, as the Swift runner does
os.environ["TZ"] = "UTC"
time.tzset()

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ics import Task, unfold  # noqa: E402
from merge import merge  # noqa: E402

SRC = Path(os.environ.get("NIGHTDRIVE_HUB_SRC") or Path.home() / "Projects/nightdrive-hub")
CASES = SRC / "tests/cases/tasks_merge.json"


def problems(case, result):
    """What in merge()'s result differs from the case's expect, as lines to read"""
    want = case["expect"]
    if want is None:
        return [] if result is None else ["merged, but the case says it can't be"]
    if result is None:
        return ["couldn't merge"]
    if want.get("theirs"):
        return [] if result.text == case["theirs"] else ["not the Hub's file as it is"]
    out = []
    task = Task(result.text)
    for name, value in want.get("fields", {}).items():
        got = task.get(name) if task.line(name) else None
        if got != value:
            out.append("%s: want %r, got %r" % (name, value, got))
    if result.lost != want.get("lost", []):
        out.append("lost: want %r, got %r" % (want.get("lost"), result.lost))
    lines = unfold(result.text)
    out += ["missing line %r" % l for l in want.get("contains", []) if l not in lines]
    out += ["unwanted line %r" % l for l in want.get("lacks", []) if l in lines]
    return out


@unittest.skipUnless(CASES.is_file(), "needs the Hub's checkout (%s or NIGHTDRIVE_HUB_SRC)" % SRC)
class SharedCases(unittest.TestCase):
    def test_cases(self):
        cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
        self.assertGreater(len(cases), 10)
        for case in cases:
            with self.subTest(case["name"]):
                result = merge(case["base"], case["mine"], case["theirs"], case["here"])
                self.assertEqual(problems(case, result), [])


if __name__ == "__main__":
    unittest.main()
