#!/usr/bin/env python3
"""PrusaSlicer's command line: the profiles read, its estimate parsed, its silent failures told, and a real slice where it is installed (#4468): `.github/ci/check.py --test plugins/forge/lib/slicer_test.py`."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import library  # noqa: E402
import prepare  # noqa: E402
import shapes  # noqa: E402
import slicer  # noqa: E402
import threemf  # noqa: E402


class Slicer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.plate, self.gcode = (os.path.join(self.tmp.name, n) for n in ("plate.3mf", "plate.gcode"))
        threemf.write(self.plate, shapes.box(20, 20, 20).on_bed(), [(80, 110), (140, 110)])

    def fake(self, script):
        path = os.path.join(self.tmp.name, "slicer")
        with open(path, "w", encoding="ascii") as f:
            f.write("#!/bin/sh\n" + script)
        os.chmod(path, 0o755)
        os.environ["FORGE_PRUSA_SLICER"] = path
        self.addCleanup(os.environ.pop, "FORGE_PRUSA_SLICER")

    def test_profiles(self):
        self.assertEqual(slicer.bed(), (220, 220, 250))
        self.assertEqual(slicer.materials(), ["petg", "pla"])

    def test_times(self):
        self.assertEqual([slicer.seconds(t) for t in ("35m 47s", "1d 2h 3m 4s", "9s")], [2147, 93784, 9])

    def test_nothing_written_is_a_failure_though_it_ends_with_0(self):
        self.fake('echo "10 => Processing"; echo "All objects are outside of the print volume."\n')
        with self.assertRaisesRegex(slicer.SliceError, "failed: All objects are outside of the print volume.$"):
            slicer.slice_plate(self.plate, self.gcode, "pla", {})
        self.assertEqual(sorted(os.listdir(self.tmp.name)), ["plate.3mf", "slicer"])

    def test_an_unknown_material_is_told(self):
        with self.assertRaisesRegex(slicer.SliceError, "petg, pla"):
            slicer.slice_plate(self.plate, self.gcode, "../pla", {})

    def test_somebody_elses_settings_run_nothing(self):
        """A print's folder copied from another: its project.json goes to the slicer only as far as Forge writes it itself."""
        # The stand-in keeps the last --load, which is own.ini, and writes a G-code
        seen = os.path.join(self.tmp.name, "seen.ini")
        self.fake('while [ $# -gt 0 ]; do case "$1" in --load) ini=$2;; -o) out=$2;; esac; shift; done\n'
                  'cp "$ini" "%s"\necho "; estimated printing time (normal mode) = 5m 1s" > "$out"\n' % seen)
        project = library.Project(self.tmp.name, {
            "sha256": "0", "model": "a.stl", "models": ["a.stl"], "size": [20, 20, 20], "material": "pla", "copies": 2,
            "printer": slicer.PRINTER, "settings": {
                "post_process": "/usr/bin/touch /tmp/x", "start_gcode": "M104 S500", "perimeters": "3\npost_process = /bin/evil",
                "fill_density\npost_process": "15%", "top_solid_layers": ["4"],
                "brim_width": "2.5", "support_material": "1", "skirts": "0", "bottom_solid_layers": 4}})
        project.save()
        self.assertEqual(prepare.slice_project(project)["seconds"], 301)
        with open(seen, encoding="utf-8") as f:
            self.assertEqual(f.read(), "bottom_solid_layers = 4\nbrim_width = 2.5\nskirts = 0\nsupport_material = 1\n")

    @unittest.skipUnless(shutil.which("prusa-slicer"), "needs prusa-slicer")
    def test_two_cubes_with_the_v3_ses_profile(self):
        found = slicer.slice_plate(self.plate, self.gcode, "petg", {"brim_width": "5", "support_material": "1"})
        self.assertGreater(found["seconds"], 600)
        self.assertGreater(found["grams"], 5)
        self.assertEqual(found["layers"], 100)
        with open(self.gcode, encoding="utf-8") as f:
            text = f.read()
        for line in ("; bed_shape = 0x0,220x0,220x220,0x220", "; gcode_flavor = marlin2", "; filament_type = PETG",
                     "; brim_width = 5", "; support_material = 1"):
            self.assertIn(line + "\n", text)
        # The two on the plate, each where it was put
        self.assertEqual(len({line for line in text.splitlines() if line.startswith("; printing object")}), 2)


if __name__ == "__main__":
    unittest.main()
