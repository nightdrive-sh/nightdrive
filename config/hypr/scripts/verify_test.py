"""Tests for nightdrive verify's choice of tests (#3964): a change runs its own tests, not half the suite.

The script is loaded as a module (it has no .py). Only related_tests and area are tested: the checks it runs are
check.py's and the sandbox's own, tested there.
"""
import importlib.machinery
import importlib.util
import os
import shutil
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify")
_loader = importlib.machinery.SourceFileLoader("verify", SCRIPT)
verify = importlib.util.module_from_spec(importlib.util.spec_from_loader("verify", _loader))
_loader.exec_module(verify)

TESTS = {
    "plugins/tasks/lib/cli_test.py": "import cli\n",
    "plugins/tasks/lib/pin_test.py": "from pin import x\n",
    "plugins/mail/lib/cli_test.py": "import cli\n",
    "config/hypr/scripts/arrange_layout_test.py": "SCRIPT = 'arrange-layout'\n",
    "config/hypr/scripts/other_test.py": "runs scripts/arrange-layout and says verify\n",
    "config/inbox/store_test.py": "nothing\n",
}


class RelatedTestsTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        for path, text in TESTS.items():
            os.makedirs(os.path.join(self.root, os.path.dirname(path)), exist_ok=True)
            with open(os.path.join(self.root, path), "w") as f:
                f.write(text)

    def related(self, *files):
        return verify.related_tests(self.root, list(files), sorted(TESTS))

    def test_a_changed_test_runs(self):
        self.assertEqual(self.related("config/inbox/store_test.py"), ["config/inbox/store_test.py"])

    def test_a_common_name_only_in_its_own_area(self):
        # cli.py in Tasks is Tasks' cli: Mail's cli_test.py imports a cli of its own
        self.assertEqual(self.related("plugins/tasks/lib/cli.py"), ["plugins/tasks/lib/cli_test.py"])

    def test_an_import_counts(self):
        self.assertIn("plugins/tasks/lib/pin_test.py", self.related("plugins/tasks/lib/pin.py"))

    def test_a_distinctive_name_anywhere_and_its_test_beside_it(self):
        self.assertEqual(self.related("config/hypr/scripts/arrange-layout"),
                         ["config/hypr/scripts/arrange_layout_test.py", "config/hypr/scripts/other_test.py"])

    def test_a_bare_word_needs_its_folder(self):
        # "verify" in a sentence isn't this script; "scripts/verify" would be
        self.assertEqual(self.related("config/hypr/scripts/verify"), [])

    def test_docs_pick_none(self):
        self.assertEqual(self.related("plugins/tasks/README.md"), [])

    def test_area(self):
        self.assertEqual(verify.area("plugins/tasks/lib/cli.py"), "plugins/tasks")
        self.assertEqual(verify.area("config/inbox/store.py"), "config/inbox")
        self.assertEqual(verify.area("bin/nightdrive"), "bin")


if __name__ == "__main__":
    unittest.main()
