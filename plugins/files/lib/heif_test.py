"""HEIC and the other pictures Qt can't read (#5153): peek draws them into the cache for the window, turned once (a
HEIC's irot and its EXIF orientation say the same turn: applied both, it would lie on its other side), says so when one
can't be read, keeps only the newest in the cache; the grid's thumbnails turn them the same way. The HEICs are made
here (heif_sample.py), a test card whose white corner tells which way is up. Runs in a throwaway XDG_CACHE_HOME."""
import os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import heif_sample, peek, thumbs

try:
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    READS = {f.get_name() for f in GdkPixbuf.Pixbuf.get_formats()}
except (ImportError, ValueError):
    GdkPixbuf, READS = None, set()


def x265():
    if not shutil.which("ffmpeg"):
        return False
    r = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True)
    return "libx265" in r.stdout


MAKES = x265()
PIXBUF_HEIC = "heic" in READS          # glycin-loaders with libheif's HEVC decoder (libheif-ffmpeg)


def corner(path):
    """Where the test card's white corner is in the picture at path: "top-left", "top-right"…"""
    pb = GdkPixbuf.Pixbuf.new_from_file(str(path))
    w, h, n, stride, px = pb.get_width(), pb.get_height(), pb.get_n_channels(), pb.get_rowstride(), pb.get_pixels()

    def white(x, y):
        i = y * stride + x * n
        return all(c > 200 for c in px[i:i + 3])
    m = 3
    spots = {"top-left": (m, m), "top-right": (w - 1 - m, m), "bottom-left": (m, h - 1 - m),
             "bottom-right": (w - 1 - m, h - 1 - m)}
    found = [k for k, (x, y) in spots.items() if white(x, y)]
    return found[0] if len(found) == 1 else found


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(self.tmp / "cache")})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.tmp)

    def heic(self, name, **kw):
        p = self.tmp / name
        heif_sample.make(p, **kw)
        return p


class Kinds(unittest.TestCase):
    def test_heif_is_a_picture(self):
        self.assertIn(".heif", peek.IMAGES)
        self.assertEqual(thumbs.kind("IMG_1.HEIF"), "image")

    def test_qt_has_no_reader_for_heif_or_avif(self):
        for name in ("a.heic", "a.HEIF", "a.avif"):
            self.assertTrue(peek.needs_decoding(name), name)
        for name in ("a.jpg", "a.png", "a.gif", "a.svg"):
            self.assertFalse(peek.needs_decoding(name), name)

    def test_webp_and_tiff_only_without_qts_plugin(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(peek, "QT_IMAGE_PLUGINS", (d,)):
                self.assertTrue(peek.needs_decoding("a.webp"))
                self.assertTrue(peek.needs_decoding("a.tif"))
                Path(d, "libqwebp.so").touch()
                self.assertFalse(peek.needs_decoding("a.webp"))
                self.assertTrue(peek.needs_decoding("a.tiff"))


@unittest.skipUnless(MAKES and PIXBUF_HEIC, "needs ffmpeg with libx265 and GdkPixbuf reading HEIC (glycin-loaders, "
                                             "libheif-ffmpeg)")
class Decoded(Base):
    def test_turned_once_by_irot_with_exif_saying_the_same(self):
        for name in ("IMG_1.heic", "IMG_1.heif"):
            with self.subTest(name):
                d = peek.peek(self.heic(name, rotate=270, orientation=6))    # a quarter turn clockwise
                self.assertEqual(d["pixels"], [240, 320])
                self.assertTrue(d["decoded"].endswith(".jpg"))
                self.assertEqual(corner(d["decoded"]), "top-right")

    def test_upright(self):
        d = peek.peek(self.heic("up.heic"))
        self.assertEqual(d["pixels"], [320, 240])
        self.assertEqual(corner(d["decoded"]), "top-left")

    def test_drawn_once_and_used_again(self):
        p = self.heic("a.heic")
        first = peek.peek(p)["decoded"]
        with mock.patch.object(peek, "_decode_pixbuf", side_effect=AssertionError("drawn again")):
            self.assertEqual(peek.peek(p)["decoded"], first)

    def test_one_that_cant_be_read_has_none(self):
        p = self.tmp / "broken.heic"
        p.write_bytes(b"\0\0\0\x18ftypheic" + os.urandom(200))
        d = peek.peek(p)
        self.assertIs(d["image"], True)
        self.assertIsNone(d["decoded"])
        self.assertEqual([f.name for f in (self.tmp / "cache/nightdrive/files/peek/pictures").iterdir()], [])

    def test_the_cache_keeps_the_newest(self):
        with mock.patch.object(peek, "DECODE_KEEP", 2):
            got = [peek.peek(self.heic(f"{i}.heic"))["decoded"] for i in range(4)]
        kept = sorted(str(f) for f in Path(got[0]).parent.iterdir())
        self.assertEqual(kept, sorted(got[2:]))

    def test_thumbnail_turned_once(self):
        thumb = thumbs.draw(self.heic("IMG_2.heic", rotate=270, orientation=6), "large")
        pb = GdkPixbuf.Pixbuf.new_from_file(str(thumb))
        self.assertEqual((pb.get_width(), pb.get_height()), (192, 256))   # large: 256 on the longer side
        self.assertEqual(corner(thumb), "top-right")


@unittest.skipUnless(shutil.which("magick") and "tiff" in READS, "needs ImageMagick and GdkPixbuf reading TIFF")
class TurnedTiff(Base):
    """A TIFF stored on its side (EXIF orientation 6): drawn turned, and its size the turned one too"""
    def test_size_as_drawn(self):
        p = self.tmp / "side.tiff"
        subprocess.run(["magick", "-size", "64x48", "xc:red", "-orient", "RightTop", str(p)], check=True)
        with mock.patch.object(peek, "QT_IMAGE_PLUGINS", ()):
            d = peek.peek(p)
        pb = GdkPixbuf.Pixbuf.new_from_file(d["decoded"])
        self.assertEqual((pb.get_width(), pb.get_height()), (48, 64))
        self.assertEqual(d["pixels"], [48, 64])


@unittest.skipUnless(MAKES, "needs ffmpeg with libx265")
class Ffmpeg(Base):
    """Without glycin's HEIF reader, ffmpeg draws it, turned by its irot"""
    def test_turned_once(self):
        p = self.heic("IMG_3.heic", rotate=270, orientation=6)
        probe = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-f", "null", "-"], capture_output=True)
        if probe.returncode:
            self.skipTest("this ffmpeg doesn't read HEIF")
        with mock.patch.object(peek, "_decode_pixbuf", return_value=None):
            d = peek.peek(p)
        if GdkPixbuf:
            self.assertEqual(corner(d["decoded"]), "top-right")
        self.assertTrue(d["decoded"].endswith(".jpg"))


if __name__ == "__main__":
    unittest.main()
