#!/usr/bin/env python3
"""What the user's accept of Claude's proposal does to the models (#5403): the files it adds, its cards, copies and choices, and one that
fails partway. `.github/ci/check.py --test plugins/forge/lib/model_accept_test.py`."""
import json
import os
import shutil
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import model_chat_test  # noqa: E402
import shapes  # noqa: E402


class Accept(unittest.TestCase):
    # ModelChat's fixture, not its tests: taken from the class, not imported by name, or unittest would run them here too
    setUp, file, forge, project, propose = (model_chat_test.ModelChat.setUp, model_chat_test.ModelChat.file, model_chat_test.ModelChat.forge,
                                            model_chat_test.ModelChat.project, model_chat_test.ModelChat.propose)

    def plate_copies(self, pid):
        with zipfile.ZipFile(self.file("Prints/%s/plate.3mf" % pid)) as z:
            return z.read("3D/3dmodel.model").decode().count("<item ")

    def test_files_added_as_claude_saw_them(self):
        shapes.write_stl(self.file("new.stl"), shapes.box(20, 20, 20))
        chat = self.forge("chat", "open", "--json", "--file", self.file("new.stl"))
        self.assertEqual(chat["kind"], "files")
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])
        self.assertFalse(look["items"][0]["in_library"])
        self.assertFalse(os.path.exists(self.file("Prints/new")))           # studied, not added
        self.propose(chat, changes=[{"model": 1, "material": "petg", "infill": 25, "copies": 2}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        out = self.forge("chat", chat["id"], "accept", offer["id"])
        added = self.project(out["open"])
        self.assertEqual((added["material"], added["infill"], added["copies"]), ("petg", 25, 2))
        # One changed since Claude looked at it isn't added
        shapes.write_stl(self.file("other.stl"), shapes.box(15, 15, 15))
        chat = self.forge("chat", "open", "--json", "--file", self.file("other.stl"))
        self.propose(chat, changes=[{"model": 1, "infill": 20}])
        shapes.write_stl(self.file("other.stl"), shapes.box(16, 15, 15))
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertIn("changed since Claude", self.forge("chat", chat["id"], "accept", offer["id"], fails=True))
        self.assertFalse(os.path.exists(self.file("Prints/other")))
        self.assertEqual(len(self.forge("chat", chat["id"], "offers")["offers"]), 1)      # open again

    def test_what_an_accept_added_is_a_card(self):
        """#5469: the prints an accept added are a card in the conversation where they were proposed, by their id, and
        stay there (its session's file, read again by show); a change to prints already there is none"""
        import chat_fixture
        shapes.write_stl(self.file("clicker.stl"), shapes.box(20, 20, 8))
        chat = self.forge("chat", "open", "--json", "--file", self.file("clicker.stl"))
        chat_fixture.said(self.tmp.name, chat["key"], [("user", "Add it"), ("assistant", "Proposed: PLA, 15 %.")])
        self.propose(chat, changes=[{"model": 1, "material": "pla"}])
        out = self.forge("chat", chat["id"], "accept", self.forge("chat", chat["id"], "offers")["offers"][0]["id"])
        thread = self.forge("chat", chat["id"], "show", "--json")["thread"]
        self.assertEqual(thread[-1]["from"], {"kind": "items", "items": [{"ref": out["open"], "title": "clicker"}]})
        # A change to a print in the library adds no card
        models = self.forge("chat", "open", "--json", self.hook)
        chat_fixture.said(self.tmp.name, models["key"], [("user", "PETG?"), ("assistant", "Yes.")])
        self.propose(models, changes=[{"model": 1, "material": "petg"}])
        self.forge("chat", models["id"], "accept", self.forge("chat", models["id"], "offers")["offers"][0]["id"])
        self.assertEqual([l["kind"] for l in self.forge("chat", models["id"], "show", "--json")["thread"]], ["text", "text"])

    def test_an_accept_that_failed_midway_still_tells_what_it_added(self):
        """Review (#5469): A added, then B changed since Claude looked: A's card at once, as the retry finds it in the
        library already (not new), and B's on the retry"""
        import chat_fixture
        shapes.write_stl(self.file("a.stl"), shapes.box(20, 20, 8))
        shapes.write_stl(self.file("b.stl"), shapes.box(15, 15, 8))
        chat = self.forge("chat", "open", "--json", "--file", self.file("a.stl"), self.file("b.stl"))
        chat_fixture.said(self.tmp.name, chat["key"], [("user", "Add them"), ("assistant", "Proposed.")])
        self.propose(chat, changes=[{"model": 1, "material": "pla"}, {"model": 2, "material": "pla"}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]["id"]
        shapes.write_stl(self.file("b.stl"), shapes.box(16, 15, 8))
        self.assertIn("changed since Claude", self.forge("chat", chat["id"], "accept", offer, fails=True))
        shapes.write_stl(self.file("b.stl"), shapes.box(15, 15, 8))
        self.forge("chat", chat["id"], "accept", offer)
        thread = self.forge("chat", chat["id"], "show", "--json")["thread"]
        told = [i["title"] for l in thread if l["kind"] == "added" for i in l["from"]["items"]]
        self.assertEqual(sorted(told), ["a", "b"])

    def test_a_file_in_the_library_already(self):
        """Review: its card said Add, and accept changed the print that is there"""
        chat = self.forge("chat", "open", "--json", "--file", self.file("tall.stl"))
        self.assertIn("it is so already", self.forge("chat", "propose", chat=chat["key"], fails=True,
                                                     stdin=json.dumps({"changes": [{"model": 1, "material": "pla"}]})))
        self.propose(chat, changes=[{"model": 1, "infill": 20}])
        item = self.forge("chat", chat["id"], "offers")["offers"][0]["items"][0]
        self.assertEqual((item["existing"], item["was"]["infill"], item["to"]), ("tall", None, {"infill": 20}))
        out = self.forge("chat", chat["id"], "accept", self.forge("chat", chat["id"], "offers")["offers"][0]["id"])
        self.assertIn("in the library already", out["notes"][0])
        self.assertEqual((out["prints"], self.project(self.tall)["infill"]), ([self.tall], 20))
        self.assertEqual(sorted(os.listdir(self.file("Prints"))), sorted([self.hook, self.tall]))

    def test_another_model_of_a_zip_has_forges_way_up(self):
        with zipfile.ZipFile(self.file("two.zip"), "w") as z:
            for name, box in (("a.stl", shapes.box(10, 20, 30)), ("b.stl", shapes.box(40, 10, 10))):
                shapes.write_stl(self.file(name), box)
                z.write(self.file(name), name)
        pid = self.forge("add", self.file("two.zip"), "--json")["id"]
        self.forge("slice", pid, "--down", "top", "--json")
        other = next(m for m in self.project(pid)["models"] if m != self.project(pid)["model"])
        self.forge("slice", pid, "--model=" + other, "--down", "top", "--json")
        self.assertEqual((self.project(pid)["model"], self.project(pid)["down"]), (other, None))

    @unittest.skipUnless(shutil.which("openscad"), "needs OpenSCAD")
    def test_a_templates_brim_stays(self):
        """Review: another way up made it printable again without the brim its template gives"""
        pid = self.forge("make", "cable-holder", "--json")["id"]
        brim = self.project(pid)["settings"].get("brim_width")
        self.assertTrue(brim)
        for side in ("left", "auto"):
            self.forge("slice", pid, "--down", side, "--json")
            self.assertEqual(self.project(pid)["settings"].get("brim_width"), brim)

    def test_plus_from_a_labels_ranges(self):
        """"Make PLA+ settings, 230–250 °C, print speed 40–100 mm/s" (#5527): a new material from PLA, its values inside
        the ranges on the card before anything is kept, the top speed as the most flow; one press makes it"""
        chat = self.forge("chat", "open", "--json", self.hook)
        out = self.forge("chat", "material", chat=chat["key"], stdin=json.dumps({
            "action": "new", "name": "PLA+", "from": "pla", "settings": {"nozzle": 240, "max_volumetric_speed": 7.9},
            "why": "240 °C, the middle of 230–250; 100 mm/s at 0.2 mm layers is about 7.9 mm³/s"}))
        self.assertEqual(out["card"]["values"], ["Nozzle: 205 °C → 240 °C", "Nozzle, first layer: 210 °C → 245 °C",
                                                 "Most flow: 12 mm³/s → 7.9 mm³/s"])
        self.assertEqual({m["id"] for m in self.forge("material", "--json")}, {"pla", "petg"})     # nothing made yet
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertEqual((offer["kind"], offer["action"], offer["from_name"]), ("material", "new", "PLA"))
        done = self.forge("chat", chat["id"], "accept", offer["id"])["material"]
        self.assertEqual((done["id"], done["name"]), ("pla-plus", "PLA+"))
        made = self.forge("material", "show", "pla-plus", "--json")
        self.assertEqual((made["base"], made["nozzle"]), ("pla", 240))
        self.assertTrue(230 <= made["nozzle"] <= 250)
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])
        self.assertEqual(next(m for m in look["materials"] if m["id"] == "pla-plus")["made_from"], "pla")
        self.assertEqual(look["proposals"][0]["material"]["name"], "PLA+")
        # A print in it, then renamed and deleted through cards: the print keeps it, then goes back to PLA
        self.forge("set", self.hook, "material", "pla-plus", "--json")
        for args, said in ((("action", "rename"), ("material", "PLA+"), ("name", "PLA Plus")), "PLA Plus"), \
                          ((("action", "delete"), ("material", "pla-plus")), "PLA Plus"):
            out = self.forge("chat", "material", chat=chat["key"], stdin=json.dumps(dict(args)))
            oid = out["proposal"]
            self.assertEqual(self.project(self.hook)["material"], "pla-plus")      # not before the press
            self.assertEqual(self.forge("chat", chat["id"], "accept", oid)["material"]["name"], said)
        self.assertEqual(out["card"]["prints_back_in_base"], 1)
        self.assertEqual(self.project(self.hook)["material"], "pla")
        for wrong, said in (({"action": "delete", "material": "pla"}, "one of Forge's own"),
                            ({"action": "new", "name": "PLA", "from": "pla"}, "there is a material PLA"),
                            ({"action": "new", "name": "Hot", "from": "pla", "settings": {"nozzle": 400}}, "Nozzle is"),
                            ({"action": "new", "name": "Hot", "from": "pla", "settings": {"layer_height": 0.1}}, "print's setting")):
            self.assertIn(said, self.forge("chat", "material", stdin=json.dumps(wrong), chat=chat["key"], fails=True))

    def test_a_side_that_fits_fewer_copies(self):
        """Review: a side down chosen with more copies than then fit left plate.3mf turned and project.json as it was"""
        shapes.write_stl(self.file("plate.stl"), shapes.box(5, 100, 100))
        pid = self.forge("add", self.file("plate.stl"), "--json")["id"]
        for side in ("left", "front", "bottom", "top", "back", "right", "auto"):
            most = self.project(pid)["max_copies"]
            shown = self.forge("slice", pid, "--copies", str(most), "--down", side, "--json")
            d = self.project(pid)
            self.assertEqual((shown["copies"], d["copies"], d["down"]), (min(most, d["max_copies"]), shown["copies"], None if side == "auto" else side))
            self.assertEqual(self.plate_copies(pid), d["copies"])

    def test_one_that_fails_partway_waits_again(self):
        chat = self.forge("chat", "open", "--json", self.hook, self.tall)
        n = {i["name"]: i["n"] for i in chat["items"]}
        self.propose(chat, changes=[{"model": n["hook"], "infill": 20}, {"model": n["tall"], "infill": 30}])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]["id"]
        self.forge("trash", self.tall, "--json")
        self.assertIn("hook changed, then", self.forge("chat", chat["id"], "accept", offer, fails=True))
        self.assertEqual([o["id"] for o in self.forge("chat", chat["id"], "offers")["offers"]], [offer])


if __name__ == "__main__":
    unittest.main()
