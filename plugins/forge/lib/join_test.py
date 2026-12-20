#!/usr/bin/env python3
"""Prints joined as one (#5495): a split's parts back as the very model they were split from, where the whole had each
piece (turned, upside down, off the bed), its settings and copies; other prints side by side; the joined ones in the
trash and back; a trash that fails keeps them all and makes nothing; and Claude's proposal of it, made only by the
user's accept. `.github/ci/check.py --test plugins/forge/lib/join_test.py`."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chat_fixture  # noqa: E402
import cli_test  # noqa: E402
import importer  # noqa: E402
import join  # noqa: E402
import mesh  # noqa: E402
import shapes  # noqa: E402
import split  # noqa: E402
import split_test  # noqa: E402
import threemf  # noqa: E402

COMMAND = cli_test.COMMAND


def clicker():
    """split_test's base and four caps (one in other triangles, one turned a quarter, one upside down), and a fifth
    cap hanging over the bed, as a designer may leave one"""
    return mesh.join([split_test.clicker(), split_test.moved(split_test.cap(), (60, 30, 7))])


def read(path):
    return mesh.repair(importer.read(path)[0])[0]


class Join(unittest.TestCase):
    # split_test's library in a throwaway home, without its tests
    setUp, file, forge, project = (split_test.Command.setUp, split_test.Command.file, split_test.Command.forge,
                                   split_test.Command.project)

    def source(self, pid):
        d = self.project(pid)
        return read(self.file("Prints/%s/source/%s" % (pid, d["model"])))

    def plate(self, pid):
        return threemf.read_object(self.file("Prints/%s/plate.3mf" % pid))

    def same_in_place(self, a, b):
        """The same model, each piece where it was: its box, volume and how its volume lies, unturned"""
        fa, fb = split.facts(a), split.facts(b)
        np.testing.assert_allclose(a.low(), b.low(), atol=1e-3)
        np.testing.assert_allclose(a.high(), b.high(), atol=1e-3)
        np.testing.assert_allclose(fa["mid"], fb["mid"], atol=1e-3)
        self.assertAlmostEqual(fa["volume"], fb["volume"], delta=fa["volume"] * 1e-5)
        np.testing.assert_allclose(fa["m2"], fb["m2"], atol=1e-6)
        np.testing.assert_allclose(fa["m3"], fb["m3"], atol=1e-6)
        self.assertEqual(len(split.pieces(a)), len(split.pieces(b)))

    def designers(self):
        threemf.write(self.file("clicker.3mf"), clicker(), [(0, 0)])
        with zipfile.ZipFile(self.file("clicker.3mf"), "a") as z:
            z.writestr("Metadata/Slic3r_PE.config", "; fill_density = 25%\n")
        pid = self.forge("add", self.file("clicker.3mf"), "--name", "Fidget Clicker", "--json")["id"]
        self.forge("slice", pid, "--material", "petg", "--copies", "2", "--json")
        return pid

    def test_a_split_joined_again_is_the_same_model(self):
        pid = self.designers()
        whole, laid = self.source(pid), self.plate(pid)
        done = self.forge("split", pid, "--part", "Base=1", "--part", "Key cap=2", "--json")
        self.assertEqual([x["copies"] for x in done["prints"]], [2, 10])
        joined = self.forge("join", "--group", "Fidget Clicker", "--json")
        self.assertTrue(joined["back"])
        self.assertEqual((joined["name"], joined["copies"], joined["group"]), ("Fidget Clicker", 2, None))
        self.same_in_place(whole, self.source(joined["id"]))
        self.same_in_place(laid, self.plate(joined["id"]))
        d = self.project(joined["id"])
        self.assertEqual((d["material"], d["from_designer"], d["settings"]["fill_density"]), ("petg", True, "25%"))
        self.assertEqual(self.forge("groups", "--json"), [])
        self.assertEqual(sorted(n for n in os.listdir(self.file("Prints")) if not n.startswith(".")), [joined["id"]])
        # The parts come back from the trash, as `trash`'s do
        for t in joined["trashed"]:
            self.forge("restore", t, "--json")
        self.assertEqual([(g["name"], len(g["parts"])) for g in self.forge("groups", "--json")], [("Fidget Clicker", 2)])

    def test_a_whole_chosen_otherwise_goes_back_so(self):
        """Its way up, size and mirror go to the parts and back: the joined one is the whole as it was printed"""
        shapes.write_stl(self.file("clicker.stl"), clicker())
        pid = self.forge("add", self.file("clicker.stl"), "--json")["id"]
        self.forge("slice", pid, "--down", "front", "--scale", "80", "--mirror", "x", "--json")
        laid = self.plate(pid)
        done = self.forge("split", pid, "--part", "Base=1", "--part", "Key cap=2", "--json")
        joined = self.forge("join", "--id", *[x["id"] for x in done["prints"]], "--json")
        d = self.project(joined["id"])
        self.assertEqual((d["down"], d["scale"], d["mirror"]), ("front", 80, "x"))
        self.same_in_place(laid, self.plate(joined["id"]))

    def test_other_prints_side_by_side(self):
        shapes.write_stl(self.file("a.stl"), shapes.box(30, 20, 10))
        shapes.write_stl(self.file("b.stl"), split_test.cap())
        a = self.forge("add", self.file("a.stl"), "--name", "Lid", "--json")["id"]
        b = self.forge("add", self.file("b.stl"), "--name", "Clip", "--json")["id"]
        self.forge("slice", b, "--copies", "3", "--material", "petg", "--json")
        self.assertIn("which material", self.forge("join", "Lid", "Clip", fails=True))
        joined = self.forge("join", "Lid", "Clip", "--material", "pla", "--json")
        self.assertFalse(joined["back"])
        self.assertEqual((joined["name"], joined["notes"]), ("Lid and Clip", ["Clip joined with one copy"]))
        d = self.project(joined["id"])
        self.assertEqual((d["down"], d["material"], d["copies"]), ("bottom", "pla", 1))
        both = self.plate(joined["id"])
        self.assertEqual(len(split.pieces(both)), 2)
        self.assertAlmostEqual(abs(both.volume()), 30 * 20 * 10 + abs(split_test.cap().volume()), delta=1)
        self.assertEqual(sorted(n for n in os.listdir(self.file("Prints")) if not n.startswith(".")), [joined["id"]])

    def test_some_of_a_split_keep_their_places_but_arent_the_whole(self):
        """Review: two of three parts were called the whole, put back, with its copies"""
        shapes.write_stl(self.file("three.stl"), mesh.join([clicker(), shapes.box(5, 5, 20, at=(0, 80, 0))]))
        pid = self.forge("add", self.file("three.stl"), "--name", "Clicker", "--url", "https://example.org/c", "--json")["id"]
        self.forge("slice", pid, "--copies", "2", "--json")
        kinds = self.forge("split", pid, "--json")["kinds"]
        spring = next(k["kind"] for k in kinds if k["size_mm"] == [5, 5, 20])
        base, cap = [k["kind"] for k in kinds if k["kind"] != spring and k["count"] == 1][0], \
            next(k["kind"] for k in kinds if k["count"] == 5)
        done = self.forge("split", pid, "--part", "Base=%d" % base, "--part", "Key cap=%d" % cap,
                          "--part", "Spring=%d" % spring, "--json")
        joined = self.forge("join", "Base", "Key cap", "--json")
        self.assertEqual((joined["back"], joined["in_place"], joined["name"], joined["copies"]),
                         (False, True, "Base and Key cap", 1))
        self.assertEqual(len(split.pieces(self.source(joined["id"]))), 6)
        # All three are the whole again, its source with it
        for t in joined["trashed"]:
            self.forge("restore", t, "--json")
        again = self.forge("join", "--id", *[x["id"] for x in done["prints"]], "--json")
        self.assertEqual((again["back"], again["name"], again["copies"]), (True, "Clicker", 2))
        self.assertEqual(self.project(again["id"])["url"], "https://example.org/c")

    def test_a_part_alone_joins_as_its_page_has_it(self):
        """Review: a key cap joined with another print brought its kind's five caps in the whole's turns, one in the air"""
        shapes.write_stl(self.file("clicker.stl"), clicker())
        pid = self.forge("add", self.file("clicker.stl"), "--json")["id"]
        self.forge("split", pid, "--part", "Base=1", "--part", "Key cap=2", "--json")
        shapes.write_stl(self.file("lid.stl"), shapes.box(30, 20, 10))
        self.forge("add", self.file("lid.stl"), "--name", "Lid", "--json")
        joined = self.forge("join", "Key cap", "Lid", "--json")
        self.assertFalse(joined["in_place"])
        both = self.plate(joined["id"])
        self.assertEqual(len(split.pieces(both)), 2)
        for piece in split.pieces(both):
            self.assertAlmostEqual(piece.low()[2], 0, places=3)

    def test_a_whole_alone_in_its_group_goes_back_to_it(self):
        """Review: the whole alone in a group lost it once joined again"""
        shapes.write_stl(self.file("clicker.stl"), clicker())
        pid = self.forge("add", self.file("clicker.stl"), "--name", "Clicker", "--json")["id"]
        self.forge("group", "Toys", pid, "--json")
        self.forge("split", pid, "--part", "Base=1", "--part", "Key cap=2", "--json")
        joined = self.forge("join", "--group", "Toys", "--json")
        self.assertEqual(joined["group"], "Toys")
        self.assertEqual(self.project(joined["id"])["group"], "Toys")

    def test_a_part_that_cant_go_keeps_them_all(self):
        """The trash failing for the second: the first comes back, and nothing is made"""
        for n in ("a", "b"):
            shapes.write_stl(self.file(n + ".stl"), shapes.box(10, 10, 10 if n == "a" else 5))
        ids = [self.forge("add", self.file(n + ".stl"), "--json")["id"] for n in ("a", "b")]
        env = dict(self.env, FORGE_LIBRARY=self.file("Prints"), XDG_STATE_HOME=self.file("state"))
        import library

        def trash(p):
            if p.id == ids[1]:
                raise library.LibraryError("the trash didn't work")
            return "a-trashed"
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(library, "trash", side_effect=trash), \
                mock.patch.object(library, "restore") as restore:
            with self.assertRaises(library.LibraryError):
                join.make([library.find(i) for i in ids])
            restore.assert_called_once_with("a-trashed")
        self.assertEqual(sorted(n for n in os.listdir(self.file("Prints")) if not n.startswith(".")), sorted(ids))

    def test_a_plate_isnt_joined(self):
        for n in ("a", "b"):
            shapes.write_stl(self.file(n + ".stl"), shapes.box(10, 10, 10 if n == "a" else 5))
        ids = [self.forge("add", self.file(n + ".stl"), "--json")["id"] for n in ("a", "b")]
        plate = self.forge("plate", *ids, "--json")["id"]
        self.assertIn("plate of several", self.forge("join", "--id", plate, ids[0], fails=True))
        self.assertIn("two or more", self.forge("join", "--id", ids[0], fails=True))

    def test_claude_proposes_and_the_user_accepts(self):
        shapes.write_stl(self.file("clicker.stl"), clicker())
        pid = self.forge("add", self.file("clicker.stl"), "--name", "Fidget Clicker", "--json")["id"]
        done = self.forge("split", pid, "--part", "Base=1", "--part", "Key cap=2", "--json")
        ids = [x["id"] for x in done["prints"]]
        chat = self.forge("chat", "open", "--json", *ids)
        self.assertIn("two or more", self.forge("chat", "join", stdin=json.dumps({"models": [1]}), chat=chat["key"], fails=True))
        self.forge("chat", "join", stdin=json.dumps({"models": [1, 2], "why": "One colour after all"}), chat=chat["key"])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertEqual((offer["kind"], offer["name"], offer["back"], [i["name"] for i in offer["items"]]),
                         ("join", "Fidget Clicker", True, sorted(["Base", "Key cap"])))
        self.assertEqual(len([n for n in os.listdir(self.file("Prints")) if not n.startswith(".")]), 2)     # nothing yet
        self.assertIn("answered by the user", self.forge("chat", chat["id"], "accept", offer["id"], chat=chat["key"], fails=True))
        chat_fixture.said(self.tmp.name, chat["key"], [("user", "Join them again"), ("assistant", "Proposed.")])
        out = self.forge("chat", chat["id"], "accept", offer["id"])
        self.assertEqual(out["join"]["name"], "Fidget Clicker")
        self.assertEqual(out["prints"], [out["open"]])
        self.assertEqual(self.project(out["open"])["name"], "Fidget Clicker")
        self.assertEqual(len(out["join"]["trashed"]), 2)
        self.assertEqual(self.forge("chat", "look", stdin="{}", chat=chat["key"])["proposals"][0]["join"],
                         sorted(["Base", "Key cap"]))


if __name__ == "__main__":
    unittest.main()
