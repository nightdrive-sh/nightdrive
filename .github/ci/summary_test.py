"""The CI run's summary: each kind of red named, the unsteady apart, and a part without a report never passed over (#6211).

Run through .github/ci/check.py --test .github/ci/summary_test.py."""
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check  # noqa: E402
import summary  # noqa: E402


def part(ok=True, **more):
    return {"ok": ok, "problems": [], "files": 3, **more}


def test(name, **more):
    return {"file": name, "output": "why", **more}


class Summary(unittest.TestCase):
    def page(self, **reports):
        return summary.page(reports, sorted(reports))

    def test_green(self):
        table, outputs = self.page(a=part(), b=part())
        self.assertEqual((table.strip(), outputs), ("### Green: 6 test files in 2 parts", ""))

    def test_unsteady_is_green_and_named_with_its_output(self):
        table, outputs = self.page(a=part(unsteady=[test("x_test.py", changed=False)]))
        self.assertIn("### Green: 3 test files in 1 parts; unsteady 1", table)
        self.assertIn("| 🟡 | Unsteady | x_test.py | a |", table)
        self.assertIn("<pre>why</pre>", outputs)

    def test_each_red_kind_is_named_above_the_unsteady(self):
        table, _ = self.page(
            a=part(False, unsteady=[test("u_test.py", changed=False), test("n_test.py", changed=True)]),
            b=part(False, failed=[test("f_test.py", tries=2)], cut=["c_test.py"], unbegun=4),
            c=part(False, problems=["shellcheck"]))
        for row in ("Unsteady, new or changed in this push | n_test.py | a", "Failed twice | f_test.py | b",
                    "No result | c_test.py was running when its part was cut short | b", "No result | 4 files not begun | b",
                    "Check | shellcheck | c"):
            self.assertIn(f"| 🔴 | {row} |", table)
        self.assertTrue(table.startswith("### Red: "))
        self.assertLess(table.rindex("🔴"), table.index("🟡"))

    def test_a_part_without_a_report_or_a_reason_is_red(self):
        table, _ = summary.page({"a": part(False)}, ["a", "b"])
        self.assertIn("| 🔴 | Check | it failed without saying why: see its log | a |", table)
        self.assertIn("| 🔴 | No result | it left no report", table)

    def test_never_green_over_a_red_run(self):
        table, _ = summary.page({"a": part()}, ["a"], "failure")
        self.assertTrue(table.startswith("### Red: "), table)
        self.assertIn("GitHub says of the parts: failure", table)

    def test_many_outputs_leave_the_page_under_githubs_limit(self):
        many = [test(f"{n}_test.py", tries=2) | {"output": "<ä" * 4000} for n in range(300)]
        table, outputs = self.page(a=part(False, failed=many))
        self.assertLess(len((table + outputs).encode()), 1 << 20)
        self.assertIn("299_test.py", table)
        self.assertIn("The rest of the outputs", outputs)
        self.assertEqual(outputs.count("<details>"), outputs.count("</details>"))

    def test_what_a_test_prints_stays_text(self):
        _, outputs = self.page(a=part(False, failed=[test("f_test.py", tries=2) | {"output": "\x1b[31m</pre><b>x"}]))
        self.assertIn("<pre>&lt;/pre&gt;&lt;b&gt;x</pre>", outputs)

    def test_the_parts_are_ci_ymls(self):
        """Every part of the matrix, by the name check.py writes in its report"""
        with open(summary.WORKFLOW) as fh:
            self.assertEqual(len(summary.expected()), len(re.findall(r"^\s+- \{ part:", fh.read(), re.M)))
        self.assertIn("scripts and secrets", summary.expected())

    def test_the_reports_are_found_as_they_are_downloaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            for n, name in enumerate(("tests 1/2", "tests 2/2")):
                os.mkdir(os.path.join(tmp, f"result-{n}"))
                check.write_report(os.path.join(tmp, f"result-{n}", "ci-result.json"), name, {"problems": []}, True)
            self.assertEqual(sorted(summary.read(tmp)), ["tests 1/2", "tests 2/2"])
            json.dumps(summary.read(tmp))


if __name__ == "__main__":
    unittest.main()
