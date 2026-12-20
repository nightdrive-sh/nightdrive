#!/usr/bin/env python3
"""A print's size (#5493): Claude proposes it as a percentage or a measure on one axis, the user's accept keeps it in
project.json beside the source, which stays as it is, and the print is laid out and sliced at that size; `nightforge
set` takes it too. `.github/ci/check.py --test plugins/forge/lib/model_scale_test.py`."""
import hashlib
import json
import os
import shutil
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import choices  # noqa: E402
import model_chat_test  # noqa: E402
import shapes  # noqa: E402
import threemf  # noqa: E402



class Scale(unittest.TestCase):
    # ModelChat's fixture (a hook 30 × 20 × 10 mm and a tall box 10 × 10 × 60, the fake slicer), not its tests
    # Taken from the class, not imported by name: unittest would run ModelChat's tests here too
    setUp, file, forge, project, propose = (model_chat_test.ModelChat.setUp, model_chat_test.ModelChat.file,
                                            model_chat_test.ModelChat.forge, model_chat_test.ModelChat.project,
                                            model_chat_test.ModelChat.propose)

    def source_digest(self, pid):
        folder = self.file("Prints/%s/source" % pid)
        out = {}
        for n in os.listdir(folder):
            with open(os.path.join(folder, n), "rb") as f:
                out[n] = hashlib.sha256(f.read()).hexdigest()
        return out

    def plate_size(self, pid):
        return sorted(round(float(x), 1) for x in threemf.read_object(self.file("Prints/%s/plate.3mf" % pid)).size())

    def test_a_percentage_proposed_and_accepted(self):
        before = self.project(self.hook)
        source = self.source_digest(self.hook)
        self.forge("slice", self.hook, "--json")
        chat = self.forge("chat", "open", "--json", self.hook)
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])["items"][0]
        self.assertEqual(look["scale_percent"], {"now": 100.0, "chosen": None})
        out = self.propose(chat, changes=[{"model": 1, "scale": "150%", "why": "for bigger hands"}])
        self.assertIn("150 % · 45 × 30 × 15 mm", out["card"][0]["size"])
        self.assertIsNone(self.project(self.hook).get("scale"))              # nothing changed yet
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertEqual(offer["items"][0]["to"], {"scale": 150.0})
        self.assertEqual(offer["items"][0]["sizes"]["was"], "100 % · 30 × 20 × 10 mm")
        self.forge("chat", chat["id"], "accept", offer["id"])
        after = self.project(self.hook)
        self.assertEqual((after["scale"], after["scale_now"]), (150.0, 150.0))
        self.assertEqual(sorted(after["size"]), [15, 30, 45])
        self.assertEqual(self.plate_size(self.hook), [15, 30, 45])
        self.assertEqual(self.source_digest(self.hook), source)               # the file itself stays as it was
        self.assertIn("Made 150 % of its file's size, as you chose", after["changes"])
        self.assertIsNone(after["slice"])
        # Sliced again at that size: a new estimate, and Claude sees it
        shown = self.forge("slice", self.hook, "--json")
        self.assertEqual((shown["scale"], shown["scale_now"]), (150.0, 150.0))
        self.assertIsNotNone(shown["estimate"])
        self.assertNotEqual(after["size"], before["size"])
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])["items"][0]
        self.assertEqual(look["scale_percent"], {"now": 150.0, "chosen": 150.0})
        self.assertEqual(sorted(look["ways_down"][0]["size_mm"]), [15, 30, 45])
        self.assertEqual(self.machine.files, {})

    def test_a_measure_on_one_axis(self):
        chat = self.forge("chat", "open", "--json", self.tall)
        height = self.project(self.tall)["size"][2]
        self.propose(chat, changes=[{"model": 1, "size": {"axis": "height", "mm": height / 2}}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertEqual(offer["items"][0]["to"], {"scale": 50.0})
        self.forge("chat", chat["id"], "accept", offer["id"])
        self.assertAlmostEqual(self.project(self.tall)["size"][2], height / 2, places=1)
        # And back to the file's own
        self.propose(chat, changes=[{"model": 1, "scale": "auto"}])
        offer = next(o for o in self.forge("chat", chat["id"], "offers")["offers"])
        self.forge("chat", chat["id"], "accept", offer["id"])
        self.assertIsNone(self.project(self.tall)["scale"])
        self.assertAlmostEqual(self.project(self.tall)["size"][2], height, places=1)

    def test_more_copies_at_a_smaller_size(self):
        shapes.write_stl(self.file("big.stl"), shapes.box(110, 100, 10))
        big = self.forge("add", self.file("big.stl"), "--json")["id"]
        most = self.project(big)["max_copies"]
        chat = self.forge("chat", "open", "--json", big)
        self.propose(chat, changes=[{"model": 1, "scale": 50, "copies": most * 3}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.forge("chat", chat["id"], "accept", offer["id"])
        self.assertEqual(self.project(big)["copies"], most * 3)
        # A measure with another way up in one proposal: the axes would be the old way's
        self.assertIn("way up first", self.forge("chat", "propose", chat=chat["key"], fails=True, stdin=json.dumps(
            {"changes": [{"model": 1, "down": "front", "size": {"axis": "height", "mm": 30}}]})))

    def test_what_cant_be_proposed(self):
        chat = self.forge("chat", "open", "--json", self.hook)
        for wrong, said in (({"scale": 1000}, "bigger than the bed"), ({"scale": 2}, "percentage of the file's own"),
                            ({"scale": "big"}, "percentage of the file's own"), ({"scale": 100}, "it is so already"),
                            ({"scale": 120, "size": {"axis": "width", "mm": 40}}, "not both"),
                            ({"size": {"axis": "width", "mm": 0}}, "more than 0")):
            self.assertIn(said, self.forge("chat", "propose", chat=chat["key"], fails=True,
                                           stdin=json.dumps({"changes": [{"model": 1, **wrong}]})))
        self.assertEqual(self.forge("chat", chat["id"], "offers")["offers"], [])

    def test_a_file_not_added_yet_is_scaled_once_it_is(self):
        shapes.write_stl(self.file("new.stl"), shapes.box(12, 12, 12))
        chat = self.forge("chat", "open", "--json", "--file", self.file("new.stl"))
        self.assertIn("once it is in the library", self.forge("chat", "propose", chat=chat["key"], fails=True,
                                                             stdin=json.dumps({"changes": [{"model": 1, "scale": 200}]})))

    def test_set_from_the_command(self):
        source = self.source_digest(self.tall)
        made = self.forge("set", self.tall, "scale=50", "--json")["changed"]
        self.assertEqual([c["key"] for c in made], ["scale"])
        self.assertIn("50 %", made[0]["now"])
        self.assertEqual(self.plate_size(self.tall), [5, 5, 30])
        # A measure is of the model as it lies (Forge lays this one down): its longest side made 90 mm
        size = self.project(self.tall)["size"]
        axis = ("width", "depth", "height")[size.index(max(size))]
        self.forge("set", self.tall, "%s=90mm" % axis, "--json")
        self.assertEqual((self.project(self.tall)["scale"], self.plate_size(self.tall)), (150.0, [15, 15, 90]))
        self.forge("set", self.tall, "scale", "default", "--json")
        self.assertIsNone(self.project(self.tall)["scale"])
        self.assertIn("scale is a percentage", self.forge("set", self.tall, "scale", "3000", fails=True))
        self.assertEqual(self.source_digest(self.tall), source)
        # slice and print take it as they take the way up
        shown = self.forge("slice", self.tall, "--scale", "200", "--json")
        self.assertEqual((shown["scale"], sorted(shown["size"])), (200.0, [20, 20, 120]))

    def test_too_big_for_the_bed_is_made_smaller_by_forge(self):
        # Asked for by hand: Forge's own rule makes it fit, and the size it then has is told apart from the one chosen
        self.forge("set", self.tall, "scale", "900", "--json")
        d = self.project(self.tall)
        self.assertEqual(d["scale"], 900.0)
        self.assertLess(d["scale_now"], 900.0)
        self.assertTrue(any(c.startswith("Too big for the printer") for c in d["changes"]))


class Measures(unittest.TestCase):
    """After review: a measure's axes and the size it is of"""

    def test_one_forge_made_smaller_before_scale_was_kept(self):
        # Made before #5493: only its line says Forge printed it at 60 % of its file
        d = {"size": [240, 100, 50], "changes": ["Too big for the printer: made smaller, to 60 %"]}
        self.assertEqual(choices.scale_now(d), 60)
        self.assertEqual(choices.scale_to(d, "width", 120), 30)

    def test_a_measure_is_of_the_way_up_it_has_not_of_a_turn_to_fit(self):
        # Standing 300 mm high, Forge laid it down to fit: "150 mm high" is half its height, not its thickness
        d = {"size": [300, 10, 10], "drawn_size": [10, 10, 300], "scale": None, "scale_now": 70}
        self.assertEqual(choices.scale_to(d, "height", 150), 50)
        self.assertEqual(choices.scaled(d, 50), [5, 5, 150])

    def test_a_print_without_a_scale_slices_as_before(self):
        self.assertEqual(choices.key({"infill": 20, "supports": None, "down": "top"}), [20, None, "top"])
        self.assertEqual(choices.key({"scale": 120.0}), [None, None, None, 120.0])


@unittest.skipUnless(shutil.which("prusa-slicer"), "needs prusa-slicer")
class WithPrusaSlicer(unittest.TestCase):
    setUp, file, forge, project = Scale.setUp, Scale.file, Scale.forge, Scale.project

    def test_a_bigger_one_takes_more(self):
        self.env.pop("FORGE_PRUSA_SLICER")
        small = self.forge("slice", self.hook, "--json")["estimate"]
        big = self.forge("slice", self.hook, "--scale", "200", "--json")["estimate"]
        self.assertGreater(big["grams"], 2 * small["grams"])
        self.assertGreater(big["seconds"], small["seconds"])


if __name__ == "__main__":
    unittest.main()
