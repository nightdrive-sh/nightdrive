"""gcode.py and toolpath.py: the slicers' thumbnail blocks (PrusaSlicer's, Creality's, the largest taken, a QOI turned
into PNG, a broken base64 block left out), the facts from PrusaSlicer's, Orca's and Cura's comments, the toolpath (absolute and
relative extrusion, travel left out, an arc, the purge line) and its still, and peek.py and thumbs.py giving the
picture and the facts. Made-up G-code in a throwaway folder and cache (#5218)."""
import base64, os, shutil, struct, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gcode
import toolpath
from model3d_test import png

try:
    import numpy
except ImportError:
    numpy = None
try:
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
except (ImportError, ValueError):
    GdkPixbuf = None


def block(data, begin="thumbnail begin {w}x{h} {n}", end="thumbnail end", w=4, h=3):
    text = base64.b64encode(data).decode()
    lines = [text[i:i + 78] for i in range(0, len(text), 78)]
    return "\n".join([";", "; " + begin.format(w=w, h=h, n=len(text))] + ["; " + x for x in lines] + ["; " + end, ";"])


def qoi(w, h, rgba):
    """Every pixel as QOI_OP_RGBA, then the rest of the picture as one run of the last"""
    body = bytes([0xFF]) + bytes(rgba) + bytes([0xC0 | (w * h - 2)])
    return b"qoif" + struct.pack(">IIBB", w, h, 4, 0) + body + b"\0" * 7 + b"\1"


# A 20 mm square, two layers and a third, with a purge line far off at the bed's edge and a travel move
MOVES = """G90
M83
G1 Z0.3
G1 X-2 Y0 E0.5
G1 X-2 Y150 E10
G1 Z0.2
G0 X100 Y100
G1 X120 Y100 E1
G1 X120 Y120 E1
G1 X100 Y120 E1
G1 X100 Y100 E1
G1 Z0.4
G1 X120 Y100 E1
G1 X120 Y120 E1
G1 Z0.6
G1 X100 Y120 E1
G1 X100 Y100 E-0.8
"""


def gcode_file(path, head="", tail=""):
    Path(path).write_text(head + "\n" + MOVES + tail + "\n")
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        os.environ["XDG_CACHE_HOME"] = str(self.dir / "cache")

    def tearDown(self):
        shutil.rmtree(self.dir)


class Thumbnails(Base):
    def test_largest_png_taken(self):
        small, big = png(2, 2), png(30, 20)
        f = gcode_file(self.dir / "a.gcode", block(small, w=2, h=2) + "\n" + block(big, w=30, h=20))
        self.assertEqual(gcode.embedded(f), big)

    def test_creality_and_jpeg(self):
        jpeg = b"\xff\xd8\xff\xe0 made-up jpeg"
        f = gcode_file(self.dir / "a.gcode", block(jpeg, "jpg begin {w}*{h} {n} 1 2 0", "jpg end", 300, 300))
        self.assertEqual(gcode.embedded(f), jpeg)

    def test_qoi_turned_into_png(self):
        f = gcode_file(self.dir / "a.gcode", block(qoi(3, 2, (10, 20, 30, 255)), "thumbnail_QOI begin {w}x{h} {n}",
                                                   "thumbnail_QOI end", 3, 2))
        data = gcode.embedded(f)
        self.assertTrue(data.startswith(gcode.PNG))
        if GdkPixbuf:
            loader = GdkPixbuf.PixbufLoader()
            loader.write(data)
            loader.close()
            pb = loader.get_pixbuf()
            self.assertEqual((pb.get_width(), pb.get_height()), (3, 2))
            self.assertEqual(bytes(pb.get_pixels()[:4]), bytes((10, 20, 30, 255)))

    def test_broken_block_left_out(self):
        broken = "\n".join([";", "; thumbnail begin 300x300 40", "; iVBORw0KGgo!!!not*base64", "; thumbnail end"])
        not_picture = block(b"<html>not a picture</html>", w=300, h=300)
        unclosed = "\n".join(["; thumbnail begin 900x900 40", "; " + base64.b64encode(png()).decode()])
        good = png()
        f = gcode_file(self.dir / "a.gcode", "\n".join([broken, not_picture, block(good), unclosed]))
        self.assertEqual(gcode.embedded(f), good)

    def test_none(self):
        self.assertIsNone(gcode.embedded(gcode_file(self.dir / "a.gcode")))

    def test_hostile_files_read_quickly(self):
        """A block never closed with many short lines, and a file with no newline: read in bounded time and memory"""
        import time
        f = self.dir / "a.gcode"
        f.write_bytes(b"; thumbnail begin 10x10 100\n" + b"; A\n" * 300000)
        start = time.monotonic()
        self.assertIsNone(gcode.embedded(f))
        f.write_bytes(b"; " + b"A" * (20 << 20) + b"\n")
        self.assertIsNone(gcode.embedded(f))
        self.assertLess(time.monotonic() - start, 10)


class Facts(Base):
    def test_prusaslicer_at_the_end(self):
        tail = ("; filament used [mm] = 7497.59\n; filament used [g] = 22.36\n"
                "; estimated printing time (normal mode) = 1h 14m 15s\n; first_layer_height = 0.3\n; layer_height = 0.2\n")
        got = gcode.facts(gcode_file(self.dir / "a.gcode", tail=tail))
        self.assertEqual(got, {"time": 4455, "length": 7497.59, "weight": 22.36, "layer": 0.2})
        self.assertEqual(gcode.described(got), {"time": "1 h 14 min", "filament": "7.50 m, 22.4 g", "layer": "0.2 mm"})

    def test_cura_metres_and_seconds(self):
        got = gcode.facts(gcode_file(self.dir / "a.gcode", ";TIME:3296.16\n;Filament used:5.71999m\n;Layer height:0.200"))
        self.assertEqual(got, {"time": 3296.16, "length": 5719.99, "layer": 0.2})
        self.assertEqual(gcode.described(got)["time"], "55 min")

    def test_orca_two_on_a_line_and_two_extruders(self):
        head = ("; model printing time: 1h 2m 3s; total estimated time: 1d 1h 10m 4s\n"
                "; total filament weight [g] : 3.70,1.30\n")
        got = gcode.facts(gcode_file(self.dir / "a.gcode", head))
        self.assertEqual(got["time"], 86400 + 4204)
        self.assertAlmostEqual(got["weight"], 5.0)
        self.assertEqual(gcode.described(got)["time"], "25 h 10 min")

    def test_none(self):
        self.assertEqual(gcode.facts(gcode_file(self.dir / "a.gcode")), {})
        self.assertEqual(gcode.described({}), {})


class Toolpath(Base):
    def segs(self, text):
        flat = toolpath.segments(text.encode().splitlines())
        return [tuple(round(v, 3) for v in flat[i:i + 6]) for i in range(0, len(flat), 6)]

    def test_extruding_moves_only(self):
        got = self.segs(MOVES)
        self.assertEqual(len(got), 9)                         # the purge's two, the square's four and three more
        self.assertNotIn((-2, 150, 0.2, 100, 100, 0.2), got)  # the travel (G0, no E)
        self.assertNotIn((100, 120, 0.6, 100, 100, 0.6), got)  # a retraction moving

    def test_absolute_extrusion_and_g92(self):
        got = self.segs("G90\nM82\nG1 X10 Y0 E1\nG1 X20 Y0 E0.5\nG92 E0\nG1 X30 Y0 E1\nG91\nG1 X5 E1\n")
        self.assertEqual(got, [(0, 0, 0, 10, 0, 0), (20, 0, 0, 30, 0, 0), (30, 0, 0, 35, 0, 0)])

    def test_arc(self):
        got = self.segs("G90\nM83\nG1 X10 Y0\nG3 X-10 Y0 I-10 J0 E5\n")     # half a circle round the origin
        self.assertGreater(len(got), 10)
        self.assertEqual(got[-1][3:5], (-10, 0))
        self.assertTrue(all(y >= -1e-3 for s in got for y in (s[1], s[4])))    # anticlockwise: over the top

    @unittest.skipUnless(numpy and GdkPixbuf, "needs numpy and GdkPixbuf")
    def test_drawn_without_the_purge(self):
        out = self.dir / "out.png"
        self.assertTrue(gcode.render(gcode_file(self.dir / "a.gcode"), out))
        pb = GdkPixbuf.Pixbuf.new_from_file(str(out))
        self.assertEqual((pb.get_width(), pb.get_height()), (512, 512))
        alpha = numpy.frombuffer(bytes(pb.get_pixels()), numpy.uint8).reshape(512, pb.get_rowstride() // 4, 4)[:, :512, 3]
        ys, xs = numpy.nonzero(alpha)
        # The square fills the picture: the purge, 100 mm away, would have shrunk it to a corner
        self.assertGreater(xs.max() - xs.min(), 400)

    def test_nothing_extruded_draws_nothing(self):
        f = self.dir / "a.gcode"
        f.write_text("G28\nG0 X10 Y10\n")
        self.assertFalse(gcode.render(f, self.dir / "out.png"))
        self.assertFalse(gcode.render(f, self.dir / "out.png", timeout=0.001))


class Peek(Base):
    def test_thumbnail_and_facts(self):
        import peek
        f = gcode_file(self.dir / "a.gcode", block(png()), "; filament used [g] = 2.5\n; layer_height = 0.15\n")
        got = peek.peek(f)
        self.assertEqual(Path(got["picture"]).read_bytes(), png())
        self.assertEqual(got["print"], {"filament": "2.5 g", "layer": "0.15 mm"})
        self.assertNotIn("text", got)

    def test_nothing_to_draw_shows_its_text(self):
        import peek
        f = self.dir / "a.gcode"
        f.write_text("G28\n; just homing\n")
        got = peek.peek(f)
        self.assertIsNone(got["picture"])
        self.assertIn("G28", got["text"])

    def test_fifo_not_opened(self):
        import peek
        f = self.dir / "a.gcode"
        os.mkfifo(f)
        self.assertNotIn("picture", peek.peek(f))


@unittest.skipUnless(GdkPixbuf, "needs GdkPixbuf")
class Thumbs(Base):
    def test_thumbnail_in_the_cache(self):
        import thumbs
        self.assertEqual(thumbs.kind("x.GCODE"), "gcode")
        out = thumbs.draw(gcode_file(self.dir / "a.gcode", block(png(300, 150), w=300, h=150)), "large")
        pb = GdkPixbuf.Pixbuf.new_from_file(str(out))
        self.assertEqual((pb.get_width(), pb.get_height()), (256, 128))

    @unittest.skipUnless(numpy, "needs numpy")
    def test_toolpath_drawn(self):
        import thumbs
        out = thumbs.draw(gcode_file(self.dir / "a.gcode"), "large")
        pb = GdkPixbuf.Pixbuf.new_from_file(str(out))
        self.assertEqual((pb.get_width(), pb.get_height()), (256, 256))


if __name__ == "__main__":
    unittest.main()
