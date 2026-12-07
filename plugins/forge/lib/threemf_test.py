#!/usr/bin/env python3
"""3MF files: written and read back; a designer's plate, parts that aren't printed, and only harmless settings (#4468): `.github/ci/check.py --test plugins/forge/lib/threemf_test.py`."""
import json
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shapes  # noqa: E402
import threemf  # noqa: E402
from mesh import ModelError  # noqa: E402

NS = 'xmlns="%s" xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06"' % threemf.CORE


def obj(oid, m):
    return ('<object id="%s" type="model"><mesh><vertices>%s</vertices><triangles>%s</triangles></mesh></object>' % (
        oid, "".join('<vertex x="%g" y="%g" z="%g"/>' % tuple(p) for p in m.v),
        "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(t) for t in m.f)))


def model(objects, items, unit="millimeter"):
    return '<model unit="%s" %s><resources>%s</resources><build>%s</build></model>' % (unit, NS, objects, items)


def move(x, y, z):
    return 'transform="1 0 0 0 1 0 0 0 1 %g %g %g"' % (x, y, z)


class ThreeMF(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "a.3mf")

    def put(self, main, **files):
        with zipfile.ZipFile(self.path, "w") as z:
            z.writestr("3D/3dmodel.model", main)
            for name, text in files.items():
                z.writestr({"prusa": "Metadata/Slic3r_PE_model.config", "config": "Metadata/Slic3r_PE.config",
                            "bambu": "Metadata/model_settings.config", "project": "Metadata/project_settings.config",
                            "part": "3D/Objects/a.model"}[name], text)

    def test_round_trip(self):
        m = shapes.box(10, 20, 30).on_bed()
        threemf.write(self.path, m, [(50, 50), (100, 50)])
        again, settings, notes = threemf.read(self.path)
        self.assertEqual(again.size().tolist(), [60, 20, 30])
        self.assertAlmostEqual(again.volume(), 12000, 2)
        self.assertEqual((settings, notes), ({}, []))
        self.assertEqual(threemf.read_object(self.path).size().tolist(), [10, 20, 30])

    def test_items_stand_on_the_bed_each(self):
        self.put(model(obj(1, shapes.box(10, 10, 10)), '<item objectid="1" %s/><item objectid="1" %s/>'
                       '<item objectid="1" printable="0"/>' % (move(0, 0, 5), move(20, 0, -3))))
        m = threemf.read(self.path)[0]
        self.assertEqual((m.low().tolist(), m.high().tolist()), ([0, 0, 0], [30, 10, 10]))

    def test_units_and_a_mirrored_item(self):
        self.put(model(obj(1, shapes.box(1, 1, 1)), '<item objectid="1" transform="-1 0 0 0 1 0 0 0 1 0 0 0"/>', "inch"))
        self.assertAlmostEqual(threemf.read(self.path)[0].volume(), 25.4 ** 3, 2)

    def test_prusaslicers_modifier_is_left_out(self):
        both = shapes.join([shapes.box(10, 10, 10), shapes.box(50, 50, 50)])
        volume = '<volume firstid="%d" lastid="%d"><metadata type="volume" key="volume_type" value="%s"/></volume>'
        self.put(model(obj(1, both), '<item objectid="1"/>'), prusa='<config><object id="1">%s%s</object></config>'
                 % (volume % (0, 11, "ModelPart"), volume % (12, 23, "NegativeVolume")))
        m, _, notes = threemf.read(self.path)
        self.assertEqual(m.size().tolist(), [10, 10, 10])
        self.assertEqual(len(notes), 1)

    def test_bambus_parts_in_another_file_and_its_first_plate(self):
        parts = '<object id="%d" type="model"><components><component p:path="/3D/Objects/a.model" objectid="1" %s/>%s</components></object>'
        blocker = '<component p:path="/3D/Objects/a.model" objectid="2"/>'
        plate = '<plate><model_instance><metadata key="object_id" value="%d"/></model_instance></plate>'
        self.put(model(parts % (7, move(5, 5, 0), blocker) + parts % (8, move(0, 0, 0), ""),
                       '<item objectid="7"/><item objectid="8" %s/>' % move(300, 0, 0)),
                 part=model(obj(1, shapes.box(10, 10, 10)) + obj(2, shapes.box(90, 90, 90)), ""),
                 bambu='<config><object id="7"><part id="1" subtype="normal_part"/><part id="2" subtype="support_blocker"/>'
                       "</object>%s%s</config>" % (plate % 7, plate % 8))
        m, _, notes = threemf.read(self.path)
        self.assertEqual(m.size().tolist(), [10, 10, 10])
        self.assertIn("2 plates", notes[0])

    def test_only_harmless_settings_come_along(self):
        main = model(obj(1, shapes.box(1, 1, 1)), '<item objectid="1"/>')
        self.put(main, config="; support_material = 1\n; fill_density = 40%\n; perimeters = 3; rm\n"
                              "; post_process = /bin/evil\n; start_gcode = M104 S500\n")
        self.assertEqual(threemf.read(self.path)[1], {"support_material": "1", "fill_density": "40%"})
        self.put(main, project=json.dumps({"enable_support": "0", "wall_loops": "4", "machine_start_gcode": "x",
                                           "sparse_infill_density": ["15%"]}))
        self.assertEqual(threemf.read(self.path)[1], {"support_material": "0", "perimeters": "4"})

    def test_broken_files_are_told(self):
        loop = '<object id="1" type="model"><components><component objectid="1"/></components></object>'
        for main in ("", "<model", model("", '<item objectid="9"/>'), model(loop, '<item objectid="1"/>'), model("", ""),
                     model('<object id="1"><mesh><vertices><vertex x="1"/></vertices></mesh></object>', "")):
            self.put(main)
            with self.subTest(main=main[:60]), self.assertRaises(ModelError):
                threemf.read(self.path)
        with open(self.path, "wb") as f:
            f.write(b"PK not a zip")
        with self.assertRaises(ModelError):
            threemf.read(self.path)


if __name__ == "__main__":
    unittest.main()
