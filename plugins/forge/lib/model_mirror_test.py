#!/usr/bin/env python3
"""A mirrored print (#5494): Claude proposes it as a new print beside the one talked about (a left-hand bracket from a
right-hand one) or as that print mirrored; the user's accept keeps it in project.json as mirror beside the source, which
stays as it is, and the print is laid out and sliced mirrored. The page and `nightforge set NAME mirror x` take it too.
`.github/ci/check.py --test plugins/forge/lib/model_mirror_test.py`."""
import hashlib
import json
import os
import shutil
import sys
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import choices  # noqa: E402
import mesh  # noqa: E402
import model_chat_test  # noqa: E402
import shapes  # noqa: E402
import split  # noqa: E402
import threemf  # noqa: E402


def bracket():
    """Three arms of 30, 20 and 12 mm along x, y and z from one corner: no turn makes it its mirror, as no turn makes a
    right hand a left one"""
    return mesh.join([shapes.box(30, 6, 6), shapes.box(6, 20, 6), shapes.box(6, 6, 12)])


class Mirror(unittest.TestCase):
    # ModelChat's fixture (a hook 30 × 20 × 10 mm and a tall box, the fake slicer), not its tests: taken from the class,
    # not imported by name, or unittest would run ModelChat's tests here too
    setUp_, file, forge, project, propose = (model_chat_test.ModelChat.setUp, model_chat_test.ModelChat.file,
                                             model_chat_test.ModelChat.forge, model_chat_test.ModelChat.project,
                                             model_chat_test.ModelChat.propose)

    def setUp(self):
        self.setUp_()
        shapes.write_stl(self.file("bracket.stl"), bracket())
        self.bracket = self.forge("add", self.file("bracket.stl"), "--name", "Bracket", "--json")["id"]

    def plate(self, pid):
        return split.facts(threemf.read_object(self.file("Prints/%s/plate.3mf" % pid)))

    def source_digest(self, pid):
        folder = self.file("Prints/%s/source" % pid)
        out = {}
        for n in os.listdir(folder):
            with open(os.path.join(folder, n), "rb") as f:
                out[n] = hashlib.sha256(f.read()).hexdigest()
        return out

    def prints(self):
        return sorted(n for n in os.listdir(self.file("Prints")) if not n.startswith("."))

    def test_the_other_hand_as_a_new_print(self):
        self.forge("group", "Shelf", self.bracket, "--json")
        before, source, plate = self.project(self.bracket), self.source_digest(self.bracket), self.plate(self.bracket)
        chat = self.forge("chat", "open", "--json", self.bracket)
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])["items"][0]
        self.assertEqual((look["handed"], look["mirrored"]), (True, None))
        out = self.propose(chat, changes=[{"model": 1, "mirror": "x", "new_print": "Bracket, left",
                                           "why": "the left-hand one for the other end of the shelf"}])
        self.assertEqual(out["card"][0], {"model": "Bracket", "new_print": "Bracket, left", "unchanged": "Bracket",
                                          "mirror": "x"})
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertEqual((offer["items"][0]["new"], offer["items"][0]["to"]), ("Bracket, left", {"mirror": "x"}))
        self.assertEqual(len(self.prints()), 3)                              # nothing made yet
        done = self.forge("chat", chat["id"], "accept", offer["id"])
        new = done["open"]
        self.assertEqual(done["prints"], [new])
        self.assertNotEqual(new, self.bracket)
        # The new one: the same file, mirrored, in the same group; the one talked about as it was
        made = self.project(new)
        self.assertEqual((made["name"], made["mirror"], made["copied_from"], made["group"]),
                         ("Bracket, left", "x", self.bracket, "Shelf"))
        self.assertEqual(made["sha256"], before["sha256"])
        self.assertEqual(self.source_digest(new), source)
        self.assertIn("Mirrored left to right, as you chose", made["changes"])
        self.assertNotEqual(made["picture"], before["picture"])              # the same size, but its own picture
        self.assertNotIn("talked_in", made)                                  # a conversation of its own
        self.assertEqual(self.project(self.bracket), before)
        self.assertEqual(self.source_digest(self.bracket), source)
        # Its plate is the other hand: the third moments tell it from the original, and match the original mirrored
        mirrored = self.plate(new)
        self.assertFalse(split.same_shape(plate, mirrored))
        self.assertTrue(split.same_shape(mirrored, split.facts(choices.mirrored(
            threemf.read_object(self.file("Prints/%s/plate.3mf" % self.bracket)), "x"))))
        self.assertAlmostEqual(mirrored["volume"], plate["volume"], places=3)
        # Sliced mirrored, apart from the original
        shown = self.forge("slice", new, "--json")
        self.assertEqual(shown["mirror"], "x")
        self.assertIsNotNone(shown["estimate"])
        self.forge("slice", self.bracket, "--json")
        self.assertNotEqual(self.project(new)["slice"]["key"], self.project(self.bracket)["slice"]["key"])
        # The file added again is the original, not its copy
        self.assertEqual(self.forge("add", self.file("bracket.stl"), "--json")["id"], self.bracket)
        self.assertEqual(self.machine.files, {})

    def test_a_plate_of_both_hands(self):
        # After review: the copy has the file, size and settings of its original, and is still the other hand
        self.forge("set", self.bracket, "mirror", "x", "--json")
        plain = self.forge("plate", self.bracket, self.tall, "--json")["id"]
        self.forge("set", self.bracket, "mirror", "off", "--json")
        chat = self.forge("chat", "open", "--json", self.bracket)
        self.propose(chat, changes=[{"model": 1, "mirror": "x", "new_print": "Bracket, left"}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        left = self.forge("chat", chat["id"], "accept", offer["id"])["open"]
        both = self.forge("plate", self.bracket, left, "--json")["id"]
        parts = self.project(both)["parts"]
        self.assertEqual([(p["copies"], p.get("mirror")) for p in parts], [(1, None), (1, "x")])
        hands = [split.facts(threemf.read_object(self.file("Prints/%s/plate.3mf" % both), n)) for n in (1, 2)]
        self.assertFalse(split.same_shape(*hands))
        # A plate's identity has the mirror: the same prints unmirrored are another plate
        self.forge("set", left, "mirror", "off", "--json")
        self.assertNotEqual(self.forge("plate", self.bracket, left, "--json")["id"], both)
        self.assertNotEqual(plain, both)

    def test_this_print_mirrored_and_back(self):
        source = self.source_digest(self.bracket)
        plate = self.plate(self.bracket)
        chat = self.forge("chat", "open", "--json", self.bracket)
        self.propose(chat, changes=[{"model": 1, "mirror": "x"}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertNotIn("new", offer["items"][0])
        done = self.forge("chat", chat["id"], "accept", offer["id"])
        self.assertEqual((done["open"], len(self.prints())), (self.bracket, 3))
        d = self.project(self.bracket)
        self.assertEqual(d["mirror"], "x")
        self.assertIsNone(d["slice"])
        self.assertEqual(self.source_digest(self.bracket), source)
        self.assertFalse(split.same_shape(plate, self.plate(self.bracket)))
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])["items"][0]
        self.assertEqual(look["mirrored"], "left to right")
        self.propose(chat, changes=[{"model": 1, "mirror": "off"}])
        offer = next(o for o in self.forge("chat", chat["id"], "offers")["offers"])
        self.forge("chat", chat["id"], "accept", offer["id"])
        self.assertIsNone(self.project(self.bracket)["mirror"])
        self.assertTrue(split.same_shape(plate, self.plate(self.bracket)))

    def test_what_isnt_proposed(self):
        chat = self.forge("chat", "open", "--json", self.bracket)
        for wrong, said in (({"mirror": "off"}, "it is so already"), ({"mirror": "z"}, "mirror is x"),
                            ({"mirror": "x", "new_print": "  "}, "the new print's name")):
            self.assertIn(said, self.forge("chat", "propose", chat=chat["key"], fails=True,
                                           stdin=json.dumps({"changes": [{"model": 1, **wrong}]})))
        shapes.write_stl(self.file("new.stl"), bracket())
        files = self.forge("chat", "open", "--json", "--file", self.file("new.stl"))
        self.assertIn("propose adding the file", self.forge("chat", "propose", chat=files["key"], fails=True,
                      stdin=json.dumps({"changes": [{"model": 1, "mirror": "x", "new_print": "Left"}]})))
        self.assertEqual(self.forge("chat", chat["id"], "offers")["offers"], [])

    def test_a_box_is_its_own_mirror(self):
        chat = self.forge("chat", "open", "--json", self.hook)
        self.assertIs(self.forge("chat", "look", stdin="{}", chat=chat["key"])["items"][0]["handed"], False)

    def test_set_and_slice_from_the_command(self):
        source = self.source_digest(self.bracket)
        made = self.forge("set", self.bracket, "mirror", "x", "--json")["changed"]
        self.assertEqual([(c["key"], c["was"], c["now"]) for c in made], [("mirror", "Off", "Left to right")])
        self.assertEqual(self.project(self.bracket)["mirror"], "x")
        self.forge("set", self.bracket, "mirror=off", "--json")
        self.assertIsNone(self.project(self.bracket)["mirror"])
        self.assertIn("mirror is x", self.forge("set", self.bracket, "mirror", "z", fails=True))
        shown = self.forge("slice", self.bracket, "--mirror", "y", "--json")
        self.assertEqual(shown["mirror"], "y")
        self.assertEqual(self.source_digest(self.bracket), source)


class Mirrored(unittest.TestCase):
    def test_its_faces_still_face_out(self):
        m = bracket()
        for axis in choices.MIRRORS:
            other = choices.mirrored(m, axis)
            self.assertAlmostEqual(other.volume(), m.volume(), places=6)     # positive: not inside out
            self.assertEqual(list(other.size()), list(m.size()))

    def test_a_big_model_is_told_by_its_moments(self):
        # After review: the space it fills is sampled over every triangle, minutes for a big model's first look
        import model_look
        with unittest.mock.patch.object(model_look, "HANDED_FILL_FACES", 10), \
                unittest.mock.patch.object(split, "fill_same", side_effect=AssertionError("sampled")):
            self.assertIs(model_look.handed(shapes.box(10, 20, 30)), False)
            self.assertIs(model_look.handed(bracket()), True)

    def test_a_print_not_mirrored_slices_as_before(self):
        self.assertEqual(choices.key({"infill": 20}), [20, None, None])
        self.assertEqual(choices.key({"mirror": "x"}), [None, None, None, "mirror", "x"])
        self.assertEqual([choices.mirror(v) for v in (None, "off", "auto", "X", "y")], [None, None, None, "x", "y"])


@unittest.skipUnless(shutil.which("prusa-slicer"), "needs prusa-slicer")
class WithPrusaSlicer(unittest.TestCase):
    setUp, file, forge, project = Mirror.setUp, Mirror.file, Mirror.forge, Mirror.project
    setUp_ = Mirror.setUp_

    def test_the_mirror_takes_the_same(self):
        self.env.pop("FORGE_PRUSA_SLICER")
        right = self.forge("slice", self.bracket, "--json")["estimate"]
        with open(self.file("Prints/%s/plate.gcode" % self.bracket), "rb") as f:
            was = f.read()
        left = self.forge("slice", self.bracket, "--mirror", "x", "--json")["estimate"]
        with open(self.file("Prints/%s/plate.gcode" % self.bracket), "rb") as f:
            self.assertNotEqual(f.read(), was)
        self.assertAlmostEqual(left["grams"], right["grams"], delta=0.05 * right["grams"])


if __name__ == "__main__":
    unittest.main()
