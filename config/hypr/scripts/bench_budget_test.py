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


class Again(unittest.TestCase):
    """One found over is measured again, and what it then says is of all its loads (#6053)"""

    def over(self, *rounds):
        """The finding for loads that come out like this, and how many were asked for"""
        asked, left = [], [(100, 100 * r) for r in rounds]

        def pairs(_root, _folder, n):
            asked.append(n)
            return [left.pop(0) for _ in range(n)]
        with mock.patch.object(bench_budget, "pairs", pairs):
            return bench_budget.over(ROOT, "files", "plugins/files/app", {"files": 2.4}), asked

    def test_within_it_is_loaded_no_more(self):
        self.assertEqual(self.over(2.1, 2.3), (None, [2]))

    def test_a_chance_one_comes_back_under(self):
        self.assertEqual(self.over(2.5, 2.6, 2.1, 2.2, 2.0, 2.3, 2.1, 2.2), (None, [2, 6]))

    def test_a_real_one_stays_over_and_shows_its_loads(self):
        line, asked = self.over(*[2.9, 3.1] * 5, 2.2, 2.3, 3.0, 3.0)    # two quick loads don't hide it
        self.assertEqual(asked, [2, 6, 6])
        self.assertIn("files: loading it costs 2.95 × kit-example, its budget is 2.40", line)
        self.assertIn("2.90 3.10", line)

    def test_a_quick_load_of_the_reference_alone_is_no_slowdown(self):
        # As in CI: cheapest over cheapest says 2.6 here, though the app costs 2.0
        self.assertAlmostEqual(bench_budget.cost([(100, 205), (100, 200), (77, 200), (100, 201), (100, 200)]), 2.01)


class Lines(unittest.TestCase):
    def test_every_line_is_an_app(self):
        self.assertEqual(sorted(set(bench_budget.budgets()) - set(bench_apps.apps(ROOT))), [])


if __name__ == "__main__":
    unittest.main()
