#!/usr/bin/env python3
"""Several models on one plate (#4585): where they lie, what is left over, each one's own settings, and the plate as a print of its own: `.github/ci/check.py --test plugins/forge/lib/together_test.py`."""
import itertools
import json
import os
import random
import re
import shutil
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cli_test  # noqa: E402
import pack  # noqa: E402
import shapes  # noqa: E402
import threemf  # noqa: E402

BED = (220, 220, 250)


def boxes(models, places):
    """(x0, y0, x1, y1) of each, its brim with it."""
    for (size, brim, _), at in zip(models, places, strict=True):
        for x, y, turn in at:
            w, d = (size[1], size[0]) if turn else size[:2]
            yield x - w / 2 - brim, y - d / 2 - brim, x + w / 2 + brim, y + d / 2 + brim


class Pack(unittest.TestCase):
    def check(self, models):
        places = pack.lay(models, BED)
        found = list(boxes(models, places))
        for b in found:
            self.assertGreaterEqual(min(b), 0.99)
            self.assertLessEqual(max(b), 219.01)
        for a, b in itertools.combinations(found, 2):
            apart = max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3])
            self.assertGreaterEqual(apart, pack.GAP - 0.01, (a, b))
        return places

    def test_never_too_near_nor_over_the_edge(self):
        rng = random.Random(4585)
        for _ in range(60):
            self.check([((rng.uniform(5, 120), rng.uniform(5, 120), 10), rng.choice((0, 0, 5)), rng.choice((1, 1, 3)))
                        for _ in range(rng.randint(2, 9))])

    def test_a_few_lie_together_in_the_middle(self):
        models = [((40, 30, 10), 0, 1), ((30, 30, 10), 5, 1), ((60, 20, 10), 0, 1)]
        places = self.check(models)
        self.assertEqual([len(p) for p in places], [1, 1, 1])
        self.assertLess(max(pack.extent(models, places)), 110)
        ends = list(zip(*boxes(models, places), strict=True))
        for low, high in ((0, 2), (1, 3)):
            self.assertAlmostEqual((min(ends[low]) + max(ends[high])) / 2, 110, places=1)

    def test_turned_where_only_that_fits(self):
        places = self.check([((210, 100, 5), 0, 1), ((100, 210, 5), 0, 1)])
        self.assertEqual([len(p) for p in places], [1, 1])

    def test_each_model_before_anothers_copies(self):
        places = self.check([((50, 50, 5), 0, 30), ((20, 20, 5), 0, 1)])
        self.assertEqual(len(places[1]), 1)
        self.assertLess(len(places[0]), 30)


class Together(cli_test.Cli):
    """cli_test's fake printer and slicer, without its tests."""

    def setUp(self):
        super().setUp()
        for name, m in (("box", shapes.box(60, 40, 10)), ("pin", shapes.box(6, 6, 60)), ("ball", shapes.ball(12))):
            shapes.write_stl(self.file(name + ".stl"), m)
            self.forge("add", self.file(name + ".stl"))

    def make(self, *args, **kw):
        return self.forge("plate", *args, *([] if kw.get("fails") else ["--json"]), **kw)

    def test_a_print_of_its_own(self):
        self.forge("slice", "box", "--copies", "2")
        d = self.make("box", "pin", "ball")
        self.assertEqual((d["name"], d["new"], d["left"]), ("box, pin and ball", True, []))
        self.assertEqual([(p["id"], p["copies"]) for p in d["parts"]], [("box", 2), ("pin", 1), ("ball", 1)])
        self.assertTrue(os.path.exists(d["picture"]))
        self.assertEqual([(len(p["places"]), os.path.exists(p["mesh"])) for p in d["layout"]["parts"]],
                         [(2, True), (1, True), (1, True)])
        self.assertFalse(self.make("ball", "pin", "box")["new"] and self.make("box", "pin", "ball")["new"])
        # What the window draws is what is in the file
        with zipfile.ZipFile(d["plate"]) as z:
            items = re.findall(r'<item objectid="(\d)" transform="(.*?)"', z.read("3D/3dmodel.model").decode())
        drawn = [(str(n), p) for n, part in enumerate(d["layout"]["parts"], 1) for p in part["places"]]
        for (n, transform), (m, (x, y, turn)) in zip(items, drawn, strict=True):
            t = [float(v) for v in transform.split()]
            self.assertEqual((n, t[1]), (m, 1 if turn else 0))
            self.assertAlmostEqual(t[9], x, places=2)
            self.assertAlmostEqual(t[10], y, places=2)
        self.forge("print", d["id"], "--yes")
        self.assertEqual(list(self.machine.files), [d["id"] + ".gcode"])
        s = self.forge("status", "--json")
        self.assertEqual((s["name"], s["models"]), ("box, pin and ball", 3))
        rows = {p["id"]: p for p in self.forge("list", "--json")}
        self.assertEqual((rows["pin"]["last"], rows["pin"]["on_plate"]["plate"]), (None, d["id"]))
        self.assertEqual((rows[d["id"]]["prints"], rows[d["id"]]["on_plate"]), (1, None))
        self.assertIn("with others", self.forge("list"))
        self.forge("stop")
        # Its models gone, it is printed again all the same
        for name in ("box", "pin", "ball"):
            self.forge("trash", name)
        shutil.rmtree(self.file(".cache"))
        self.assertTrue(all(os.path.exists(p["mesh"]) for p in self.forge("show", d["id"], "--json")["layout"]["parts"]))
        self.forge("print", d["id"], "--yes")
        self.assertEqual(len(self.forge("show", d["id"], "--json")["history"]), 2)

    def test_each_keeps_its_own_settings(self):
        own = {p["id"]: p["settings"] for p in self.forge("list", "--json")}
        self.assertIn("brim_width", own["ball"])
        self.assertNotIn("brim_width", own["box"])
        d = self.make("box", "ball")
        with zipfile.ZipFile(d["plate"]) as z:
            config = z.read("Metadata/Slic3r_PE_model.config").decode()
        box, ball = re.findall(r"<object .*?</object>", config)
        self.assertNotIn("brim_width", box)
        self.assertIn('key="brim_width" value="%s"' % own["ball"]["brim_width"], ball)
        self.assertEqual(d["settings"], {})
        self.assertIn("ball: brim: it stands on a small base", d["changes"])
        sliced = self.forge("slice", d["id"], "--json")
        if self.real:
            with open(os.path.join(sliced["folder"], "plate.gcode"), encoding="utf-8") as f:
                text = f.read()
            self.assertEqual(len({line for line in text.splitlines() if line.startswith("; printing object")}), 2)
            self.assertGreater(text.count(";TYPE:Skirt/Brim"), 0)

    def test_one_material(self):
        self.forge("slice", "pin", "--material", "petg")
        self.assertIn("pin: PETG", self.make("box", "pin", fails=True))
        self.assertEqual(self.make("box", "pin", "--material", "petg")["material"], "petg")
        again = self.make("box", "pin", "--material", "pla")
        self.assertEqual((again["new"], again["material"], again["estimate"]), (False, "pla", None))
        self.assertIn("petg, pla", self.make("box", "pin", "--material", "wood", fails=True))

    def test_what_has_no_room(self):
        for name, size in (("floor", (200, 120)), ("wall", (190, 120))):
            shapes.write_stl(self.file(name + ".stl"), shapes.box(*size, 5))
            self.forge("add", self.file(name + ".stl"))
        d = self.make("floor", "wall", "box")
        self.assertEqual([p["name"] for p in d["parts"]], ["floor", "box"])
        self.assertEqual(d["left"], [{"id": "wall", "name": "wall", "copies": 1, "all": True}])
        self.assertIn("Left for the next plate: wall", self.forge("plate", "floor", "wall", "box"))
        self.assertIn("one at a time", self.make("floor", "wall", fails=True))
        self.assertIn("at least two", self.make("box", "box", fails=True))

    def test_a_plate_and_one_more(self):
        first = self.make("box", "pin")
        d = self.make(first["id"], "ball", "box")
        self.assertEqual(sorted((p["id"], p["copies"]) for p in d["parts"]), [("ball", 1), ("box", 2), ("pin", 1)])
        self.assertIn("no copies", self.forge("slice", d["id"], "--copies", "2", fails=True))
        self.assertEqual(round(threemf.read(d["plate"])[0].low()[2], 3), 0)
        with open(os.path.join(d["folder"], "project.json"), encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["parts"]), 3)


# cli_test's own tests run in its file
for _name in [n for n in dir(cli_test.Cli) if n.startswith("test_")]:
    setattr(Together, _name, None)


@unittest.skipUnless(shutil.which("prusa-slicer"), "needs prusa-slicer")
class WithPrusaSlicer(Together):
    real = True


if __name__ == "__main__":
    unittest.main()
