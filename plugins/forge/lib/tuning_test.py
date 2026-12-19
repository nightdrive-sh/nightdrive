#!/usr/bin/env python3
"""A print's settings and a material's (#5491): `nightforge set`, `nightforge material` and Claude's proposal of them,
what each writes and where, and what the slicer is given: `.github/ci/check.py --test plugins/forge/lib/tuning_test.py`."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cli_test  # noqa: E402
import shapes  # noqa: E402
import threemf  # noqa: E402

COMMAND = cli_test.COMMAND
# The fake slicer of cli_test, keeping the settings Forge gave it beside the profiles
SLICER = cli_test.SLICER.replace("while", 'for a in "$@"; do case $a in *own.ini) cp "$a" "$(dirname "$0")/own.ini";; esac; done\nwhile', 1)


class Tuning(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "FORGE_", "NIGHTDRIVE_"))}
        os.mkdir(self.file("bin"))
        with open(self.file("bin/slicer"), "w", encoding="ascii") as f:
            f.write(SLICER)
        os.chmod(self.file("bin/slicer"), 0o755)
        self.env.update(HOME=self.tmp.name, FORGE_PRUSA_SLICER=self.file("bin/slicer"), NIGHTDRIVE_CLAUDE="/bin/true",
                        FORGE_OCTOPRINT_URL="http://127.0.0.1:9")
        threemf.write(self.file("hook.3mf"), shapes.box(30, 20, 10).on_bed(), [(0, 0)])
        self.hook = self.forge("add", self.file("hook.3mf"), "--json")["id"]

    def file(self, name):
        return os.path.join(self.tmp.name, name)

    def forge(self, *args, stdin=None, chat=None, fails=False):
        env = dict(self.env, **({"NIGHTDRIVE_CHAT": chat} if chat else {}))
        r = subprocess.run([COMMAND, *args], env=env, capture_output=True, text=True, input=stdin or "", timeout=100)
        self.assertEqual(r.returncode != 0, fails, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stderr if fails else json.loads(r.stdout) if "--json" in args or args[0] == "chat" else r.stdout

    def project(self):
        with open(self.file("Prints/%s/project.json" % self.hook), encoding="utf-8") as f:
            return json.load(f)

    def own(self):
        """What the slicer was last given beside the profiles"""
        with open(self.file("bin/own.ini"), encoding="utf-8") as f:
            return dict(line.strip().split(" = ", 1) for line in f if " = " in line)

    def shared(self):
        path = self.file(".config/nightdrive/settings/forge.json")
        if not os.path.exists(path):
            return {}
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def setting(self, key):
        return next(s for s in self.forge("set", self.hook, "--json")["settings"] if s["key"] == key)

    def test_a_print_of_its_own_at_195(self):
        made = self.forge("set", self.hook, "nozzle", "195", "--json")["changed"]
        self.assertEqual([(c["key"], c["was"], c["now"], c["material"]) for c in made],
                         [("nozzle", "205 °C", "195 °C", "pla"), ("nozzle_first_layer", "210 °C", "200 °C", "pla")])
        self.assertEqual(self.project()["tuned_material"], {"pla": {"nozzle": 195}})
        self.assertEqual(self.shared(), {}, "PLA's own stay as they were")
        n = self.setting("nozzle")
        self.assertEqual((n["text"], n["own"], n["default_text"]), ("195 °C", True, "205 °C"))
        self.forge("slice", self.hook)
        self.assertEqual((self.own()["temperature"], self.own()["first_layer_temperature"]), ("195", "200"))
        # In PETG it prints at PETG's, and its 195 is there again in PLA
        self.forge("slice", self.hook, "--material", "petg")
        self.assertNotIn("temperature", self.own())
        self.assertFalse(self.setting("nozzle")["own"])
        self.forge("slice", self.hook, "--material", "pla")
        self.assertEqual(self.own()["temperature"], "195")
        self.forge("set", self.hook, "nozzle", "default")
        self.assertIsNone(self.project()["tuned_material"])

    def test_plas_default_for_every_print(self):
        out = self.forge("material", "set", "pla", "nozzle", "195", "--json")
        self.assertEqual((out["nozzle"], out["changed"][0]["now"], out["settings"][0]["own"]), (195, "195 °C", True))
        self.assertEqual(self.shared(), {"materials": {"pla": {"nozzle": 195}}})
        pla = next(m for m in self.forge("materials", "--json") if m["id"] == "pla")
        self.assertEqual((pla["nozzle"], pla["changed"]), (195, ["nozzle"]))
        self.assertNotIn("tuned_material", self.project())
        self.forge("slice", self.hook)
        self.assertEqual(self.own()["temperature"], "195")
        # Reset to default: the profile's 205 again, and the slice follows
        self.forge("material", "reset", "pla")
        self.assertEqual(self.shared(), {})
        self.assertEqual(next(m for m in self.forge("materials", "--json") if m["id"] == "pla")["nozzle"], 205)
        self.forge("slice", self.hook)
        self.assertNotIn("temperature", self.own())

    def test_a_material_changed_leaves_no_estimate_of_before(self):
        """Review of #5491: another print in the material has no estimate on its page until it is sliced again"""
        self.forge("slice", self.hook)
        self.assertIsNotNone(self.forge("show", self.hook, "--json")["estimate"])
        self.forge("material", "set", "pla", "flow", "95")
        self.assertIsNone(self.forge("show", self.hook, "--json")["estimate"])
        self.forge("slice", self.hook)
        self.assertIsNotNone(self.forge("show", self.hook, "--json")["estimate"])

    def test_the_print_over_the_material(self):
        self.forge("material", "set", "pla", "nozzle", "200", "bed", "55")
        self.forge("set", self.hook, "nozzle", "190")
        self.forge("slice", self.hook)
        self.assertEqual((self.own()["temperature"], self.own()["bed_temperature"]), ("190", "55"))
        self.assertEqual(self.setting("nozzle")["default_text"], "200 °C")
        # The default's value is no value of its own
        self.forge("set", self.hook, "nozzle", "200")
        self.assertFalse(self.setting("nozzle")["own"])

    def test_layer_height_brim_and_bed(self):
        self.forge("set", self.hook, "layer_height", "0.12mm")
        self.forge("set", self.hook, "bed", "65 °C")
        made = self.forge("set", self.hook, "brim", "5", "--json")["changed"]
        self.assertEqual((made[0]["was"], made[0]["now"]), ("0 mm", "5 mm"))
        d = self.project()
        self.assertEqual((d["tuned"], d["slice"]), ({"layer_height": 0.12, "brim": 5}, None))
        shown = self.forge("show", self.hook, "--json")
        self.assertEqual(shown["layout"]["brim"], 5, "laid out with its brim")
        self.forge("slice", self.hook)
        own = self.own()
        self.assertEqual((own["layer_height"], own["brim_width"], own["bed_temperature"], own["first_layer_bed_temperature"]),
                         ("0.12", "5", "65", "65"))
        # Sliced again only when something changed
        count = open(self.file("bin/count")).read().count("sliced")
        self.forge("slice", self.hook)
        self.assertEqual(open(self.file("bin/count")).read().count("sliced"), count)
        self.forge("set", self.hook, "ironing", "on")
        self.forge("slice", self.hook)
        self.assertEqual((open(self.file("bin/count")).read().count("sliced"), self.own()["ironing"]), (count + 1, "1"))

    def test_what_isnt_taken(self):
        for args, said in ((("nozzle", "400"), "150 to 260 °C"), (("bed", "hot"), "Bed is 0 to 100"),
                           (("layer_height", "1"), "0.06 to 0.32"), (("walls", "2.5"), "whole number"),
                           (("seam", "; rm -rf"), "one of aligned"), (("post_process", "x"), "no setting post_process")):
            self.assertIn(said, self.forge("set", self.hook, *args, fails=True))
        self.assertIn("print's setting", self.forge("material", "set", "pla", "brim", "5", fails=True))
        self.assertIn("no such material", self.forge("material", "set", "abs", "nozzle", "240", fails=True))
        self.assertIn("Bed is", self.forge("material", "set", "pla", "nozzle", "200", "bed", "300", fails=True))
        self.assertEqual(self.shared(), {}, "nothing of a refused set is written")

    def test_a_first_layer_typed_in_stays_where_it_was_put(self):
        """Review of #5491: the profile's first layer typed beside another nozzle is pinned there, not left to follow"""
        out = self.forge("material", "set", "pla", "nozzle", "195", "nozzle_first_layer", "210", "--json")
        self.assertEqual((out["settings"][1]["text"], self.shared()["materials"]["pla"]),
                         ("210 °C", {"nozzle": 195, "nozzle_first_layer": 210}))
        self.forge("material", "reset", "pla")
        self.forge("set", self.hook, "nozzle", "195")
        made = self.forge("set", self.hook, "nozzle_first_layer", "210", "--json")["changed"]
        self.assertEqual([(c["key"], c["was"], c["now"]) for c in made], [("nozzle_first_layer", "200 °C", "210 °C")])
        self.forge("slice", self.hook)
        # The profile's own first layer, 210: given as it is, not moved to 200 along with the nozzle
        self.assertEqual((self.own()["temperature"], self.own().get("first_layer_temperature")), ("195", None))

    def test_the_design_conversation_changes_no_settings(self):
        env = dict(self.env, NIGHTDRIVE_CHAT="forge:design:x")
        for args in (("set", self.hook, "nozzle", "260"), ("material", "set", "pla", "nozzle", "260")):
            r = subprocess.run([COMMAND, *args], env=env, capture_output=True, text=True, timeout=100)
            self.assertIn("Forge's Claude doesn't", r.stderr)
        self.assertEqual((self.project().get("tuned_material"), self.shared()), (None, {}))

    def test_a_wrong_word_is_a_line_not_a_traceback(self):
        self.assertIn("copies is a number", self.forge("set", self.hook, "copies", "abc", fails=True))
        d = self.project()
        d["tuned_material"] = [1]
        with open(self.file("Prints/%s/project.json" % self.hook), "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.forge("set", self.hook, "nozzle", "200")
        self.assertEqual(self.project()["tuned_material"], {"pla": {"nozzle": 200}})

    def test_a_copied_project_json_says_nothing_the_slicer_runs(self):
        d = self.project()
        d.update(tuned={"layer_height": "0.1\npost_process = rm", "brim": 500, "seam": "rear", "x": 1},
                 tuned_material={"pla": {"nozzle": "999", "fan": 50}})
        with open(self.file("Prints/%s/project.json" % self.hook), "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.forge("slice", self.hook)
        own = self.own()
        self.assertNotIn("post_process", own)
        self.assertEqual((own.get("seam_position"), own.get("max_fan_speed"), own.get("min_fan_speed")), ("rear", "50", "50"))
        self.assertNotIn("temperature", own)
        self.assertNotIn("brim_width", own)

    def test_claude_proposes_the_print_or_the_material(self):
        chat = self.forge("chat", "open", "--json", self.hook)

        def propose(**args):
            return self.forge("chat", "propose", stdin=json.dumps(args), chat=chat["key"])
        propose(changes=[{"model": 1, "settings": {"nozzle": 195, "layer_height": 0.16}, "why": "less stringing"}])
        propose(defaults={"material": "pla", "settings": {"nozzle": 195}})
        self.assertEqual(self.project().get("tuned"), None, "a proposal changes nothing")
        self.assertEqual(self.shared(), {})
        for wrong, said in (({"changes": [{"model": 1, "settings": {"nozzle": 400}}]}, "150 to 260"),
                            ({"changes": [{"model": 1, "settings": {"infill": 20}}]}, "fields of their own"),
                            ({"defaults": {"material": "pla", "settings": {"brim": 3}}}, "print's setting"),
                            ({"defaults": {"material": "pla", "settings": {"nozzle": 205}}}, "has those values already")):
            self.assertIn(said, self.forge("chat", "propose", stdin=json.dumps(wrong), chat=chat["key"], fails=True))
        offers = self.forge("chat", chat["id"], "offers")["offers"]
        print_only, default = offers
        self.assertEqual([(x["label"], x["was"], x["now"], x["material"]) for x in print_only["items"][0]["settings"]],
                         [("Layer height", "0.2 mm", "0.16 mm", None), ("Nozzle", "205 °C", "195 °C", "pla"),
                          ("Nozzle, first layer", "210 °C", "200 °C", "pla")])
        self.assertEqual([(x["label"], x["was"], x["now"]) for x in default["defaults"]["lines"]],
                         [("Nozzle", "205 °C", "195 °C"), ("Nozzle, first layer", "210 °C", "200 °C")])
        out = self.forge("chat", chat["id"], "accept", print_only["id"])
        self.assertEqual((out["open"], out["defaults"]), (self.hook, None))
        d = self.project()
        self.assertEqual((d["tuned"], d["tuned_material"], d["slice"]), ({"layer_height": 0.16}, {"pla": {"nozzle": 195}}, None))
        self.assertEqual(self.shared(), {})
        out = self.forge("chat", chat["id"], "accept", default["id"])
        self.assertEqual((out["open"], out["defaults"], out["prints"]), (None, "pla", []))
        self.assertEqual(self.shared(), {"materials": {"pla": {"nozzle": 195}}})
        look = self.forge("chat", "look", chat=chat["key"])
        self.assertEqual(look["items"][0]["settings"]["layer_height"], "0.16 mm (its own; default 0.2 mm)")
        self.assertIn("nozzle", look["setting_keys"])
        self.assertEqual(next(m for m in look["materials"] if m["id"] == "pla")["changed_by_user"], {"nozzle": "profile's 205 °C"})

    def test_a_plate_takes_only_its_own(self):
        threemf.write(self.file("cap.3mf"), shapes.box(10, 10, 5).on_bed(), [(0, 0)])
        cap = self.forge("add", self.file("cap.3mf"), "--json")["id"]
        self.forge("set", self.hook, "walls", "4")
        plate = self.forge("plate", self.hook, cap, "--json")["id"]
        self.assertIn("each model's own", self.forge("set", plate, "brim", "3", fails=True))
        self.forge("set", plate, "layer_height", "0.28")
        self.forge("slice", plate)
        self.assertEqual(self.own()["layer_height"], "0.28")
        # The hook's walls go with its part, in the plate's own settings for it
        config = subprocess.run(["unzip", "-p", self.file("Prints/%s/plate.3mf" % plate), "Metadata/Slic3r_PE_model.config"],
                                capture_output=True, text=True).stdout
        self.assertIn('key="perimeters" value="4"', config)


if __name__ == "__main__":
    unittest.main()
