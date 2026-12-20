#!/usr/bin/env python3
"""Materials of the user's own (#5525): `nightforge material new/rename/delete`, where they are kept, and what the
slicer is given for a print in one: `.github/ci/check.py --test plugins/forge/lib/materials_test.py`."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tuning_test  # noqa: E402

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "config", "mcp"))
import run  # noqa: E402  (the MCP server's argv from a tool's template)

MCP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp.json")

# tuning_test's fake slicer, keeping also the profiles it was given (--load …)
SLICER = tuning_test.SLICER.replace("while", 'printf "%s\\n" "$@" > "$(dirname "$0")/args"\nwhile', 1)


class Materials(unittest.TestCase):
    # tuning_test's home, print and helpers, without its tests
    file, forge, project, own, shared = (getattr(tuning_test.Tuning, n) for n in ("file", "forge", "project", "own", "shared"))

    def setUp(self):
        tuning_test.Tuning.setUp(self)
        with open(self.file("bin/slicer"), "w", encoding="ascii") as f:
            f.write(SLICER)

    def loaded(self):
        """The profiles' file names the slicer was last given"""
        with open(self.file("bin/args"), encoding="utf-8") as f:
            args = f.read().split("\n")
        return [os.path.basename(args[i + 1]) for i, a in enumerate(args) if a == "--load"]

    def material(self, mid):
        return next((m for m in self.forge("material", "--json") if m["id"] == mid), None)

    def test_plus_made_from_pla_and_printed(self):
        made = self.forge("material", "new", "PLA+", "--from", "pla", "nozzle=235", "bed=65", "--json")
        self.assertEqual((made["id"], made["name"], made["base"], made["custom"]), ("pla-plus", "PLA+", "pla", True))
        plus = self.material("pla-plus")
        values = {s["key"]: s["value"] for s in plus["settings"]}
        self.assertEqual((values["nozzle"], values["bed"], values["nozzle_first_layer"]), (235, 65, 240))
        self.assertEqual(plus["changed"], ["bed", "nozzle"])
        self.assertEqual(self.shared(), {"custom_materials": {"pla-plus": {"name": "PLA+", "base": "pla"}},
                                         "materials": {"pla-plus": {"nozzle": 235, "bed": 65}}})
        self.assertEqual(self.material("pla")["nozzle"], 205, "PLA stays as it was")
        # A print in it: PLA's profile, the material's own over it
        self.forge("slice", self.hook, "--material", "pla-plus")
        self.assertEqual(self.project()["material"], "pla-plus")
        self.assertIn("filament-pla.ini", self.loaded())
        self.assertEqual((self.own()["temperature"], self.own()["bed_temperature"]), ("235", "65"))
        self.assertIn("in PLA+:", self.forge("set", self.hook))
        # The material changed for every print in it, and the print's own over that
        self.forge("material", "set", "PLA+", "nozzle", "240")
        self.forge("slice", self.hook)
        self.assertEqual(self.own()["temperature"], "240")
        self.forge("set", self.hook, "nozzle", "230")
        self.forge("slice", self.hook)
        self.assertEqual(self.own()["temperature"], "230")
        self.assertEqual(self.project()["tuned_material"], {"pla-plus": {"nozzle": 230}})

    def tool(self, name, args):
        """A Claude tool of mcp.json (#5527) run as the MCP server runs it, and its undo argv filled from its output, as
        the server's undo fills it"""
        with open(MCP, encoding="utf-8") as f:
            t = next(t for t in json.load(f)["tools"] if t["name"] == name)
        argv = run.expand(t["command"], args)
        self.assertEqual(argv[0], "nightforge")
        out = self.forge(*argv[1:])
        return out, run.expand(t["undo"], {**args, **out})[1:] if "undo" in t else None

    def test_claudes_tools_and_their_undo(self):
        out, undo = self.tool("forge_material_new", {"name": "PLA+", "from": "pla",
                                                      "values": {"nozzle": 240, "max_volumetric_speed": 7.9}})
        self.assertEqual((out["id"], out["nozzle"], out["changed"]), ("pla-plus", 240, ["max_volumetric_speed", "nozzle"]))
        listed = {m["id"]: m for m in self.tool("forge_material_list", {})[0]}          # what Claude sees of it
        self.assertEqual((listed["pla-plus"]["base"], listed["pla"]["custom"]), ("pla", False))
        self.forge(*undo)
        self.assertIsNone(self.material("pla-plus"))
        self.tool("forge_material_new", {"name": "-PLA+", "from": "pla"})          # a name after --, not an option
        out, undo = self.tool("forge_material_rename", {"material": "-PLA+", "name": "Hot PLA"})
        self.assertEqual((out["was"], out["name"]), ("-PLA+", "Hot PLA"))
        self.forge(*undo)
        self.assertEqual(self.material(out["id"])["name"], "-PLA+")
        # A delete undone: the material back with its values, and its print back in it with its own
        self.forge("material", "set", out["id"], "nozzle", "245")
        self.forge("set", self.hook, "material", out["id"])
        self.forge("set", self.hook, "bed", "70")
        gone, undo = self.tool("forge_material_delete", {"material": "-PLA+"})
        self.assertEqual(self.project()["material"], "pla")
        self.forge(*undo)
        back = self.material(out["id"])
        self.assertEqual((back["name"], back["base"], back["nozzle"]), ("-PLA+", "pla", 245))
        self.assertEqual(self.project()["material"], out["id"])
        self.assertEqual(self.project()["tuned_material"], {out["id"]: {"bed": 70}})
        self.assertNotIn(out["id"], self.shared()["deleted_materials"])
        self.assertIn("there is a material", self.forge(*undo, fails=True))      # twice: it is there already

    def test_made_from_one_of_the_users(self):
        """Its base is Forge's own, and the values it is made from come along"""
        self.forge("material", "set", "petg", "fan", "40")
        self.forge("material", "new", "Tough PETG", "--from", "petg", "nozzle=245")
        made = self.forge("material", "new", "Tough PETG 2", "--from", "tough petg", "bed=80", "--json")
        self.assertEqual((made["id"], made["base"]), ("tough-petg-2", "petg"))
        self.assertEqual(made["changed"], ["bed", "fan", "nozzle"])
        # A name like another's in any case is taken; a value the profile has is nothing of its own
        self.assertIn("already", self.forge("material", "new", "tough petg", "--from", "pla", fails=True))
        self.assertIn("already", self.forge("material", "new", "Pla", "--from", "pla", fails=True))
        self.assertEqual(self.forge("material", "new", "Plain", "--from", "pla", "nozzle=205", "--json")["changed"], [])

    def test_renamed_keeps_its_prints(self):
        self.forge("material", "new", "PLA+", "--from", "pla", "nozzle=235")
        self.forge("set", self.hook, "material", "pla-plus")
        out = self.forge("material", "rename", "pla+", "Silk PLA", "--json")
        self.assertEqual((out["id"], out["name"]), ("pla-plus", "Silk PLA"))
        self.assertEqual(self.project()["material"], "pla-plus")
        self.assertEqual(self.material("pla-plus")["nozzle"], 235)
        self.assertIn("in Silk PLA:", self.forge("set", self.hook))
        self.assertIn("already", self.forge("material", "rename", "pla-plus", "PETG", fails=True))

    def test_deleted_its_prints_go_back_to_pla(self):
        self.forge("material", "new", "PLA+", "--from", "pla", "nozzle=235")
        self.forge("set", self.hook, "material", "pla-plus")
        self.forge("set", self.hook, "bed", "70")
        self.forge("slice", self.hook)
        out = self.forge("material", "delete", "PLA+", "--json")
        self.assertEqual((out["deleted"], out["base"], [p["id"] for p in out["moved"]]), ("pla-plus", "pla", [self.hook]))
        d = self.project()
        self.assertEqual(d["material"], "pla")
        self.assertEqual(d["tuned_material"], {"pla-plus": {"bed": 70}}, "the print's own for it stay")
        self.assertIsNone(self.forge("show", self.hook, "--json")["estimate"], "sliced again in PLA")
        self.assertEqual(self.shared(), {"deleted_materials": {"pla-plus": "pla"}})
        self.assertIsNone(self.material("pla-plus"))
        self.forge("slice", self.hook)
        self.assertEqual(self.loaded()[2], "filament-pla.ini")
        self.assertNotIn("temperature", self.own())
        self.assertIn("no such material", self.forge("set", self.hook, "material", "pla-plus", fails=True))

    def test_forges_own_cant_be_deleted_or_renamed(self):
        for words in (("delete", "pla"), ("delete", "PETG"), ("rename", "pla", "Mine")):
            err = self.forge("material", *words, fails=True)
            self.assertIn("one of Forge's own materials", err)
            self.assertNotIn("Traceback", err)
        self.assertEqual([m["id"] for m in self.forge("material", "--json")], ["petg", "pla"])

    def test_shared_settings_from_elsewhere_are_checked(self):
        """Another machine's file: a base that isn't Forge's own, an id that would be a path, a name that isn't one"""
        os.makedirs(self.file(".config/nightdrive/settings"), exist_ok=True)
        with open(self.file(".config/nightdrive/settings/forge.json"), "w", encoding="utf-8") as f:
            json.dump({"custom_materials": {"x": {"name": "X", "base": "../../etc"}, "../pla": {"name": "Y", "base": "pla"},
                                            "z": {"name": 5, "base": "pla"}, "pla": {"name": "Mine", "base": "petg"},
                                            "good": {"name": "Good", "base": "petg"}}}, f)
        self.assertEqual([m["id"] for m in self.forge("material", "--json")], ["petg", "pla", "good"])
        self.assertEqual(self.material("pla")["name"], "PLA")
        self.forge("slice", self.hook, "--material", "good")
        self.assertIn("filament-petg.ini", self.loaded())

    def test_a_word_means_the_same_material_everywhere(self):
        """Review: a name that is another's id. The id wins, as the print commands know only ids, and no new id is
        another's name"""
        self.forge("material", "new", "ABC", "--from", "pla")
        self.forge("material", "rename", "abc", "foo-plus")
        made = self.forge("material", "new", "Foo+", "--from", "petg", "--json")
        self.assertEqual(made["id"], "foo-plus-2")
        self.assertEqual(self.forge("material", "show", "foo-plus", "--json")["id"], "abc")
        self.forge("material", "new", "XYZ", "--from", "pla")
        self.forge("material", "rename", "xyz", "Zed")
        self.forge("material", "rename", "abc", "Abc again")
        self.forge("material", "new", "xyz2", "--from", "petg")
        self.assertEqual(self.forge("material", "show", "XYZ", "--json")["name"], "Zed", "an id before a name")

    def test_deleted_on_another_machine(self):
        """Review: the shared settings lose it, this machine's prints in it are read in its base"""
        self.forge("material", "new", "PLA+", "--from", "pla", "nozzle=235")
        self.forge("slice", self.hook, "--material", "pla-plus")
        path = self.file(".config/nightdrive/settings/forge.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"deleted_materials": {"pla-plus": "pla"}}, f)      # as the other machine's delete leaves it
        self.assertIn("in PLA:", self.forge("set", self.hook))
        self.forge("slice", self.hook)
        self.assertEqual(self.project()["material"], "pla")
        self.assertIn("filament-pla.ini", self.loaded())
        # Made again, it has another id: a print of the old one not read since stays in PLA, not in this PETG one
        self.assertEqual(self.forge("material", "new", "PLA+", "--from", "petg", "--json")["id"], "pla-plus-2")
        with open(self.file("Prints/%s/project.json" % self.hook), encoding="utf-8") as f:
            d = json.load(f)
        d["material"] = "pla-plus"
        with open(self.file("Prints/%s/project.json" % self.hook), "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.forge("slice", self.hook)
        self.assertEqual(self.project()["material"], "pla")
        self.assertIn("filament-pla.ini", self.loaded())


if __name__ == "__main__":
    unittest.main()
