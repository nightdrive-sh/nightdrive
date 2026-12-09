#!/usr/bin/env python3
"""nightforge from the shell, against the fake OctoPrint: a model added, sliced and printed four times, and list and status showing it (#4468): `.github/ci/check.py --test plugins/forge/lib/cli_test.py`."""
import json
import os
import pty
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_octoprint as fake  # noqa: E402
import shapes  # noqa: E402
import threemf  # noqa: E402
import threemf_test  # noqa: E402

COMMAND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "nightforge")
# Stands in for PrusaSlicer where it isn't installed (CI): the G-code's comments that Forge reads
SLICER = """#!/bin/sh
while [ $# -gt 0 ]; do [ "$1" = -o ] && out=$2; shift; done
printf ';LAYER_CHANGE\\n; total filament used [g] = 12.5\\n; estimated printing time (normal mode) = 1h 1m 5s\\n' > "$out"
echo sliced >> "$(dirname "$0")/count"
"""


class Cli(unittest.TestCase):
    real = False

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        fake.JOB_SECONDS = 60
        srv = fake.serve(0, shapes.KEY)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.machine = fake.Handler.printer
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "FORGE_"))}
        self.env.update(HOME=self.tmp.name, FORGE_OCTOPRINT_URL="http://127.0.0.1:%d" % srv.server_address[1],
                        FORGE_OCTOPRINT_KEY=shapes.KEY)
        if not self.real:
            os.mkdir(self.file("bin"))
            with open(self.file("bin/slicer"), "w", encoding="ascii") as f:
                f.write(SLICER)
            os.chmod(self.file("bin/slicer"), 0o755)
            self.env["FORGE_PRUSA_SLICER"] = self.file("bin/slicer")
        self.hook = self.file("pipe_hook.3mf")
        threemf.write(self.hook, shapes.box(30, 20, 10).on_bed(), [(0, 0)])

    def file(self, name):
        return os.path.join(self.tmp.name, name)

    def forge(self, *args, fails=False):
        r = subprocess.run([COMMAND, *args], env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=100)
        self.assertEqual(r.returncode != 0, fails, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn(shapes.KEY, r.stdout + r.stderr)
        return r.stderr if fails else json.loads(r.stdout) if "--json" in args else r.stdout

    def test_add_print_and_see_it(self):
        added = self.forge("add", self.hook, "--url", "https://example.com/hook", "--json")
        self.assertEqual((added["id"], added["size"], added["new"]), ("pipe-hook", [30, 20, 10], True))
        self.assertTrue(os.path.exists(added["picture"]))
        self.forge("print", "pipe-hook", "--copies", "4", "--yes")
        self.assertEqual(list(self.machine.files), ["pipe-hook.gcode"])
        folder = self.file("Prints/pipe-hook")
        self.assertEqual(sorted(n for n in os.listdir(folder) if n[0] != "."),
                         ["history.jsonl", "plate.3mf", "plate.gcode", "project.json", "source"])
        self.assertEqual(sorted(os.listdir(folder + "/source")), ["pipe_hook.3mf", "source.url"])
        self.assertEqual(threemf.read(folder + "/plate.3mf")[0].volume().__round__(), 24000)
        one, = self.forge("list", "--json")
        self.assertEqual((one["id"], one["copies"], one["prints"], one["last"]["copies"], one["last"]["result"]),
                         ("pipe-hook", 4, 1, 4, None))
        self.assertGreater(one["estimate"]["seconds"], 600)
        s = self.forge("status", "--json")
        self.assertEqual((s["state"], s["name"], s["project"], s["material"], s["copies"]),
                         ("printing", "pipe hook", "pipe-hook", "pla", 4))
        self.assertIn("busy with pipe hook", self.forge("print", "pipe-hook", "--yes", fails=True))
        self.forge("pause")
        self.assertIn("Paused: pipe hook", self.forge("status"))
        self.forge("resume")
        self.forge("stop")
        self.assertEqual(self.forge("show", "hook", "--json")["history"][0]["result"], "stopped")

    def test_how_it_came_out(self):
        self.forge("add", self.hook)
        self.assertIn("hasn't been printed", self.forge("rate", "hook", "yes", fails=True))
        self.forge("print", "hook", "--yes")
        # Its clock stands at the last layer while it is asked: one that ran would end the print before a slow start's question
        self.machine.paused_at = self.machine.started + fake.JOB_SECONDS - 0.1
        s = self.forge("status", "--json")
        self.assertGreater(s["layers"], 0)
        self.assertEqual(s["layer"], s["layers"])
        self.machine.paused_at += 1                 # and now past its end
        path = self.file("Prints/pipe-hook/history.jsonl")
        with open(path, encoding="utf-8") as f:
            begun = json.loads(f.read())
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps({**begun, "at": begun["at"] - 100}) + "\n")    # in its first minute it may not have begun
        self.forge("watch")                         # it has ended already: told, and the watch with it
        self.assertEqual(self.forge("list", "--json")[0]["last"]["result"], "done")
        self.forge("rate", "hook", "other", "--note", "a corner lifted")
        last, = self.forge("show", "hook", "--json")["history"]
        self.assertEqual((last["rating"], last["note"]), ("other", "a corner lifted"))
        self.assertIn("a corner lifted", self.forge("list"))
        self.forge("rate", "hook", "yes", "--at", str(last["at"]))
        last, = self.forge("show", "hook", "--json")["history"]
        self.assertEqual((last["rating"], "note" in last), ("yes", False))
        self.assertIn("hasn't", self.forge("rate", "hook", "yes", "--at", "1", fails=True))

    def test_the_same_file_twice_is_one_print(self):
        self.forge("add", self.hook)
        self.assertFalse(self.forge("add", self.hook, "--json")["new"])
        self.assertEqual(len(self.forge("list", "--json")), 1)

    def test_the_bed_is_asked_about(self):
        self.forge("quiet", "off")                  # else it asks about the time too, when the test is run in the evening
        self.forge("add", self.hook)
        self.assertIn("--yes", self.forge("print", "hook", fails=True))
        self.assertEqual(self.machine.files, {})
        self.assertEqual(self.answer("n"), 1)
        self.assertEqual(self.machine.files, {})
        self.assertEqual(self.answer("y"), 0)
        self.assertEqual(list(self.machine.files), ["pipe-hook.gcode"])

    def answer(self, text):
        """`print` in a terminal, its question answered."""
        ours, theirs = pty.openpty()
        os.write(ours, text.encode() + b"\n")
        try:
            return subprocess.run([COMMAND, "print", "hook"], env=self.env, stdin=theirs, capture_output=True, timeout=100).returncode
        finally:
            os.close(ours)
            os.close(theirs)

    def test_ready_at_a_time(self):
        self.forge("add", self.hook)
        ready = int(time.time()) + 20 * 3600
        w = self.forge("print", "hook", "--yes", "--ready", str(ready), "--json")["waiting"]
        self.assertEqual((w["id"], w["ready"], w["by"]), ("pipe-hook", ready, "here"))
        self.assertEqual(self.machine.state, "Operational")
        self.assertEqual(self.forge("status", "--json")["waiting"], w)
        self.assertIn("starts by itself", self.forge("status"))
        for args in (("print", "hook", "--yes"), ("trash", "hook"), ("library", "~/Models"), ("printer", "http://192.0.2.1")):
            self.assertIn("nightforge cancel", self.forge(*args, fails=True))
        self.forge("cancel")
        self.assertEqual((self.forge("status", "--json")["waiting"], self.machine.files), (None, {}))
        self.assertIn("nothing waits", self.forge("cancel", fails=True))
        self.assertIn("not a time", self.forge("print", "hook", "--yes", "--ready", "soon", fails=True))
        self.forge("print", "hook", "--yes", "--ready", str(int(time.time())))      # no time to wait: now
        self.assertEqual(self.machine.state, "Printing")

    def test_the_quiet_hours(self):
        self.assertEqual(self.forge("status", "--json")["quiet"], ["23:00", "07:00"])
        self.assertEqual(self.forge("quiet", "22-6:30", "--json"), {"quiet": ["22:00", "06:30"]})
        self.assertEqual(self.forge("config", "--json")["quiet"], ["22:00", "06:30"])
        self.assertIn("two times", self.forge("quiet", "late", fails=True))
        self.assertIsNone(self.forge("quiet", "off", "--json")["quiet"])

    def test_what_the_window_draws(self):
        self.assertEqual([(m["id"], m["nozzle"]) for m in self.forge("materials", "--json")], [("petg", 240), ("pla", 205)])
        self.assertEqual(self.forge("status", "--json")["printer"], "Ender-3 V3 SE")
        self.forge("add", self.hook)
        three = self.forge("show", "hook", "--copies", "3", "--json")
        self.assertTrue(os.path.exists(three["mesh"]))
        self.assertEqual((three["copies"], three["layout"]["copies"], len(three["layout"]["places"])), (1, 3, 3))
        self.assertEqual((three["layout"]["bed"], self.forge("show", "hook", "--json")["layout"]["places"]),
                         ([220, 220, 250], [[110, 110]]))
        self.assertIn("copies fit", self.forge("show", "hook", "--copies", "0", "--json", fails=True))

    def test_renamed_trashed_and_back(self):
        self.forge("add", self.hook)
        new = self.forge("rename", "hook", " Hook  for pipes ", "--json")
        self.assertEqual((new["id"], new["name"], new["was"]), ("pipe-hook", "Hook for pipes", "pipe hook"))
        self.assertIn("needs a name", self.forge("rename", "pipe-hook", " ", fails=True))
        self.forge("print", "pipe-hook", "--yes")
        self.assertIn("being printed", self.forge("trash", "pipe-hook", fails=True))
        self.forge("stop")
        gone = self.forge("trash", "pipe-hook", "--json")
        self.assertEqual(self.forge("list", "--json"), [])
        self.forge("restore", gone["trashed"])
        self.assertEqual([p["name"] for p in self.forge("list", "--json")], ["Hook for pipes"])

    def test_errors_are_a_line(self):
        self.forge("add", self.hook)
        self.assertIn("at most", self.forge("slice", "hook", "--copies", "500", fails=True))
        self.assertIn("at least one", self.forge("slice", "hook", "--copies", "0", fails=True))
        self.assertIn("petg, pla", self.forge("slice", "hook", "--material", "wood", fails=True))
        self.assertIn("no such file", self.forge("add", self.file("none.stl"), fails=True))
        self.assertIn("no such print", self.forge("print", "none", "--yes", fails=True))

    def test_the_settings(self):
        """What the window's settings read and write. The key is only said to be there (forge() looks for it in the output)."""
        d = self.forge("config", "--json")
        self.assertEqual((d["address"], d["key"], d["library"]),
                         (self.env["FORGE_OCTOPRINT_URL"], True, self.file("Prints")))
        self.assertEqual(self.forge("library", "~/Models", "--json"), {"library": self.file("Models")})
        self.assertEqual(self.forge("config", "--json")["library"], self.file("Models"))
        self.assertIn("no such file", self.forge("open", self.file("nothing.stl"), fails=True))

    def test_without_a_printer(self):
        del self.env["FORGE_OCTOPRINT_URL"]
        self.assertEqual(self.forge("status", "--json")["state"], "unset")
        self.assertIn("no printer yet", self.forge("pause", fails=True))

    def test_sliced_only_when_something_changed(self):
        if self.real:
            self.skipTest("counts the stand-in's runs")
        self.forge("add", self.hook)
        for args in (("--copies", "2"), ("--copies", "2"), (), ("--material", "petg"), ("--copies", "2")):
            self.forge("slice", "hook", *args)
        with open(self.file("bin/count"), encoding="ascii") as f:
            self.assertEqual(len(f.readlines()), 2)

    def test_a_zips_other_model(self):
        shapes.write_stl(self.file("small.stl"), shapes.box(10, 10, 10))
        shapes.write_stl(self.file("big.stl"), shapes.ball(10))
        subprocess.run([sys.executable, "-I", "-m", "zipfile", "-c", self.file("set.zip"), self.file("small.stl"),
                        self.file("big.stl")], check=True)
        first = self.forge("add", self.file("set.zip"), "--json")
        self.assertEqual((first["model"], first["models"]), ("big.stl", ["big.stl", "small.stl"]))
        other = self.forge("slice", "set", "--model", "small.stl", "--json")
        self.assertEqual((other["model"], other["size"], other["settings"].get("support_material")), ("small.stl", [10, 10, 10], None))
        self.assertNotEqual(other["picture"], first["picture"])

    def test_a_picture_that_fails_leaves_the_plate_as_it_was(self):
        """Another model of a zip, its picture not drawn (a cache that can't be written): plate.3mf stays the model
        project.json has (#4792)."""
        shapes.write_stl(self.file("small.stl"), shapes.box(10, 10, 10))
        shapes.write_stl(self.file("big.stl"), shapes.box(30, 30, 30))
        subprocess.run([sys.executable, "-I", "-m", "zipfile", "-c", self.file("set.zip"), self.file("small.stl"),
                        self.file("big.stl")], check=True)
        first = self.forge("add", self.file("set.zip"), "--json")
        with open(self.file("not-a-folder"), "w", encoding="ascii"):
            pass
        self.env["XDG_CACHE_HOME"] = self.file("not-a-folder")
        self.forge("slice", "set", "--model", "small.stl", fails=True)
        del self.env["XDG_CACHE_HOME"]
        self.assertEqual(self.forge("show", "set", "--json")["model"], first["model"])
        plate = threemf.read_object(os.path.join(self.file("Prints"), first["id"], "plate.3mf"))
        self.assertEqual(plate.size().round(2).tolist(), first["size"])

    def test_a_damaged_file_is_a_line(self):
        damaged = self.file("damaged.3mf")
        shutil.copyfile(self.hook, damaged)
        threemf_test.damage(damaged, "3D/3dmodel.model")
        self.assertIn("broken", self.forge("add", damaged, fails=True))

    def test_a_name_with_a_line_break_isnt_opened(self):
        """The window is given the paths a line each: such a name would be two (#4792)."""
        odd = self.file("a\nb.stl")
        shutil.copyfile(self.hook, odd)
        self.assertIn("line break", self.forge("open", odd, fails=True))
        # In a folder so named, given as a name relative to it
        os.mkdir(self.file("x\ny"))
        shutil.copyfile(self.hook, self.file("x\ny/m.stl"))
        r = subprocess.run([COMMAND, "open", "m.stl"], env=self.env, cwd=self.file("x\ny"), capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=100)
        self.assertEqual(r.returncode, 1)
        self.assertIn("line break", r.stderr)
        # A URL ending in a line break is that name, not the file without it
        shutil.copyfile(self.hook, self.file("m.stl"))
        self.assertIn("no such file: %s\n" % self.file("m.stl"),
                      self.forge("open", "file://" + self.file("m.stl") + "%0A", fails=True))


class DashNames(unittest.TestCase):
    """A name that starts with "-" as the window sends it: --model=NAME, and "--json --" before a rename's words (#4790)."""

    def test_they_are_read_as_values(self):
        import cli
        import design_cli
        ap = cli.parser()
        for argv in (["slice", "set", "--model=-hook.stl", "--json"],
                     ["print", "set", "--material", "pla", "--copies", "1", "--model=-hook.stl", "--yes", "--json"]):
            self.assertEqual(ap.parse_args(argv).model, "-hook.stl")
        r = ap.parse_args(["rename", "--json", "--", "hook", "-x"])
        self.assertEqual((r.print, r.name, r.json), ("hook", "-x", True))
        r = design_cli.parser().parse_args(["rename", "--json", "--", "mine", "-x"])
        self.assertEqual((r.id, r.name, r.json), ("mine", "-x", True))


@unittest.skipUnless(shutil.which("prusa-slicer"), "needs prusa-slicer")
class WithPrusaSlicer(Cli):
    real = True


if __name__ == "__main__":
    unittest.main()
