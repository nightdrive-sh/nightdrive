#!/usr/bin/env python3
"""A template designed with Claude (#4626), without Claude: its folder and versions, the check a draft goes through, and
what the conversation is started with: `.github/ci/check.py --test plugins/forge/lib/design_test.py`."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cli_test  # noqa: E402
import design  # noqa: E402
import design_chat  # noqa: E402
import design_check  # noqa: E402
import templates  # noqa: E402
from own_test import CLIP, WORKS  # noqa: E402
from templates import TemplateError  # noqa: E402


class Library(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, {"FORGE_LIBRARY": tmp.name})
        env.start()
        self.addCleanup(env.stop)
        self.root = tmp.name

    def put(self, name, text, file=design.DRAFT):
        with open(os.path.join(design.folder(name), file), "w", encoding="utf-8") as f:
            f.write(text)

    def now(self, name, file=templates.FILE):
        return design.text(os.path.join(design.folder(name), file))


class Folder(Library):
    def test_named_for_what_is_asked(self):
        asked = "Teline kuulokkeille pöydän reunaan, pöytä on 28 mm paksu.\nIlman ruuveja"
        self.assertEqual(design.new(asked), "teline-kuulokkeille-poydan-reunaan")
        self.assertEqual(design.new(asked), "teline-kuulokkeille-poydan-reunaan-2")
        self.assertEqual(templates.own_templates()[0]["name"], "Teline kuulokkeille pöydän reunaan…")
        self.assertEqual(design.new("box"), "box-2")             # it would hide Forge's
        self.assertEqual(design.new("  "), "new")

    def test_a_copy_of_forges(self):
        name = design.new(source="box")
        self.assertEqual((name, design.new(source="my-box")), ("my-box", "my-box-2"))
        self.assertEqual(self.now(name), templates.source(templates.forge("box")))
        self.assertEqual(self.now(name, design.DRAFT), self.now(name))
        self.assertEqual(len(design.versions(name)), 1)

    def test_only_in_its_own_folder(self):
        design.new("clip")
        for name in ("", ".", "..", "../x", "clip/../clip", "/etc", "none"):
            with self.subTest(name), self.assertRaises(TemplateError):
                design.folder(name)

    def test_back_and_nothing_lost(self):
        name = design.new("clip")
        with self.assertRaisesRegex(TemplateError, "no version before"):
            design.back(name)
        for n in ("1", "2", "3"):
            self.put(name, n)
            design.accept(name)
        self.assertEqual([n for n, _ in design.versions(name)], [1, 2, 3])
        self.assertEqual((design.back(name), self.now(name), self.now(name, design.DRAFT)), (2, "2", "2"))
        self.assertEqual((design.back(name), self.now(name)), (3, "3"))       # again: where it was
        self.assertEqual((design.back(name, 1), self.now(name)), (1, "1"))
        with self.assertRaisesRegex(TemplateError, "no version 99"):
            design.back(name, 99)

    def test_one_changed_by_hand(self):
        name = design.new("clip")
        self.put(name, "claude's")
        design.accept(name)
        self.put(name, "by hand", templates.FILE)
        later = time.time() + 5
        os.utime(os.path.join(design.folder(name), templates.FILE), (later, later))
        design.fresh(name)
        self.assertEqual(self.now(name, design.DRAFT), "by hand")
        self.put(name, "claude's next")
        os.utime(os.path.join(design.folder(name), design.DRAFT), (later + 5, later + 5))
        design.fresh(name)
        self.assertEqual(self.now(name, design.DRAFT), "claude's next")       # in the middle of it: it stays
        design.accept(name)
        self.assertIn("by hand", [design.text(path) for _, path in design.versions(name)])

    def test_old_versions_go(self):
        name = design.new("clip")
        with mock.patch.object(design, "KEPT", 3):
            for n in range(6):
                self.put(name, str(n))
                design.accept(name)
        self.assertEqual([n for n, _ in design.versions(name)], [4, 5, 6])

    def test_rename(self):
        name = design.new("clip")
        self.assertEqual(design.rename(name, "Cable clip"), "Clip")
        self.put(name, CLIP)
        design.accept(name)
        self.assertEqual(design.rename(name, " Big  clip "), "Clip")
        self.assertEqual((templates.find(name)["name"], self.now(name)), ("Big clip", CLIP.replace("// Clip", "// Big clip", 1)))
        with self.assertRaises(TemplateError):
            design.rename(name, "  ")


class Chat(Library):
    def test_its_rules(self):
        name = design.new("clip")
        a = design_chat.argv(name, "say", ["--json", "--field=width=30", "--", "Wider", "please"])
        folder = design.folder(name)
        self.assertEqual(a[-4:], ["forge:" + os.path.realpath(folder), "--", "Wider", "please"])
        self.assertEqual((a[a.index("--dir") + 1], a[a.index("--name") + 1]), (folder, "Clip · Forge"))
        self.assertNotIn("--field=width=30", a)
        rules = a[a.index("--system") + 1]
        for said in (folder + "/draft.scad", "design check clip", "FORGE_LIBRARY='%s'" % self.root, "220 × 220", "{field}", '{"width": "30"}',
                     "no draft.scad yet", "// Print: Hook {reach} mm"):
            self.assertIn(said, rules)
        self.assertNotIn("{folder}", rules)
        self.put(name, CLIP)
        self.assertIn("the template as it is now", design_chat.system(name))

    def test_what_it_takes(self):
        name = design.new("clip")
        self.assertEqual(design_chat.argv(name, "permit", ["--json", "--answer=-1 mm", "--", "allow"])[3:],
                         ["--json", "--answer=-1 mm", "permit", design_chat.key(design.folder(name)), "--", "allow"])
        for args in (("none", "show", []), (name, "delete", [])):
            with self.assertRaises(TemplateError):
                design_chat.argv(*args)

    def test_the_example_is_there(self):
        self.assertTrue(os.path.exists(os.path.join(templates.FOLDER, design_chat.EXAMPLE + ".scad")))


@WORKS
class Check(Library):
    """With OpenSCAD itself, and without the slicer where it isn't installed."""
    def check(self, text, name=None):
        name = name or design.new("clip")
        self.put(name, text)
        return name, design_check.check(name)

    def test_one_that_passes_is_the_template(self):
        name, r = self.check(CLIP.replace("400]", "200]"))
        self.assertEqual((r["ok"], r["problems"], r["size"]), (True, [], [20, 10, 5]))
        self.assertTrue(os.path.getsize(r["picture"]))
        self.assertEqual(templates.find(name)["name"], "Clip")
        self.assertIn("the user sees it now", design_check.said(r)[0])
        # One that doesn't leaves it there
        _, r = self.check(CLIP.replace("cube([width, 10, 5])", "cube([width, 10, nope])"), name)
        self.assertFalse(r["ok"])
        self.assertIn("unknown variable 'nope'", " ".join(r["problems"]))
        self.assertNotIn("nope", self.now(name))
        self.assertIn("draft.scad", " ".join(r["problems"]))

    def test_what_is_wrong(self):
        good = CLIP.replace("400]", "200]")
        for said, text in (("line 3", good.replace("// Icon", "// Ikon")),
                           ("no icon paperklip", good.replace("paperclip", "paperklip")),
                           ("Width at 400: 400 × 10 × 5 mm is too big", CLIP),
                           ("too long over its field", good.replace("(mm)", "(mm, the room there is for it inside)")),
                           ("is too big", good.replace("10, 5]", "10, 900]")),
                           ("1 piece floats in the air, from 20.0 mm up", good + "translate([0, 0, 20]) cube(5);\ncube([5, 5, 5]);\n"),
                           ("Width at 5", good.replace("cube([width, 10, 5])", "if (width > 5) cube([width, 10, 5])")),
                           ("Parser error", good + "cube(;\n"),
                           ("no fields", good.replace('// Width (mm)\nwidth = 20; // [5:1:200]\n// Label\nlabel = "Ö"; // 12\n', "").replace("{width}", "x").replace("width", "20"))):
            with self.subTest(said):
                _, r = self.check(text)
                self.assertFalse(r["ok"])
                self.assertIn(said, "\n".join(r["problems"]))

    def test_worth_knowing(self):
        _, r = self.check(CLIP.replace("400]", "100]") + "translate([0, 40, 0]) difference() { cube(20); translate([5, 5, 5]) cube(10); }\n")
        self.assertTrue(r["ok"], r["problems"])            # a hollow inside isn't a piece, nor in the air
        self.assertIn("it is 2 separate pieces", r["notes"])

    def test_forges_own_pass(self):
        for t in [t for t in templates.all_templates() if not t["own"]]:
            with self.subTest(t["id"]):
                r = design_check.check(design.new(source=t["id"]))
                self.assertTrue(r["ok"], r["problems"])


class Cli(cli_test.Cli):
    def design(self, *args, fails=False):
        return self.forge("design", *args, fails=fails)

    def test_from_the_shell(self):
        d = self.design("new", "Shelf", "hook", "--json")
        self.assertEqual((d["id"], os.path.isdir(d["folder"])), ("shelf-hook", True))
        self.assertIn("no draft.scad", self.design("check", "shelf-hook", fails=True))
        self.assertEqual(self.design("versions", "shelf-hook", "--json"), [])
        self.assertIn("no such template of your own", self.design("back", "box", fails=True))
        self.assertIn("chat takes", self.design("chat", "shelf-hook", fails=True))
        self.assertIn("chat takes show", self.design("chat", "shelf-hook", "print", fails=True))
        copy = self.design("new", "--from", "box", "--json")["id"]
        self.assertEqual([v["now"] for v in self.design("versions", copy, "--json")], [True])
        self.assertEqual(self.design("rename", copy, "Crate", "--json")["was"], "Box with a lid")

    def test_trash_and_back(self):
        copy = self.design("new", "--from", "box", "--json")["id"]
        d = self.design("trash", copy, "--json")
        self.assertEqual(d["name"], "Box with a lid")
        self.assertNotIn(copy, [t["id"] for t in self.forge("templates", "--json")["templates"]])
        self.forge("restore", d["trashed"])
        self.assertIn(copy, [t["id"] for t in self.forge("templates", "--json")["templates"]])
        self.assertIn("no such template of your own", self.design("trash", "box", fails=True))

    def test_its_conversation_is_tasks(self):
        d = self.design("new", "Clip", "--json")
        r = subprocess.run([cli_test.COMMAND, "design", "chat", "clip", "show", "--json"], env=self.env, capture_output=True, text=True)
        shown = json.loads(r.stdout)
        self.assertEqual((shown["session"], shown["key"]), ("", "forge:" + os.path.realpath(d["folder"])))


for _name in [n for n in dir(cli_test.Cli) if n.startswith("test_")]:
    setattr(Cli, _name, None)


if __name__ == "__main__":
    unittest.main()
