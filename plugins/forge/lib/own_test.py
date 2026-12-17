#!/usr/bin/env python3
"""Templates of the user's own (#4626): read from the library, kept away from the user's files as they are made, and the
print's own copy of one: `.github/ci/check.py --test plugins/forge/lib/own_test.py`."""
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cli_test  # noqa: E402
import scad  # noqa: E402
import templates  # noqa: E402
import templates_test  # noqa: E402
from templates import TemplateError  # noqa: E402

CLIP = """// Clip
// Holds a thing
// Icon: paperclip
// Print: Clip {width} mm

// Width (mm)
width = 20; // [5:1:400]
// Label
label = "Ö"; // 12

/* [Hidden] */
cube([width, 10, 5]);
"""


def works():
    """Whether this machine lets bubblewrap make its rooms (a container may not) and has OpenSCAD."""
    if not (scad.command() and shutil.which("bwrap")):
        return False
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "t.scad")
        with open(path, "w", encoding="ascii") as f:
            f.write("cube(1);\n")
        try:
            scad.make(path, {}, os.path.join(tmp, "t.stl"), own=True)
            return True
        except TemplateError:
            return False


WORKS = unittest.skipUnless(works(), "needs OpenSCAD and a working bubblewrap (openscad, bwrap)")


class Read(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "template.scad")

    def read(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)
        return templates.read(self.path, "clip")

    def test_read(self):
        t = self.read(CLIP)
        self.assertEqual((t["id"], t["name"], t["own"], [f["id"] for f in t["fields"]]), ("clip", "Clip", True, ["width", "label"]))

    def test_what_is_wrong_is_said_with_its_line(self):
        for old, new, said in (("// Icon: paperclip\n", "", "line 3: the first lines"),
                               ("/* [Hidden] */\n", "", r"fields end with a line /\* \[Hidden\]"),
                               ("// Width (mm)\n", "", "line 6: the line before a field"),
                               ("// [5:1:400]", "", "line 7: a field is written"),
                               ("// 12", "// [1:1:2]", "line 9: a field is written"),
                               ("[5:1:400]", "[400:1:5]", "line 7: its limits"),
                               ("[5:1:400]", "[5:0:400]", "line 7: its limits"),
                               ("[5:1:400]", "[5:1:4.0.0]", "line 7: a number in it"),
                               ("width = 20", "width = 2", "line 7: its own value .*from 5 to 400"),
                               ('"Ö"', '""', "line 9: its own value .*empty"),
                               ("label =", "width =", "line 9: a field is written|the same name"),
                               ("{width}", "{size}", "line 4: there is no field size")):
            with self.subTest(new or old), self.assertRaisesRegex(TemplateError, said):
                self.assertIn(old, CLIP)
                self.read(CLIP.replace(old, new))
        for text in ("", "cube(1);", "//", "\n\n\n\n\n"):
            with self.subTest(text), self.assertRaises(TemplateError):
                self.read(text)


class Own(cli_test.Cli):
    """From the shell, with a stand-in for OpenSCAD, which runs in bubblewrap too where that works."""
    def setUp(self):
        super().setUp()
        with open(self.file("openscad"), "w", encoding="ascii") as f:
            f.write(templates_test.STAND_IN)
        os.chmod(self.file("openscad"), 0o755)
        self.env["FORGE_OPENSCAD"] = self.file("openscad")

    def own(self, name, text=CLIP):
        folder = self.file("Prints/Templates/" + name)
        os.makedirs(folder, exist_ok=True)
        if text is not None:
            with open(os.path.join(folder, "template.scad"), "w", encoding="utf-8") as f:
                f.write(text)
        return folder

    def test_listed_before_forges(self):
        self.own("clip")
        self.own("new-one", None)
        self.own("broken", "cube(1);")
        self.own("box", CLIP.replace("Clip", "My box"))
        found = {t["id"]: t for t in self.forge("templates", "--json")["templates"]}
        self.assertEqual(list(found), ["broken", "clip", "box", "new-one", "cable-holder", "hook", "name-tag"])
        self.assertEqual(found["box"]["name"], "My box")
        self.assertIn("no model yet", found["new-one"]["error"])
        self.assertIn("line 1", found["broken"]["error"])
        self.assertNotIn("error", found["clip"])
        self.assertIn("no model yet", self.forge("make", "new-one", fails=True))
        self.assertEqual(self.forge("list", "--json"), [])           # the folder isn't a print

    def test_without_bubblewrap_it_isnt_run(self):
        self.own("clip")
        with mock.patch.object(scad.shutil, "which", return_value=None), self.assertRaisesRegex(TemplateError, "bubblewrap"):
            scad.apart("/usr/bin/openscad", "/x.scad", "/tmp")

    @WORKS
    def test_the_print_keeps_its_own(self):
        folder = self.own("clip")
        p = self.forge("make", "clip", "width=30", "--json")
        self.assertEqual((p["name"], p["size"], p["template"]["form"]["name"]), ("Clip 30 mm", [30, 30, 30], "Clip"))
        self.assertFalse(self.forge("make", "clip", "width=30", "--json")["new"])
        self.own("clip", CLIP.replace("Width", "Breadth"))
        other = self.forge("make", "clip", "width=30", "--json")     # the same fields of another model
        self.assertTrue(other["new"])
        shutil.rmtree(folder)
        self.assertEqual(self.forge("change", p["id"], "width=40", "--preview", "--json")["size"], [40, 40, 40])
        self.assertEqual(self.forge("show", p["id"], "--json")["size"], [30, 30, 30])
        c = self.forge("change", p["id"], "width=40", "--json")
        self.assertEqual((c["name"], c["size"], c["template"]["form"]["fields"][0]["label"]), ("Clip 40 mm", [40, 40, 40], "Width"))

    @WORKS
    def test_a_forge_print_stays_forges(self):
        p = self.forge("make", "box", "--json")
        self.own("box", CLIP.replace("Clip", "My box"))
        self.assertTrue(self.forge("change", p["id"], "depth=30", "--json")["changed"])


@WORKS
class Apart(unittest.TestCase):
    """OpenSCAD itself, with files it must not reach."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.path.expanduser("~"))
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.secret = os.path.join(self.tmp, "secret.scad")
        with open(self.secret, "w", encoding="ascii") as f:
            f.write("cube(50);\n")
        self.picture = os.path.join(self.tmp, "secret.dat")
        with open(self.picture, "w", encoding="ascii") as f:
            f.write("1 2\n3 4\n")
        scad.make(self.secret, {}, os.path.join(self.tmp, "secret.stl"))

    def make(self, text, own=True, **more):
        path, out = os.path.join(self.tmp, "template.scad"), os.path.join(self.tmp, "out.stl")
        if os.path.exists(out):
            os.unlink(out)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        warned = scad.make(path, {}, out, own, **more)
        return os.path.getsize(out), warned

    def test_no_file_of_the_users(self):
        stl = os.path.join(self.tmp, "secret.stl")
        for text in ("include <%s>\n" % self.secret, 'surface(file="%s");\n' % self.picture, 'import("%s");\n' % stl):
            with self.subTest(text):
                # Only the little cube of its own, or nothing at all
                try:
                    size, warned = self.make(text + "cube(1);\n")
                except TemplateError:
                    continue
                self.assertTrue(warned)
                self.assertEqual(size, 84 + 12 * 50)
                # The same is read where nothing is in its way
                self.assertEqual(self.make(text + "translate([90, 90, 90]) cube(1);\n", own=False)[1], [])
                self.assertGreater(self.make(text + "translate([90, 90, 90]) cube(1);\n", own=False)[0], 84 + 12 * 50)

    def test_what_goes_wrong_is_said(self):
        with self.assertRaisesRegex(TemplateError, r"template\.scad.* line 2"):
            self.make("cube(1);\ncube(;\n")
        self.assertIn("unknown variable 'nope'", self.make("cube(1);\ncube(nope);\n")[1][0])

    def test_one_that_never_ends_is_stopped(self):
        began = time.monotonic()
        with self.assertRaisesRegex(TemplateError, "over 3 seconds"):
            self.make("for (i = [0:1500], j = [0:1500]) translate([i, j, sin(i * j)]) sphere(1, $fn = 99);\n", timeout=3)
        self.assertLess(time.monotonic() - began, 10)

    def test_memory_has_a_limit(self):
        with mock.patch.object(scad, "MEMORY", 1 << 30), self.assertRaises(TemplateError):
            self.make("function f(n) = n == 0 ? [1, 2, 3] : concat(f(n - 1), f(n - 1));\necho(len(f(40)));\ncube(1);\n", timeout=40)


class InChat(unittest.TestCase):
    """In a Forge conversation's sandbox, where bubblewrap can't make its rooms, OpenSCAD runs with its limits alone
    (#4901); anywhere else bubblewrap or nothing."""
    def sandbox(self, chat="forge:/x/clip#1", runtime="1", userns="0"):
        env = {k: v for k, v in (("NIGHTDRIVE_CHAT", chat), ("SANDBOX_RUNTIME", runtime)) if v}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "max_user_namespaces")
        with open(path, "w", encoding="ascii") as f:
            f.write(userns + "\n")
        clean = {k: v for k, v in os.environ.items() if k not in ("NIGHTDRIVE_CHAT", "SANDBOX_RUNTIME")}
        return mock.patch.dict(os.environ, {**clean, **env}, clear=True), mock.patch.object(scad, "USERNS", path)

    def test_only_all_three(self):
        for args, inside in (({}, True), ({"chat": "story:1"}, False), ({"chat": ""}, False), ({"runtime": ""}, False),
                             ({"userns": "15000"}, False)):
            env, userns = self.sandbox(**args)
            with self.subTest(args), env, userns:
                self.assertEqual(scad.in_chat_sandbox(), inside)

    def test_its_limits_without_bubblewrap(self):
        env, userns = self.sandbox()
        ran = mock.Mock(side_effect=OSError(2, "not run"))
        with env, userns, mock.patch.object(scad, "command", return_value="/usr/bin/openscad"), \
                mock.patch.object(scad.subprocess, "run", ran), self.assertRaises(TemplateError):
            scad.make("/tmp/t/draft.scad", {"width": 5}, "/tmp/t/model.stl", own=True)
        argv = ran.call_args[0][0]
        self.assertEqual(argv[:4], scad.limits())
        self.assertNotIn("bwrap", " ".join(argv))
        self.assertEqual(argv[argv.index("-o") + 1:], ["/tmp/t/model.stl", "-D", "width=5", "/tmp/t/draft.scad"])
        self.assertIn("HOME=/tmp/t", argv)


# The borrowed classes' own tests run where they are
for _name in [n for n in dir(cli_test.Cli) if n.startswith("test_")]:
    setattr(Own, _name, None)


if __name__ == "__main__":
    unittest.main()
