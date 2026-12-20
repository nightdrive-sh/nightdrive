#!/usr/bin/env python3
"""A print cut in two by a plane (#5496): PrusaSlicer's cut gives two closed halves, where they were in the whole, their
measures and volumes adding up to its, across x and y as well as at a height; `nightforge cut` making them prints of
their own in a group with a material each, the whole in the trash and back; and Claude's proposal of it, with the cut
drawn on the model, made only by the user's accept. Needs PrusaSlicer, as the cut is its.
`.github/ci/check.py --test plugins/forge/lib/cut_test.py`."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chat_fixture  # noqa: E402
import cli_test  # noqa: E402
import cut  # noqa: E402
import mesh  # noqa: E402
import shapes  # noqa: E402

COMMAND = cli_test.COMMAND


def ell():
    """An L: a long flat bar and an upright at its end, too long for a bed of 220 mm"""
    return mesh.repair(mesh.join([shapes.box(260, 40, 10), shapes.box(20, 40, 60, at=(240, 0, 0))]))[0].on_bed()


def closed(m):
    """Whole: every edge has its neighbour, nothing had to be filled, and it faces out"""
    _, fixed = mesh.repair(m)
    return fixed == {"filled": 0, "flipped": False, "open": 0}


@unittest.skipUnless(shutil.which("prusa-slicer"), "needs prusa-slicer: the cut is its")
class Halves(unittest.TestCase):
    def check(self, whole, axis, at):
        low, high = cut.cut_mesh(whole, axis, at)
        k = cut.AXES[axis]
        self.assertTrue(closed(low) and closed(high))
        # Where they were: one ends at the cut, the other begins there, and together they are the whole's measures
        self.assertAlmostEqual(low.high()[k], whole.low()[k] + at, places=3)
        self.assertAlmostEqual(high.low()[k], whole.low()[k] + at, places=3)
        self.assertAlmostEqual(low.size()[k] + high.size()[k], whole.size()[k], places=3)
        np.testing.assert_allclose(mesh.join([low, high]).low(), whole.low(), atol=1e-3)
        np.testing.assert_allclose(mesh.join([low, high]).high(), whole.high(), atol=1e-3)
        self.assertAlmostEqual(low.volume() + high.volume(), whole.volume(), delta=whole.volume() * 1e-4)
        return low, high

    def test_a_ball_at_a_height(self):
        ball = mesh.repair(shapes.ball(30))[0].on_bed()
        low, high = self.check(ball, "z", 20)
        self.assertLess(low.volume(), high.volume())

    def test_an_ell_across_its_length(self):
        low, high = self.check(ell(), "x", 130)
        self.assertEqual([round(float(x)) for x in low.size()], [130, 40, 10])
        self.assertEqual([round(float(x)) for x in high.size()], [130, 40, 60])
        self.check(ell(), "y", 15)

    def test_a_cut_at_an_end_is_refused(self):
        for at in (0.5, 259.5, "middle"):
            with self.assertRaises(cut.CutError):
                cut.cut_mesh(ell(), "x", at)
        with self.assertRaises(cut.CutError):
            cut.cut_mesh(ell(), "w", 10)

    def test_a_half_that_fits_lying_down_fits(self):
        """Review: a half Forge would print lying on another side was told too big, and Claude moved a good cut"""
        post = mesh.repair(shapes.box(20, 20, 300))[0].on_bed()
        found = cut.facts(cut.cut_mesh(post, "z", 45), "z", (220, 220, 250))
        self.assertEqual([x["fits"] for x in found], [True, True])
        found = cut.facts(cut.cut_mesh(ell(), "x", 10), "x", (100, 100, 100))
        self.assertEqual([x["fits"] for x in found], [True, False])

    def test_a_killed_cuts_halves_are_swept(self):
        """Review: a cut killed while it added its halves left their folder in the library for good"""
        import library
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home)
        with unittest.mock.patch.dict(os.environ, {"FORGE_LIBRARY": home}):
            left = os.path.join(home, ".cut-abcd1234")
            os.mkdir(left)
            os.utime(left, (1, 1))
            library.sweep()
            self.assertFalse(os.path.exists(left))

    def test_its_picture(self):
        path = os.path.join(tempfile.mkdtemp(), "cut.png")
        self.addCleanup(shutil.rmtree, os.path.dirname(path))
        cut.picture(cut.cut_mesh(ell(), "x", 130), "x", path)
        with open(path, "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")


@unittest.skipUnless(shutil.which("prusa-slicer"), "needs prusa-slicer: the cut is its")
class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "FORGE_", "NIGHTDRIVE_"))}
        self.env.update(HOME=self.tmp.name, NIGHTDRIVE_CLAUDE="/bin/true",
                        FORGE_OCTOPRINT_URL="http://127.0.0.1:9", FORGE_OCTOPRINT_KEY=shapes.KEY)

    def file(self, name):
        return os.path.join(self.tmp.name, name)

    def forge(self, *args, stdin=None, chat=None, fails=False):
        env = dict(self.env, **({"NIGHTDRIVE_CHAT": chat} if chat else {}))
        r = subprocess.run([COMMAND, *args], env=env, capture_output=True, text=True, input=stdin or "", timeout=200)
        self.assertEqual(r.returncode != 0, fails, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stderr if fails else json.loads(r.stdout)

    def project(self, pid):
        with open(self.file("Prints/%s/project.json" % pid), encoding="utf-8") as f:
            return json.load(f)

    def tower(self):
        """40 × 30 × 300 mm: taller than the bed, so Forge lays it down and makes it smaller"""
        shapes.write_stl(self.file("tower.stl"), shapes.box(40, 30, 300))
        return self.forge("add", self.file("tower.stl"), "--name", "Tower", "--json")["id"]

    def test_too_big_cut_into_halves_that_fit_and_back(self):
        pid = self.tower()
        self.forge("slice", pid, "--copies", "1", "--json")
        seen = self.forge("cut", pid, "z", "150", "--json")
        self.assertEqual(seen["size_mm"], [40, 30, 300])
        self.assertEqual([(x["side"], x["size_mm"], x["fits"], x["closed"]) for x in seen["parts"]],
                         [("bottom", [40, 30, 150], True, True), ("top", [40, 30, 150], True, True)])
        self.assertTrue(os.path.exists(self.file("Prints/%s" % pid)))          # a look makes nothing
        done = self.forge("cut", pid, "z", "150", "--name", "Lower", "--name", "Upper",
                          "--material", "pla", "--material", "petg", "--json")
        self.assertEqual(([x["name"] for x in done["prints"]], done["group"], done["notes"]),
                         (["Lower", "Upper"], "Tower", []))
        self.assertFalse(os.path.exists(self.file("Prints/%s" % pid)))
        heights = 0
        for x, material in zip(done["prints"], ("pla", "petg"), strict=True):
            d = self.project(x["id"])
            # At full size and lying as cut, each in its own material: the two colours' case too
            self.assertEqual((d["material"], d["down"], d["scale_now"], d["group"], d["cut_from"]),
                             (material, "bottom", 100.0, "Tower", "Tower"))
            heights += d["size"][2]
        self.assertEqual(heights, 300)
        self.assertEqual([(g["name"], len(g["parts"])) for g in self.forge("groups", "--json")], [("Tower", 2)])
        self.forge("restore", done["trashed"], "--json")
        self.assertEqual(self.project(pid)["name"], "Tower")

    def test_a_bad_cut_makes_nothing(self):
        pid = self.tower()
        self.assertIn("cut between", self.forge("cut", pid, "z", "300", "--name", "A", "--name", "B", fails=True))
        self.assertIn("no such material", self.forge("cut", pid, "z", "100", "--name", "A", "--name", "B",
                                                     "--material", "gold", fails=True))
        self.assertIn("give --name twice", self.forge("cut", pid, "z", "100", "--name", "A", fails=True))
        self.assertEqual(sorted(n for n in os.listdir(self.file("Prints")) if not n.startswith(".")), [pid])

    def test_claude_proposes_and_the_user_accepts(self):
        """Claude's cut is a card with its picture; accepting makes the halves, and Claude's next look says the whole
        is gone"""
        pid = self.tower()
        chat = self.forge("chat", "open", "--json", pid)
        look = self.forge("chat", "look", stdin="{}", chat=chat["key"])["items"][0]
        self.assertEqual(look["size_before_fitting_mm"], [40, 30, 300])
        self.assertIn("cut between", self.forge("chat", "cut", stdin=json.dumps(
            {"model": 1, "axis": "z", "at": 299.5, "parts": [{"name": "A"}, {"name": "B"}]}), chat=chat["key"], fails=True))
        # A cut along its length leaves both 300 mm long, which no side fits: told, so Claude can propose another
        said = self.forge("chat", "cut", stdin=json.dumps({"model": 1, "axis": "x", "at": 10,
                                                           "parts": [{"name": "Left"}, {"name": "Right"}]}), chat=chat["key"])
        self.assertEqual([x["fits"] for x in said["parts"]], [False, False])
        self.assertIn("doesn't fit the bed", said["note"])
        said = self.forge("chat", "cut", stdin=json.dumps(
            {"model": 1, "axis": "z", "at": 150, "replaces": said["proposal"], "why": "Both halves fit",
             "parts": [{"name": "Base", "material": "petg"}, {"name": "Top"}]}), chat=chat["key"])
        self.assertTrue(os.path.exists(self.file("Prints/%s" % pid)))          # nothing made before the accept
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]
        self.assertEqual((offer["kind"], offer["axis"], offer["at"], offer["group"]),
                         ("cut", "z", 150, {"name": "Tower", "joins": False}))
        self.assertEqual([(i["name"], i["side"], i["material"], i["size_mm"], i["fits"]) for i in offer["items"]],
                         [("Base", "bottom", "petg", [40, 30, 150], True), ("Top", "top", "pla", [40, 30, 150], True)])
        self.assertTrue(os.path.isfile(offer["picture"]))
        self.assertIn("answered by the user", self.forge("chat", chat["id"], "accept", offer["id"], chat=chat["key"], fails=True))
        chat_fixture.said(self.tmp.name, chat["key"], [("user", "Cut it so it fits"), ("assistant", "Proposed.")])
        out = self.forge("chat", chat["id"], "accept", offer["id"])
        self.assertEqual((out["split"]["group"], out["split"]["cut"]), ("Tower", True))
        self.assertFalse(os.path.exists(self.file("Prints/%s" % pid)))
        self.assertEqual([self.project(i)["material"] for i in out["prints"]], ["petg", "pla"])
        after = self.forge("chat", "look", stdin="{}", chat=chat["key"])
        self.assertFalse(after["items"][0]["in_library"])
        self.assertEqual(after["proposals"][-1]["parts"], ["Base (bottom, petg)", "Top (top, pla)"])

    def test_an_accept_after_the_model_changed_makes_nothing(self):
        pid = self.tower()
        chat = self.forge("chat", "open", "--json", pid)
        self.forge("chat", "cut", stdin=json.dumps({"model": 1, "axis": "z", "at": 150,
                                                    "parts": [{"name": "Base"}, {"name": "Top"}]}), chat=chat["key"])
        offer = self.forge("chat", chat["id"], "offers")["offers"][0]["id"]
        self.forge("slice", pid, "--scale", "50", "--json")         # another size: the halves would be others
        self.assertIn("changed since", self.forge("chat", chat["id"], "accept", offer, fails=True))
        self.assertEqual(sorted(n for n in os.listdir(self.file("Prints")) if not n.startswith(".")), [pid])
        self.assertEqual(len(self.forge("chat", chat["id"], "offers")["offers"]), 1)      # open again


if __name__ == "__main__":
    unittest.main()
