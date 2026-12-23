"""thumbs.py: the freedesktop cache's names, a picture drawn once and used again, a changed file drawn again, a file
that can't be drawn marked as failed, and the other kinds left out. Runs in a throwaway XDG_CACHE_HOME."""
import hashlib, io, json, os, shutil, subprocess, sys, tempfile, unittest, unittest.mock
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import thumbs

try:
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
except (ImportError, ValueError):
    GdkPixbuf = None


def picture(path, w, h):
    pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, w, h)
    pb.fill(0x3366ccff)
    pb.savev(str(path), "png", [], [])


class Names(unittest.TestCase):
    def test_key_is_md5_of_uri(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["XDG_CACHE_HOME"] = d
            u, out, fail = thumbs.names("/tmp/a b.png", "large")
            self.assertEqual(u, "file:///tmp/a%20b.png")
            self.assertEqual(out, Path(d) / "thumbnails/large" / (hashlib.md5(u.encode()).hexdigest() + ".png"))
            self.assertEqual(fail.parent, Path(d) / "thumbnails/fail/nightdrive-files")

    def test_kinds(self):
        self.assertEqual(thumbs.kind("a.JPG"), "image")
        self.assertEqual(thumbs.kind("a.pdf"), "pdf")
        self.assertEqual(thumbs.kind("a.mkv"), "video")
        self.assertIsNone(thumbs.kind("a.txt"))


@unittest.skipUnless(GdkPixbuf, "needs GdkPixbuf (python3-gobject, gdk-pixbuf2)")
class Draw(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        os.environ["XDG_CACHE_HOME"] = os.path.join(self.dir, "cache")
        self.src = Path(self.dir) / "photo.png"
        picture(self.src, 800, 400)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def run_main(self, *paths):
        buf = io.StringIO()
        with redirect_stdout(buf):
            thumbs.main(["thumbs.py", "large", *map(str, paths)])
        return [json.loads(line) for line in buf.getvalue().splitlines()]

    def test_draws_at_size_with_uri_and_mtime(self):
        out = thumbs.draw(self.src, "large")
        pb = GdkPixbuf.Pixbuf.new_from_file(str(out))
        self.assertEqual((pb.get_width(), pb.get_height()), (256, 128))
        self.assertEqual(pb.get_option("tEXt::Thumb::URI"), thumbs.uri(self.src))
        self.assertEqual(pb.get_option("tEXt::Thumb::MTime"), str(int(self.src.stat().st_mtime)))
        self.assertEqual(oct(out.stat().st_mode & 0o777), "0o600")

    def test_small_picture_not_enlarged(self):
        small = Path(self.dir) / "icon.png"
        picture(small, 40, 20)
        pb = GdkPixbuf.Pixbuf.new_from_file(str(thumbs.draw(small, "large")))
        self.assertEqual((pb.get_width(), pb.get_height()), (40, 20))

    def test_cached_used_again_and_changed_drawn_again(self):
        out = thumbs.draw(self.src, "large")
        first = out.stat().st_mtime_ns
        self.assertEqual(thumbs.draw(self.src, "large"), out)
        self.assertEqual(out.stat().st_mtime_ns, first)
        picture(self.src, 400, 400)
        os.utime(self.src, (1_000_000_000, 1_000_000_000))
        thumbs.draw(self.src, "large")
        pb = GdkPixbuf.Pixbuf.new_from_file(str(out))
        self.assertEqual(pb.get_option("tEXt::Thumb::MTime"), "1000000000")
        self.assertEqual(pb.get_width(), 256)

    def test_a_cached_one_is_checked_without_drawing_it(self):
        """Its text fields alone, as gdk-pixbuf reads them; one cut short, or no PNG at all, is drawn again (#5778)"""
        out = thumbs.draw(self.src, "large")
        whole = out.read_bytes()
        text = thumbs._text(out)
        pb = GdkPixbuf.Pixbuf.new_from_file(str(out))
        for key in ("Thumb::URI", "Thumb::MTime", "Thumb::Size", "Software"):
            self.assertEqual(text[key], pb.get_option("tEXt::" + key))
        with unittest.mock.patch.object(thumbs, "_pixbuf", side_effect=AssertionError("decoded")):
            self.assertTrue(thumbs.valid(out, self.src.stat()))
        for broken in (whole[:-20], whole[:60], b"", b"not a picture"):
            out.write_bytes(broken)
            self.assertFalse(thumbs.valid(out, self.src.stat()))
            self.assertEqual(thumbs.draw(self.src, "large").read_bytes(), whole)

    def test_broken_marked_failed_and_left(self):
        bad = Path(self.dir) / "broken.jpg"
        bad.write_bytes(b"not a picture")
        self.assertIsNone(thumbs.draw(bad, "large"))
        _, out, fail = thumbs.names(bad, "large")
        self.assertFalse(out.exists())
        self.assertTrue(fail.exists())
        self.assertIsNone(thumbs.draw(bad, "large"))

    def test_main_prints_drawn_and_skips_others(self):
        text = Path(self.dir) / "notes.txt"
        text.write_text("hi")
        rows = self.run_main(self.src, text, Path(self.dir) / "gone.png")
        self.assertEqual([r["path"] for r in rows], [str(self.src)])
        self.assertTrue(Path(rows[0]["thumb"]).exists())
        # A second run finds it in the cache
        self.assertEqual(self.run_main(self.src), rows)

    def test_paths_on_stdin(self):
        """As Format.wire writes them: a "%" and a byte that isn't UTF-8 come back (#4895)"""
        odd = os.fsencode(self.dir) + b"/100% k\xe4yr\xe4.png"
        shutil.copy(self.src, odd)
        wired = b"\0".join(p.replace(b"%", b"%25").replace(b"\xe4", b"%E4") for p in (os.fsencode(self.src), odd))
        run = subprocess.run([sys.executable, thumbs.__file__, "large", "--paths-from", "-"], input=wired,
                             capture_output=True, timeout=30, check=True)
        self.assertEqual([os.fsencode(json.loads(x)["path"]) for x in run.stdout.splitlines()],
                         [os.fsencode(self.src), odd])

    def test_drawn_again_when_changed_within_the_same_second(self):
        """The cache's time is in whole seconds: the size tells a file read half written from the whole one"""
        whole = self.src.read_bytes()
        self.src.write_bytes(whole[:60])
        os.utime(self.src, (1_000_000_000, 1_000_000_000))
        self.assertIsNone(thumbs.draw(self.src, "large"))
        self.src.write_bytes(whole)
        os.utime(self.src, (1_000_000_000, 1_000_000_000))
        self.assertIsNotNone(thumbs.draw(self.src, "large"))


@unittest.skipUnless(GdkPixbuf and shutil.which("pdftoppm"), "needs pdftoppm (poppler-utils)")
class Pdf(unittest.TestCase):
    def test_first_page(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["XDG_CACHE_HOME"] = d
            pdf = Path(d) / "doc.pdf"
            # The smallest PDF with one empty A4 page
            objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >>"]
            body, offsets = b"%PDF-1.4\n", []
            for i, o in enumerate(objs, 1):
                offsets.append(len(body))
                body += f"{i} 0 obj\n{o}\nendobj\n".encode()
            xref = len(body)
            body += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
            body += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
            body += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
            pdf.write_bytes(body)
            pb = GdkPixbuf.Pixbuf.new_from_file(str(thumbs.draw(pdf, "large")))
            self.assertEqual(pb.get_height(), 256)
            self.assertLess(pb.get_width(), 256)


if __name__ == "__main__":
    unittest.main()
