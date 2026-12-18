#!/usr/bin/env python3
"""The library's groups (#5455): prints put in a group and taken out, a group renamed and taken apart, found by any case or
its slug, and what `groups` says of each (parts, printed, time): `.github/ci/check.py --test plugins/forge/lib/groups_test.py`."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import groups  # noqa: E402
import library  # noqa: E402

COMMAND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "nightforge")


class Groups(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["FORGE_LIBRARY"] = os.path.join(self.tmp.name, "Prints")
        self.addCleanup(os.environ.pop, "FORGE_LIBRARY")
        self.lid = self.add("Alch Case 4x3 - lid, left", 1, slice=self.sliced(3600))
        self.base = self.add("Alch Case 4x3 - base, left", 2, slice=self.sliced(1800))
        self.lock = self.add("Alch Case - locks", 3)
        self.hook = self.add("Hook", 4)

    @staticmethod
    def sliced(seconds):
        return {"seconds": seconds, "grams": 10, "layers": 50, "warnings": []}

    def add(self, name, added, **data):
        with library.new(name) as p:
            # What `list --json` reads of every print (cli.public)
            p.data.update(added=added, model="a.stl", models=["a.stl"], material="pla", copies=1, max_copies=4,
                          size=[10, 10, 10], settings={}, changes=[], **data)
        return p

    def reload(self, p):
        return library.load(p.folder)

    def test_put_and_found_by_any_case(self):
        name, was = groups.put([self.lid, self.base], "  Alch  Case 4x3 ")
        self.assertEqual((name, was), ("Alch Case 4x3", {self.lid.id: "", self.base.id: ""}))
        self.assertEqual(groups.name_of(self.reload(self.lid)), "Alch Case 4x3")
        # Another part joins it, whatever its letters' case: its spelling stays the group's
        name, _ = groups.put([self.lock], "alch case 4X3")
        self.assertEqual(name, "Alch Case 4x3")
        self.assertEqual(groups.find("alch-case-4x3")["parts"], [self.lock.id, self.base.id, self.lid.id])
        self.assertIsNone(groups.find("Hook"))
        # In the library's order: where its latest added part is
        self.assertEqual([g["name"] for g in groups.all_groups()], ["Alch Case 4x3"])
        with self.assertRaisesRegex(library.LibraryError, "needs a name"):
            groups.put([self.hook], "  ")

    def test_moved_to_another_group_says_where_it_was(self):
        groups.put([self.lid, self.base], "Case")
        _, was = groups.put([self.base], "Other")
        self.assertEqual(was, {self.base.id: "Case"})
        self.assertEqual(groups.find("Case")["parts"], [self.lid.id])

    def test_taken_out_and_apart(self):
        groups.put([self.lid, self.base, self.lock], "Case")
        self.assertEqual(groups.take_out([self.lock, self.hook]), {self.lock.id: "Case"})
        name, was = groups.ungroup("case")
        self.assertEqual((name, sorted(was)), ("Case", sorted([self.lid.id, self.base.id])))
        self.assertEqual(groups.all_groups(), [])
        # The prints stay
        self.assertEqual(len(library.all_projects()), 4)
        with self.assertRaisesRegex(library.LibraryError, "no such group"):
            groups.ungroup("Case")

    def test_renamed(self):
        groups.put([self.lid, self.base], "Case")
        groups.put([self.hook], "Hooks")
        self.assertEqual(groups.rename("case", "Alch Case 4x3"), ("Case", "Alch Case 4x3"))
        self.assertEqual(groups.name_of(self.reload(self.base)), "Alch Case 4x3")
        with self.assertRaisesRegex(library.LibraryError, "by that name already"):
            groups.rename("Alch Case 4x3", "hooks")
        # Only its letters' case changed is the same group, renamed
        self.assertEqual(groups.rename("Alch Case 4x3", "ALCH case 4x3")[1], "ALCH case 4x3")

    def test_summary(self):
        groups.put([self.lid, self.base, self.lock], "Case")
        self.lid.started({"material": "pla"})
        self.lid.ended("done", 3500)
        self.base.started({"material": "pla"})
        self.base.ended("failed", 60)
        projects = library.all_projects()
        g = groups.summary(groups.find("Case"), projects, {})
        self.assertEqual((g["printed"], g["seconds"], g["unsliced"], len(g["parts"])), (1, 5400, 1, 3))
        # A part printed on a plate with others counts as printed too
        g = groups.summary(groups.find("Case"), projects, {self.lock.id: {"result": "done"}})
        self.assertEqual(g["printed"], 2)

    def test_commands(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}
        env["HOME"] = self.tmp.name

        def forge(*args):
            r = subprocess.run([COMMAND, *args], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout) if "--json" in args else r.stdout

        self.assertEqual(forge("group", "Case", "lid", "base", "--json")["parts"], [self.lid.id, self.base.id])
        listed = {p["id"]: p["group"] for p in forge("list", "--json")}
        self.assertEqual(listed[self.lid.id], "Case")
        self.assertIsNone(listed[self.hook.id])
        self.assertIn("Case:\n  " + self.base.id, forge("list"))
        self.assertEqual(forge("group", "case", "--name", "Alch Case", "--json")["name"], "Alch Case")
        self.assertEqual([g["name"] for g in forge("groups", "--json")], ["Alch Case"])
        self.assertEqual(forge("ungroup", "--print", "lid", "--json")["was"], {self.lid.id: "Alch Case"})
        self.assertEqual(forge("ungroup", "Alch Case", "--json")["groups"], ["Alch Case"])
        self.assertEqual(forge("groups", "--json"), [])
        # A name no group has any more is an error, not a print found by a part of its name (the review's #1)
        forge("group", "Hooks", "hook", "--json")
        r = subprocess.run([COMMAND, "ungroup", "Hoo", "--json"], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertIn("no such group", r.stderr)
        self.assertEqual(forge("groups", "--json")[0]["name"], "Hooks")
        # The window's ids are exact: one gone doesn't match another print by its name
        r = subprocess.run([COMMAND, "group", "--id", "Case", "lid-2", "--json"], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertIn("no such print", r.stderr)
        self.assertEqual(forge("group", "--id", "--json", "--", "Case", self.lid.id)["parts"], [self.lid.id])


if __name__ == "__main__":
    unittest.main()
