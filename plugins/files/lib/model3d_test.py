"""model3d.py: a 3MF's own thumbnail (by its relationships, by the slicers' names), none in a 3MF without one or a
broken zip, a member that isn't a picture or is too big left out; the still of an STL and of a 3MF drawn by Forge's
renderer; and peek.py and thumbs.py giving the picture. Made-up models in a throwaway folder and cache (#5213)."""
import os, shutil, struct, sys, tempfile, unittest, zipfile, zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import model3d

try:
    import numpy  # noqa: F401  (what Forge's renderer draws with)
except ImportError:
    numpy = None
try:
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
except (ImportError, ValueError):
    GdkPixbuf = None

# A tetrahedron, 20 mm: four triangles
POINTS = [(0, 0, 0), (20, 0, 0), (0, 20, 0), (0, 0, 20)]
FACES = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]
MODEL = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" '
         'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources><object id="1" type="model">'
         '<mesh><vertices>' + "".join('<vertex x="%d" y="%d" z="%d"/>' % p for p in POINTS) + '</vertices><triangles>'
         + "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % f for f in FACES)
         + '</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')
RELS = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships '
        'xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel-1" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>%s</Relationships>')
THUMB_REL = '<Relationship Id="rel-2" Type="%s" Target="%%s"/>' % model3d.THUMB_TYPE


def png(w=4, h=3, rgb=(30, 120, 200)):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    rows = b"".join(b"\0" + bytes(rgb) * w for _ in range(h))
    return (model3d.PNG + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def three_mf(path, members=None, thumb_target=None):
    """A 3MF with the tetrahedron, and the extra members given ({name: bytes}); its relationships name thumb_target"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
        z.writestr("_rels/.rels", RELS % (THUMB_REL % thumb_target if thumb_target else ""))
        z.writestr("3D/3dmodel.model", MODEL)
        for name, data in (members or {}).items():
            z.writestr(name, data)
    return path


def stl(path):
    rec = b"".join(struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *POINTS[i]) for i in f) + b"\0\0"
                   for f in FACES)
    Path(path).write_bytes(b"made-up".ljust(80, b" ") + struct.pack("<I", len(FACES)) + rec)
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        os.environ["XDG_CACHE_HOME"] = str(self.dir / "cache")

    def tearDown(self):
        shutil.rmtree(self.dir)


class Embedded(Base):
    def test_slicers_name(self):
        data = png()
        f = three_mf(self.dir / "a.3mf", {"Metadata/thumbnail.png": data})
        self.assertEqual(model3d.embedded(f), data)

    def test_relationships_name_it_first(self):
        mine, other = png(rgb=(1, 2, 3)), png()
        f = three_mf(self.dir / "a.3MF", {"Metadata/plate_1.png": other, "Pics/cover.png": mine}, "/Pics/cover.png")
        self.assertEqual(model3d.embedded(f), mine)

    def test_jpeg_kept_as_jpeg(self):
        data = model3d.JPEG + b"\xe0 made up"
        f = three_mf(self.dir / "a.3mf", {"Metadata/thumbnail.jpg": data})
        self.assertEqual(model3d.embedded(f), data)
        out = model3d.picture(f, self.dir)
        self.assertEqual(out.name, "picture.jpg")

    def test_none_without_one(self):
        self.assertIsNone(model3d.embedded(three_mf(self.dir / "a.3mf")))

    def test_relationship_to_a_missing_member_falls_back(self):
        data = png()
        f = three_mf(self.dir / "a.3mf", {"Metadata/thumbnail.png": data}, "/nowhere.png")
        self.assertEqual(model3d.embedded(f), data)

    def test_not_a_picture_left_out(self):
        f = three_mf(self.dir / "a.3mf", {"Metadata/thumbnail.png": b"<html>not a picture</html>"})
        self.assertIsNone(model3d.embedded(f))

    def test_too_big_left_out(self):
        big = model3d.PNG + bytes(model3d.THUMB_MAX)
        f = three_mf(self.dir / "a.3mf", {"Metadata/thumbnail.png": big})
        self.assertIsNone(model3d.embedded(f))

    def test_broken_zip(self):
        f = self.dir / "broken.3mf"
        f.write_bytes(b"PK\x03\x04 cut short, not a zip at all")
        self.assertIsNone(model3d.embedded(f))
        f.write_bytes(three_mf(self.dir / "whole.3mf", {"Metadata/thumbnail.png": png()}).read_bytes()[:200])
        self.assertIsNone(model3d.embedded(f))

    def test_stl_has_none(self):
        self.assertIsNone(model3d.embedded(stl(self.dir / "a.stl")))


class Render(Base):
    def test_broken_model_draws_nothing(self):
        f = self.dir / "broken.stl"
        f.write_bytes(b"solid nothing\nfacet normal 0 0 1\n vertex 1 2\nendsolid\n")
        self.assertFalse(model3d.render(f, self.dir / "out.png"))
        self.assertFalse((self.dir / "out.png").exists())
        broken = self.dir / "broken.3mf"
        broken.write_bytes(b"PK\x03\x04 not a zip")
        self.assertIsNone(model3d.picture(broken, self.dir))

    def test_too_slow_is_given_up(self):
        self.assertFalse(model3d.render(stl(self.dir / "a.stl"), self.dir / "out.png", timeout=0.001))

    @unittest.skipUnless(numpy and GdkPixbuf, "needs numpy (Forge's renderer) and GdkPixbuf")
    def test_stl_and_3mf_drawn(self):
        for f in (stl(self.dir / "a.stl"), three_mf(self.dir / "b.3mf")):
            out = self.dir / (f.name + ".png")
            self.assertTrue(model3d.render(f, out), f.name)
            pb = GdkPixbuf.Pixbuf.new_from_file(str(out))
            self.assertEqual((pb.get_width(), pb.get_height()), (512, 512))
            self.assertTrue(pb.get_has_alpha())
            alpha = pb.get_pixels()[3::4]
            self.assertTrue(0 < sum(a > 0 for a in alpha) < len(alpha))     # the model, and clear around it


class Limits(Base):
    def test_drawing_limits_itself(self):
        """CPU and memory are bounded in the child, and it dies with its parent (no timeout once that is gone)"""
        import subprocess
        code = ("import resource, sys; sys.path.insert(0, sys.argv[1]); import model3d, os; model3d._limits(os.getppid());"
                "print(resource.getrlimit(resource.RLIMIT_CPU)[0], resource.getrlimit(resource.RLIMIT_AS)[0])")
        out = subprocess.run([sys.executable, "-I", "-c", code, str(Path(model3d.__file__).parent)],
                             capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(out, [str(model3d.RENDER_CPU), str(model3d.RENDER_MEMORY)])

    def test_parent_already_gone(self):
        import subprocess
        r = subprocess.run([sys.executable, "-I", model3d.__file__, "--render", str(stl(self.dir / "a.stl")),
                            str(self.dir / "out.png"), "1"], capture_output=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.dir / "out.png").exists())


class Peek(Base):
    def test_fifo_not_opened(self):
        import peek
        f = self.dir / "a.3mf"
        os.mkfifo(f)
        self.assertNotIn("picture", peek.peek(f))

    def test_picture_kept_and_failure_remembered(self):
        import peek
        f = three_mf(self.dir / "a.3mf", {"Metadata/thumbnail.png": png()})
        got = peek.peek(f)["picture"]
        self.assertEqual(Path(got).read_bytes(), png())
        self.assertEqual(peek.peek(f)["picture"], got)
        broken = self.dir / "b.stl"
        broken.write_bytes(b"solid x\n vertex 1\n")
        self.assertIsNone(peek.peek(broken)["picture"])
        self.assertEqual([p.stat().st_size for p in (Path(got).parent).glob("*.png") if p != Path(got)], [0])

    @unittest.skipUnless(numpy, "needs numpy (Forge's renderer)")
    def test_stl_drawn(self):
        import peek
        got = peek.peek(stl(self.dir / "a.stl"))["picture"]
        self.assertTrue(got and Path(got).read_bytes().startswith(model3d.PNG))


@unittest.skipUnless(GdkPixbuf, "needs GdkPixbuf")
class Thumbs(Base):
    def test_3mf_thumbnail_in_the_cache(self):
        import thumbs
        self.assertEqual(thumbs.kind("x.STL"), "model")
        f = three_mf(self.dir / "a.3mf", {"Metadata/thumbnail.png": png(300, 150)})
        out = thumbs.draw(f, "large")
        pb = GdkPixbuf.Pixbuf.new_from_file(str(out))
        self.assertEqual((pb.get_width(), pb.get_height()), (256, 128))

    def test_broken_marked_failed(self):
        import thumbs
        f = self.dir / "b.3mf"
        f.write_bytes(b"PK broken")
        self.assertIsNone(thumbs.draw(f, "large"))
        self.assertTrue(thumbs.names(f, "large")[2].exists())

    @unittest.skipUnless(numpy, "needs numpy (Forge's renderer)")
    def test_3mf_without_thumbnail_drawn(self):
        import thumbs
        out = thumbs.draw(three_mf(self.dir / "a.3mf"), "large")
        pb = GdkPixbuf.Pixbuf.new_from_file(str(out))
        self.assertEqual((pb.get_width(), pb.get_height()), (256, 256))


if __name__ == "__main__":
    unittest.main()
