#!/usr/bin/env python3
"""A model's separate pieces as prints of their own (#5490): the pieces found, those of one shape one kind however their
triangles go or they are turned, a mirrored one not; what only works together stays one; `nightforge split` writing them
as prints in a group with the original's settings, the whole in the trash and back; and Claude's proposal of it, made
only by the user's accept. `.github/ci/check.py --test plugins/forge/lib/split_test.py`."""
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
import mesh  # noqa: E402
import shapes  # noqa: E402
import split  # noqa: E402
import threemf  # noqa: E402

COMMAND = cli_test.COMMAND


def moved(m, by):
    return mesh.Mesh(m.v + by, m.f)


def cap():
    """A key cap of no symmetry: three bars along x, then y, then up, overlapping where they meet. Its mirror image is
    another shape, as a left hand is"""
    return mesh.join([shapes.box(10, 2, 2), shapes.box(2, 8, 2, at=(8, 0, 0)), shapes.box(2, 2, 6, at=(8, 6, 0))])


def finer(m):
    """The same shape in other triangles: each one cut in three at its middle, as a slicer's cut leaves them"""
    v, f = list(m.v), []
    for a, b, c in m.f.tolist():
        v.append(m.v[[a, b, c]].mean(axis=0))
        n = len(v) - 1
        f += [(a, b, n), (b, c, n), (c, a, n)]
    return mesh.Mesh(v, f)


def turned(m, matrix):
    t = m.turned(matrix)
    return moved(t, -t.low())


QUARTER_Z = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
UPSIDE_DOWN = [[1, 0, 0], [0, -1, 0], [0, 0, -1]]
MIRROR_X = [[-1, 0, 0], [0, 1, 0], [0, 0, 1]]


def clicker():
    """A base and four key caps, laid out as a designer would: one as drawn, one in other triangles, one turned a quarter,
    one upside down"""
    return mesh.join([shapes.box(60, 20, 10), moved(cap(), (0, 30, 0)), moved(finer(cap()), (15, 30, 0)),
                      moved(turned(cap(), QUARTER_Z), (30, 30, 0)), moved(turned(cap(), UPSIDE_DOWN), (45, 30, 0))])


def mirrored(m):
    t = turned(m, MIRROR_X)
    return mesh.Mesh(t.v, t.f[:, ::-1])         # a mirror turns the triangles inside out


class Pieces(unittest.TestCase):
    def kinds(self, m):
        return split.kinds(mesh.repair(m)[0])

    def test_identical_pieces_are_one_kind(self):
        found = self.kinds(clicker())
        self.assertEqual([k["count"] for k in found], [1, 4])
        self.assertEqual(found[0]["size_mm"], [60, 20, 10])

    def test_a_mirrored_piece_is_another_kind(self):
        found = self.kinds(mesh.join([moved(cap(), (0, 0, 0)), moved(cap(), (20, 0, 0)), moved(mirrored(cap()), (40, 0, 0))]))
        self.assertEqual(sorted(k["count"] for k in found), [1, 2])

    def test_a_propeller_turning_the_other_way_is_another_kind(self):
        """Review: three like blades round a hub make the moments of it and its mirror image the same; the space they fill
        isn't"""
        blade = mesh.join([shapes.box(10, 2, 2, at=(4.5, -1, -5)), shapes.box(10, 2, 2, at=(4.5, 0.9, -3.1)),
                           shapes.box(10, 2, 2, at=(4.5, 2.8, -1.2))])
        c, s_ = np.cos(2 * np.pi / 3), np.sin(2 * np.pi / 3)
        third = np.array([[c, -s_, 0], [s_, c, 0], [0, 0, 1]])
        prop = mesh.join([shapes.box(10, 10, 10, at=(-5, -5, -5)), blade, blade.turned(third), blade.turned(third @ third)])
        prop = moved(prop, -prop.low())
        found = self.kinds(mesh.join([prop, moved(prop, (40, 0, 0)), moved(mirrored(prop), (80, 0, 0))]))
        self.assertEqual(sorted(k["count"] for k in found), [1, 2])

    def test_what_works_together_stays_one(self):
        """A hollow box's inner wall, and a part inside another's box (print in place), are one piece; a crumb goes with
        the nearest"""
        inner = shapes.box(20, 20, 20, at=(5, 5, 5))
        hollow = mesh.join([shapes.box(30, 30, 30), mesh.Mesh(inner.v, inner.f[:, ::-1])])
        inside = mesh.join([shapes.box(30, 30, 10, at=(50, 0, 0)), shapes.box(4, 4, 4, at=(60, 10, 3))])
        crumb = shapes.box(0.5, 0.5, 0.5, at=(0, 40, 0))
        found = self.kinds(mesh.join([hollow, inside, crumb]))
        self.assertEqual(sum(k["count"] for k in found), 2)

    def test_the_plan_is_checked(self):
        found = self.kinds(clicker())
        for parts, said in (([{"name": "Base", "kinds": [1]}], "two or more"),
                            ([{"name": "Base", "kinds": [1]}, {"name": "Cap", "kinds": [1]}], "give it once"),
                            ([{"name": "Base", "kinds": [1]}, {"name": "Cap", "kinds": [3]}], "from 1 to 2"),
                            ([{"name": "Base", "kinds": [1]}, {"name": "base", "kinds": [2]}], "two parts are called")):
            with self.assertRaises(split.SplitError) as e:
                split.planned(found, parts)
            self.assertIn(said, str(e.exception))
        with self.assertRaises(split.SplitError) as e:
            split.planned(found + [{"kind": 3}], [{"name": "Base", "kinds": [1]}, {"name": "Cap", "kinds": [2]}])
        self.assertIn("isn't in any part", str(e.exception))


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "FORGE_", "NIGHTDRIVE_"))}
        os.mkdir(self.file("bin"))
        with open(self.file("bin/slicer"), "w", encoding="ascii") as f:
            f.write(cli_test.SLICER)
        os.chmod(self.file("bin/slicer"), 0o755)
        self.env.update(HOME=self.tmp.name, FORGE_PRUSA_SLICER=self.file("bin/slicer"), NIGHTDRIVE_CLAUDE="/bin/true",
                        FORGE_OCTOPRINT_URL="http://127.0.0.1:9", FORGE_OCTOPRINT_KEY=shapes.KEY)

    def file(self, name):
        return os.path.join(self.tmp.name, name)

    def forge(self, *args, stdin=None, chat=None, fails=False):
        env = dict(self.env, **({"NIGHTDRIVE_CHAT": chat} if chat else {}))
        r = subprocess.run([COMMAND, *args], env=env, capture_output=True, text=True, input=stdin or "", timeout=100)
        self.assertEqual(r.returncode != 0, fails, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stderr if fails else json.loads(r.stdout)

    def project(self, pid):
        with open(self.file("Prints/%s/project.json" % pid), encoding="utf-8") as f:
            return json.load(f)

    def designers_clicker(self):
        """A 3MF its designer saved in a slicer: laid their way, with their infill"""
        threemf.write(self.file("clicker.3mf"), clicker(), [(0, 0)])
        with zipfile.ZipFile(self.file("clicker.3mf"), "a") as z:
            z.writestr("Metadata/Slic3r_PE.config", "; fill_density = 25%\n; perimeters = 3\n")
        return self.forge("add", self.file("clicker.3mf"), "--name", "Fidget Clicker", "--json")["id"]

    def test_split_into_a_group_and_back(self):
        pid = self.designers_clicker()
        self.forge("slice", pid, "--material", "petg", "--copies", "2", "--json")
        seen = self.forge("split", pid, "--json")
        self.assertEqual([(k["kind"], k["count"]) for k in seen["kinds"]], [(1, 1), (2, 4)])
        self.assertEqual(seen["group"], "Fidget Clicker")
        done = self.forge("split", pid, "--part", "Base=1", "--part", "Key cap=2", "--json")
        self.assertEqual([(x["name"], x["copies"]) for x in done["prints"]], [("Base", 2), ("Key cap", 8)])
        self.assertEqual(done["group"], "Fidget Clicker")
        self.assertFalse(os.path.exists(self.file("Prints/%s" % pid)))
        groups = self.forge("groups", "--json")
        self.assertEqual([(g["name"], len(g["parts"])) for g in groups], [("Fidget Clicker", 2)])
        for x in done["prints"]:
            d = self.project(x["id"])
            # The original's settings, and its designer's: laid as they drew it, their infill
            self.assertEqual((d["material"], d["from_designer"], d["settings"]["fill_density"], d["split_from"]),
                             ("petg", True, "25%", "Fidget Clicker"))
            self.assertGreater(self.forge("slice", x["id"], "--json")["estimate"]["grams"], 0)
        cap = self.project(done["prints"][1]["id"])
        self.assertEqual(cap["size"], [10, 8, 6])
        # The whole comes back from the trash, as `trash`'s does
        self.forge("restore", done["trashed"], "--json")
        self.assertEqual(self.project(pid)["name"], "Fidget Clicker")

    def test_a_whole_that_cant_go_keeps_none_of_its_parts(self):
        """Review: the trash failing after the parts were made took none of them back, and a second try made them twice"""
        shapes.write_stl(self.file("clicker.stl"), clicker())
        pid = self.forge("add", self.file("clicker.stl"), "--json")["id"]
        env = dict(self.env, FORGE_LIBRARY=self.file("Prints"), XDG_STATE_HOME=self.file("state"))
        import library
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(library, "trash", side_effect=library.LibraryError("the trash didn't work")):
            with self.assertRaises(library.LibraryError):
                split.make(library.find(pid), [{"name": "Base", "kinds": [1]}, {"name": "Cap", "kinds": [2]}])
        self.assertEqual(sorted(n for n in os.listdir(self.file("Prints")) if not n.startswith(".")), [pid])
        self.assertEqual(self.forge("groups", "--json"), [])

    def test_copies_that_dont_fit_are_said(self):
        """Review: pieces past what fits the bed were left out without a word"""
        boards = [shapes.box(120, 120, 2, at=(130 * i, 0, 0)) for i in range(3)]
        shapes.write_stl(self.file("boards.stl"), mesh.join([shapes.box(10, 10, 10, at=(0, 200, 0)), *boards]))
        pid = self.forge("add", self.file("boards.stl"), "--json")["id"]
        kinds = self.forge("split", pid, "--json")["kinds"]
        board = next(k["kind"] for k in kinds if k["count"] == 3)
        done = self.forge("split", pid, "--part", "Board=%d" % board, "--part", "Foot=%d" % (3 - board), "--json")
        self.assertEqual(done["notes"], ["Board: only 1 of 3 fit on the bed"])

    def test_one_piece_is_nothing_to_split(self):
        shapes.write_stl(self.file("one.stl"), cap())
        pid = self.forge("add", self.file("one.stl"), "--json")["id"]
        self.assertEqual(len(self.forge("split", pid, "--json")["kinds"]), 1)
        self.assertIn("nothing to split", self.forge("split", pid, "--part", "A=1", "--part", "B=1", fails=True))
        self.assertTrue(os.path.exists(self.file("Prints/%s" % pid)))

    def test_claude_proposes_and_the_user_accepts(self):
        """Claude's split is a card; accepting makes the group, a card of each part in the conversation, and Claude's
        next look says the whole is gone"""
        shapes.write_stl(self.file("clicker.stl"), clicker())
        pid = self.forge("add", self.file("clicker.stl"), "--name", "Fidget Clicker", "--json")["id"]
        chat = self.forge("chat", "open", "--json", pid)
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])
        self.assertEqual([k["count"] for k in look["items"][0]["pieces"]], [1, 4])
        args = {"model": 1, "parts": [{"name": "Base", "kinds": [1]}, {"name": "Key cap", "kinds": [2]}]}
        self.assertIn("give it once", self.forge("chat", "split", stdin=json.dumps(
            {"model": 1, "parts": [{"name": "Base", "kinds": [1]}, {"name": "Base 2", "kinds": [1]}]}), chat=chat["key"], fails=True))
        self.forge("chat", "split", stdin=json.dumps(args), chat=chat["key"])
        self.assertTrue(os.path.exists(self.file("Prints/%s" % pid)))          # nothing made before the accept
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertEqual((offer["kind"], [(i["name"], i["copies"]) for i in offer["items"]], offer["group"]),
                         ("split", [("Base", 1), ("Key cap", 4)], {"name": "Fidget Clicker", "joins": False}))
        # Only the user answers: never from the conversation's own commands
        self.assertIn("answered by the user", self.forge("chat", chat["id"], "accept", offer["id"], chat=chat["key"], fails=True))
        chat_fixture.said(self.tmp.name, chat["key"], [("user", "Separate the caps"), ("assistant", "Proposed.")])
        out = self.forge("chat", chat["id"], "accept", offer["id"])
        self.assertEqual(out["split"]["group"], "Fidget Clicker")
        self.assertFalse(os.path.exists(self.file("Prints/%s" % pid)))
        thread = self.forge("chat", chat["id"], "show", "--json")["thread"]
        self.assertEqual([i["title"] for i in thread[-1]["from"]["items"]], ["Base", "Key cap"])
        gone = self.forge("chat", "look", stdin="{}", chat=chat["key"])["items"][0]
        self.assertFalse(gone["in_library"])
        self.assertEqual(self.forge("chat", "look", stdin="{}", chat=chat["key"])["proposals"][0]["parts"],
                         ["Base ×1", "Key cap ×4"])

    def test_an_accept_after_the_model_changed_makes_nothing(self):
        shapes.write_stl(self.file("clicker.stl"), clicker())
        pid = self.forge("add", self.file("clicker.stl"), "--json")["id"]
        chat = self.forge("chat", "open", "--json", pid)
        self.forge("chat", "split", stdin=json.dumps({"model": 1, "parts": [{"name": "Base", "kinds": [1]},
                                                                             {"name": "Key cap", "kinds": [2]}]}), chat=chat["key"])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]["id"]
        d = self.project(pid)
        shapes.write_stl(self.file("Prints/%s/source/%s" % (pid, d["model"])), mesh.join([shapes.box(60, 20, 10), cap()]))
        d["sha256"] = "changed"
        with open(self.file("Prints/%s/project.json" % pid), "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.assertIn("changed since", self.forge("chat", chat["id"], "accept", offer, fails=True))
        self.assertEqual(sorted(os.listdir(self.file("Prints"))), [pid])
        self.assertEqual(len(self.forge("chat", chat["id"], "offers")["offers"]), 1)      # open again


if __name__ == "__main__":
    unittest.main()
