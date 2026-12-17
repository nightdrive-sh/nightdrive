"""Notes' rules for the Hub (hub_rules.py): what travels, a rename known again, a conflict's copy; and new_path's names
that differ only by case.

    .github/ci/check.py --test plugins/notes/lib/hub_rules_test.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = tempfile.mkdtemp(prefix="notes-hub-")
os.environ["NOTES_DIR"] = ROOT
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hub_rules  # noqa: E402
import store  # noqa: E402

OLD = b"# Plan\n\nBuy milk\n"


class Rules(unittest.TestCase):
    def test_what_travels(self):
        self.assertTrue(hub_rules.accept("Plan.md"))
        self.assertTrue(hub_rules.accept("Work/Deep/cat.PNG"))
        self.assertFalse(hub_rules.accept("Work/report.pdf"))
        self.assertFalse(hub_rules.accept(".git/HEAD.md"))
        self.assertFalse(hub_rules.accept("Work/.Plan.md"))

    def test_same_note_under_another_name(self):
        self.assertTrue(hub_rules.same("Plan.md", OLD, OLD, "Work/Plan.md"))
        self.assertTrue(hub_rules.same("Plan.md", OLD, b"# Shopping\n\nBuy milk\n", "Shopping.md"))
        self.assertFalse(hub_rules.same("Plan.md", OLD, b"# Plan\n\nBuy bread\n", "Plan 2.md"))
        # Only a heading: says nothing about which note it is
        self.assertFalse(hub_rules.same("A.md", b"# A\n", b"# B\n", "B.md"))
        self.assertFalse(hub_rules.same("a.png", b"x", b"x", "a.md"))

    def test_moved_prefers_the_same_folder_and_bytes(self):
        files = {"Other/Plan.md": OLD, "Shopping.md": b"# Shopping\n\nBuy milk\n", "Note.md": b"# Note\n\nelse\n"}
        pick = hub_rules.moved("Plan.md", OLD, list(files), files.__getitem__)
        self.assertEqual(pick, "Shopping.md")
        pick = hub_rules.moved("Plan.md", OLD, ["Other/Plan.md", "Note.md"], files.__getitem__)
        self.assertEqual(pick, "Other/Plan.md")
        self.assertIsNone(hub_rules.moved("Plan.md", OLD, ["Note.md"], files.__getitem__))

    def test_moved_reads_no_file_of_another_kind(self):
        # The candidates may be a whole first sync's pictures (#4685)
        read = []
        files = {"a.png": b"x", "Shopping.md": OLD}
        pick = hub_rules.moved("Plan.md", OLD, list(files), lambda p: read.append(p) or files[p])
        self.assertEqual((pick, read), ("Shopping.md", ["Shopping.md"]))

    def test_carried(self):
        edit = b"# Plan\n\nBuy milk\nand bread\n"
        self.assertEqual(hub_rules.carried("Plan.md", OLD, OLD, edit), edit)
        # Retitled with the move: the edit under the new heading
        self.assertEqual(hub_rules.carried("Plan.md", OLD, b"# Shopping\n\nBuy milk\n", edit),
                         b"# Shopping\n\nBuy milk\nand bread\n")
        # Retitled on both sides: the edit's own
        both = b"# Groceries\n\nBuy milk\n"
        self.assertEqual(hub_rules.carried("Plan.md", OLD, b"# Shopping\n\nBuy milk\n", both), both)
        # Edited where it moved too: not carried, both are kept
        self.assertIsNone(hub_rules.carried("Plan.md", OLD, b"# Plan\n\nBuy eggs\n", edit))
        self.assertIsNone(hub_rules.carried("a.png", b"x", b"y", b"z"))

    def test_copy_names_and_heading(self):
        d = Path(tempfile.mkdtemp(dir=ROOT))
        rel = d.relative_to(ROOT).as_posix()
        (d / "Plan.md").write_bytes(OLD)
        first = hub_rules.copy(ROOT, rel + "/Plan.md", b"# Plan\n\nmine\n", "laptop")
        self.assertEqual(first, rel + "/Plan (laptop).md")
        self.assertEqual((d / "Plan (laptop).md").read_text(), "# Plan (laptop)\n\nmine\n")
        second = hub_rules.copy(ROOT, rel + "/Plan.md", b"# Plan\n\nagain\n", "laptop")
        self.assertEqual(second, rel + "/Plan (laptop) 2.md")
        # No heading: its title is its file name
        self.assertEqual(hub_rules.copy(ROOT, rel + "/Loose.md", b"just text\n", "laptop"), rel + "/Loose (laptop).md")
        self.assertEqual((d / "Loose (laptop).md").read_text(), "just text\n")
        self.assertEqual(hub_rules.copy(ROOT, rel + "/cat.png", b"\x89PNG", "laptop"), rel + "/cat (laptop).png")
        self.assertEqual(hub_rules.copy(ROOT, rel + "/cat.png", b"\x89PNG2", "laptop"), rel + "/cat (laptop) 2.png")

    def test_remove_takes_empty_folders(self):
        d = Path(ROOT, "Gone", "Deeper")
        d.mkdir(parents=True)
        (d / "Plan.md").write_bytes(OLD)
        hub_rules.remove(ROOT, "Gone/Deeper/Plan.md")
        self.assertFalse(Path(ROOT, "Gone").exists())
        self.assertTrue(Path(ROOT).is_dir())

    def test_new_path_takes_a_name_differing_by_case(self):
        d = Path(tempfile.mkdtemp(dir=ROOT))
        (d / "plan.md").write_text("x")
        self.assertEqual(store.new_path("Plan", d).name, "Plan 2.md")
        # A note's own file is free for it, whatever its case: "plan" retitled "Plan"
        self.assertEqual(store.new_path("Plan", d, keep=d / "plan.md").name, "Plan.md")


if __name__ == "__main__":
    unittest.main()
