#!/usr/bin/env python3
"""Models from templates (#4586): the fields read from the .scad files, what is typed staying text, and the print made and changed: `.github/ci/check.py --test plugins/forge/lib/templates_test.py`."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cli_test  # noqa: E402
import templates  # noqa: E402
from templates import TemplateError  # noqa: E402

NASTY = '"; cube(99); // \\" \\\\ \\'
HAS_OPENSCAD = unittest.skipUnless(templates.command(), "needs OpenSCAD (openscad)")
# Stands in for OpenSCAD: a tetrahedron, as big as the size it is given
STAND_IN = """#!/usr/bin/env python3
import re, struct, sys
a = sys.argv
n = max([float(m[1]) for m in (re.match(r"(?:size|width)=([\\d.]+)$", x) for x in a) if m] or [10])
p = [(0, 0, 0), (n, 0, 0), (0, n, 0), (0, 0, n)]
f = [(0, 2, 1), (0, 1, 3), (1, 2, 3), (0, 3, 2)]
with open(a[a.index("-o") + 1], "wb") as out:
    out.write(bytes(80) + struct.pack("<I", 4))
    for t in f:
        out.write(struct.pack("<12fH", 0, 0, 0, *(c for i in t for c in p[i]), 0))
"""


class Fields(unittest.TestCase):
    def test_every_template_tells_its_own(self):
        found = templates.all_templates()
        self.assertEqual({t["id"] for t in found}, {"box", "cable-holder", "hook", "name-tag"})
        for t in found:
            self.assertTrue(t["fields"], t["id"])
            with open(os.path.join(templates.FOLDER, t["id"] + ".scad"), encoding="utf-8") as f:
                shown = f.read().split("/* [Hidden] */")[0]
            # A line FIELD doesn't read would be a field the window never shows
            self.assertEqual(len(t["fields"]), sum(" = " in line for line in shown.splitlines()), t["id"])
            vals = templates.values(t, {})
            self.assertEqual(vals, {f["id"]: f["default"] for f in t["fields"]})        # the defaults are within the limits
            self.assertNotIn("{", templates.title(t, vals))

    def test_limits_and_numbers(self):
        tag = templates.find("name-tag")
        self.assertEqual(templates.values(tag, {"thickness": "2,5", "size": " 14 "})["thickness"], 2.5)
        for given in ({"size": "5"}, {"size": "41"}, {"size": "nan"}, {"size": "inf"}, {"size": "12;cube(9)"}, {"size": ""},
                      {"size": "12.5"}, {"text": "  "}, {"text": "x" * 25}, {"colour": "red"}):
            with self.subTest(given), self.assertRaises(TemplateError):
                templates.values(tag, given)

    def test_text_is_one_clean_line(self):
        tag = templates.find("name-tag")
        self.assertEqual(templates.values(tag, {"text": " Äiti\n\tÖ \x07"})["text"], "Äiti Ö")

    def test_values_from_an_older_template(self):
        tag = templates.find("name-tag")
        vals = templates.values(tag, {"text": "Anna"}, {"text": "Eva", "size": 900, "thickness": 4, "gone": 1})
        self.assertEqual(vals, {"text": "Anna", "size": 12, "thickness": 4, "hole": 4})

    def test_a_string_cant_be_ended(self):
        for text in (NASTY, "Äö", '"', "\\", "$&<%s>"):
            inside = templates.literal(text)[1:-1]
            self.assertNotIn('"', inside)
            self.assertRegex(inside, r"^([A-Za-z0-9]|\\U[0-9a-f]{6})*$")


@HAS_OPENSCAD
class OpenScad(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def echo(self, text):
        scad, out = os.path.join(self.tmp, "e.scad"), os.path.join(self.tmp, "e.echo")
        with open(scad, "w", encoding="ascii") as f:
            f.write("echo(t);\n")
        subprocess.run([templates.command(), "-o", out, "-D", "t=" + templates.literal(text), scad], check=True,
                       capture_output=True, stdin=subprocess.DEVNULL, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        with open(out, encoding="utf-8") as f:
            return f.read().strip()

    def test_what_is_typed_is_what_it_gets(self):
        for text in (NASTY, "Äiti ÖÅ åäö é", "a\\nb", "100 % </b>"):
            self.assertEqual(self.echo(text), 'ECHO: "%s"' % text)


class Made(cli_test.Cli):
    """From the shell, with a stand-in for OpenSCAD."""
    def setUp(self):
        super().setUp()
        with open(self.file("openscad"), "w", encoding="ascii") as f:
            f.write(STAND_IN)
        os.chmod(self.file("openscad"), 0o755)
        self.env["FORGE_OPENSCAD"] = self.file("openscad")

    def test_preview_leaves_nothing_in_the_library(self):
        d = self.forge("make", "name-tag", "text=Jari", "size=20", "--preview", "--json")
        self.assertEqual((d["name"], d["size"], len(d["layout"]["places"])), ("Jari tag", [20, 20, 20], 1))
        self.assertTrue(os.path.exists(d["mesh"]))
        self.assertEqual(self.forge("list", "--json"), [])

    def test_made_printed_and_changed(self):
        d = self.forge("make", "name-tag", "text=Jari", "--json")
        self.assertEqual((d["id"], d["name"], d["new"], d["model"]), ("jari-tag", "Jari tag", True, "name-tag.stl"))
        self.assertFalse(self.forge("make", "name-tag", "text=Jari", "--json")["new"])
        self.forge("print", "jari-tag", "--copies", "2", "--yes")
        self.assertEqual(list(self.machine.files), ["jari-tag.gcode"])
        c = self.forge("change", "jari-tag", "text=Anna", "size=30", "--json")
        self.assertEqual((c["id"], c["name"], c["size"], c["copies"], c["estimate"], c["prints"]),
                         ("jari-tag", "Anna tag", [30, 30, 30], 2, None, 1))
        self.assertEqual(c["template"], {"id": "name-tag", "values": {"text": "Anna", "size": 30, "thickness": 3, "hole": 4}})
        self.assertNotEqual((c["mesh"], c["picture"]), (d["mesh"], d["picture"]))
        self.assertFalse(self.forge("change", "jari-tag", "text=Anna", "--json")["changed"])

    def test_a_name_of_its_own_stays(self):
        self.forge("make", "name-tag", "text=Jari", "--name", "Keys")
        self.assertEqual(self.forge("change", "keys", "text=Anna", "--json")["name"], "Keys")

    def test_what_cant_be_made_says_why(self):
        self.assertIn("no such template", self.forge("make", "car", fails=True))
        self.assertIn("FIELD=VALUE", self.forge("make", "box", "width", fails=True))
        self.forge("add", self.hook)
        self.assertIn("isn't made from a template", self.forge("change", "pipe-hook", "width=40", fails=True))
        self.env["FORGE_OPENSCAD"] = self.file("none")
        self.assertIn("OpenSCAD didn't start", self.forge("make", "box", fails=True))

    def test_too_big_isnt_made_smaller(self):
        with open(self.file("openscad"), "w", encoding="ascii") as f:
            f.write(STAND_IN.replace("p = [", "n = 400; p = ["))
        self.assertIn("the printer takes 220", self.forge("make", "box", fails=True))


@HAS_OPENSCAD
class Real(cli_test.Cli):
    """Each template with OpenSCAD itself."""
    def setUp(self):
        super().setUp()
        self.env["FORGE_OPENSCAD"] = templates.command()

    def size(self, name, *fields):
        return self.forge("make", name, *fields, "--preview", "--json")["size"]

    def test_each_at_its_limits(self):
        for t in templates.all_templates():
            numbers = [f for f in t["fields"] if f["kind"] == "number"]
            for which in ("default", "min", "max"):
                with self.subTest(t["id"], which=which):
                    d = self.forge("make", t["id"], *("%s=%s" % (f["id"], f[which]) for f in numbers), "--name", "x", "--json")
                    self.assertFalse([c for c in d["changes"] if "whole" in c or "Repaired" in c or "smaller" in c], d["changes"])

    def test_sizes_are_what_was_asked(self):
        self.assertEqual(self.size("box", "width=60", "depth=40", "height=20", "wall=2")[::2], [64, 21.2])
        self.assertEqual(self.size("hook", "width=25")[2], 25)

    def test_the_plate_follows_the_text(self):
        short, long, nordic = (self.size("name-tag", "text=" + t) for t in ("Jo", "Johanna", "Äö"))
        self.assertGreater(long[0], short[0] + 30)
        self.assertEqual(long[1:], short[1:])
        self.assertGreater(nordic[0], 25)
        self.assertEqual(self.size("name-tag", "text=" + NASTY)[1:], short[1:])     # a cube(99) would be 99 mm high

    @unittest.skipUnless(shutil.which("fc-list"), "needs fontconfig (fc-list)")
    def test_a_letter_the_font_hasnt(self):
        self.assertIn("the letters have no 😀", self.forge("make", "name-tag", "text=Jo 😀", fails=True))


# cli_test's own tests run there
for _class in (Made, Real):
    for _name in [n for n in dir(cli_test.Cli) if n.startswith("test_")]:
        setattr(_class, _name, None)


if __name__ == "__main__":
    unittest.main()
