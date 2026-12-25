"""Every app's load within its budget (bench-budget.json, #5925), and that a costly one is found.

# verify-scans: config/hypr/scripts/bench-budget.json
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import bench_apps  # noqa: E402
import bench_budget  # noqa: E402

ROOT = os.path.normpath(os.path.join(HERE, "../../.."))


@unittest.skipUnless(shutil.which("qs"), "Quickshell is not installed")
class Budget(unittest.TestCase):
    def test_apps(self):
        found = bench_budget.check(ROOT, {n: os.path.relpath(f, ROOT) for n, f in bench_apps.apps(ROOT).items()})
        self.assertEqual(found, [], "\n".join(found))

    def test_a_costly_one_is_found(self):
        line = bench_budget.over(ROOT, "tasks", "plugins/tasks/app", {"tasks": 0.5})
        self.assertIn("tasks: loading it costs", line)

    def test_one_that_does_not_load_says_why(self):
        with tempfile.TemporaryDirectory() as home:
            os.mkdir(os.path.join(home, "app"))
            with open(os.path.join(home, "app/shell.qml"), "w") as f:
                f.write("import Quickshell\nShellRoot { nothing: 1 }\n")
            with self.assertRaisesRegex(RuntimeError, "nothing"):
                bench_budget.load(os.path.join(home, "app"), home)

    def test_a_load_that_fails_is_a_finding(self):
        with mock.patch.object(bench_budget, "load", side_effect=RuntimeError("No PanelWindow backend loaded.")):
            self.assertIn("STAND_INS", bench_budget.over(ROOT, "text", "plugins/text/app", {}))


class Lines(unittest.TestCase):
    def test_every_line_is_an_app(self):
        self.assertEqual(sorted(set(bench_budget.budgets()) - set(bench_apps.apps(ROOT))), [])


if __name__ == "__main__":
    unittest.main()
