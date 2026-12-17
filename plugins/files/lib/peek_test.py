"""peek.py on sounds (#3416): each kind the preview plays is marked audio with its length, a cover is drawn once and a
sound without one is remembered as such (an empty file), and a video gets its length beside its frame. Made with ffmpeg
in a throwaway folder and XDG_CACHE_HOME. And a PDF peeked by several at once (the pane and the big preview, #3614):
each gets its first page, drawn once. And a photo stored on its side (EXIF orientation 6) has its size as it is shown,
sides swapped, as the window turns it (#4259). And a PDF's other pages, drawn one at a time for Quick Look's ← →, the
newest kept (#5358)."""
import json, os, shutil, subprocess, sys, tempfile, time, unittest, unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pdf_sample, peek

HAVE = all(shutil.which(t) for t in ("ffmpeg", "ffprobe"))


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, capture_output=True)


@unittest.skipUnless(HAVE, "needs ffmpeg and ffprobe")
class Sounds(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.environ["XDG_CACHE_HOME"] = str(self.tmp / "cache")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def tone(self, name, seconds=2, extra=()):
        p = self.tmp / name
        ff("-f", "lavfi", "-i", f"sine=duration={seconds}", *extra, str(p))
        return p

    def test_each_kind_is_audio_with_its_length(self):
        for name, extra in (("a.mp3", ()), ("a.ogg", ()), ("a.flac", ()), ("a.wav", ()),
                            ("a.m4a", ("-c:a", "aac")), ("a.opus", ("-c:a", "libopus"))):
            with self.subTest(name):
                d = peek.peek(self.tone(name, 2, extra))
                self.assertIs(d.get("audio"), True)
                self.assertAlmostEqual(d["duration"], 2, delta=0.1)
                self.assertNotIn("text", d)

    def test_no_cover_is_remembered(self):
        p = self.tone("plain.mp3")
        self.assertIsNone(peek.peek(p)["picture"])
        marks = list((self.tmp / "cache/nightdrive/files/peek").iterdir())
        self.assertEqual([m.stat().st_size for m in marks], [0])
        self.assertIsNone(peek.peek(p)["picture"])

    def test_cover_is_drawn(self):
        src, pic = self.tone("src.mp3"), self.tmp / "pic.png"
        ff("-f", "lavfi", "-i", "testsrc=size=64x64:duration=1", "-frames:v", "1", str(pic))
        p = self.tmp / "covered.mp3"
        ff("-i", str(src), "-i", str(pic), "-map", "0", "-map", "1", "-c", "copy", "-id3v2_version", "3",
           "-disposition:v", "attached_pic", str(p))
        d = peek.peek(p)
        self.assertTrue(d["picture"] and Path(d["picture"]).stat().st_size > 0)

    def test_video_has_its_length(self):
        p = self.tmp / "v.mp4"
        ff("-f", "lavfi", "-i", "testsrc=size=64x64:duration=2", "-pix_fmt", "yuv420p", str(p))
        d = peek.peek(p)
        self.assertNotIn("audio", d)
        self.assertIs(d["video"], True)       # the previews' VideoPlayer plays it (#3430)
        self.assertAlmostEqual(d["duration"], 2, delta=0.1)


# One page with a line of text, enough for pdftoppm
PDF = b"""%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] /Contents 4 0 R
  /Resources << /Font << /F1 5 0 R >> >> >> endobj
4 0 obj << /Length 40 >> stream
BT /F1 24 Tf 40 150 Td (A page) Tj ET
endstream endobj
5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj
trailer << /Root 1 0 R >>
%%EOF
"""
CLI = str(Path(__file__).resolve().parent / "cli.py")


@unittest.skipUnless(shutil.which("pdftoppm"), "needs pdftoppm (poppler-utils)")
class PdfAtOnce(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.environ["XDG_CACHE_HOME"] = str(self.tmp / "cache")
        self.cache = self.tmp / "cache/nightdrive/files/peek"

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_each_peek_at_once_gets_the_page(self):
        # A shared part file once made the later of two peeks find it gone and say there was no picture
        for n in range(4):
            pdf = self.tmp / f"new{n}.pdf"
            pdf.write_bytes(PDF)
            runs = [subprocess.Popen([sys.executable, "-I", CLI, "peek", str(pdf), "--long"], stdout=subprocess.PIPE,
                                     env=os.environ) for _ in range(3)]
            outs = [json.loads(r.communicate(timeout=30)[0]) for r in runs]
            with self.subTest(n):
                self.assertTrue(all(o["picture"] for o in outs), outs)
                self.assertEqual(len({o["picture"] for o in outs}), 1)
        self.assertEqual(sorted(p.suffix for p in self.cache.iterdir()), [".png"] * 4)

    def test_an_old_part_is_swept(self):
        self.cache.mkdir(parents=True)
        old, young = self.cache / "x.1.part.png", self.cache / "x.2.part.png"
        old.touch(); young.touch()
        os.utime(old, (time.time() - 3600,) * 2)
        pdf = self.tmp / "a.pdf"
        pdf.write_bytes(PDF)
        self.assertTrue(peek.peek(pdf)["picture"])
        self.assertFalse(old.exists())
        self.assertTrue(young.exists())


@unittest.skipUnless(shutil.which("pdftoppm") and shutil.which("pdfinfo"), "needs pdftoppm and pdfinfo (poppler-utils)")
class PdfPages(unittest.TestCase):
    """Quick Look's ← → turn a PDF's pages, each drawn only when turned to (#5358)"""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.environ["XDG_CACHE_HOME"] = str(self.tmp / "cache")
        self.pdf = self.tmp / "doc.pdf"
        self.pdf.write_bytes(pdf_sample.pdf(4))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_peek_counts_the_pages(self):
        d = peek.peek(self.pdf)
        self.assertEqual(d["pages"], 4)
        self.assertTrue(d["picture"])
        self.assertFalse((self.tmp / "cache/nightdrive/files/peek/pages").exists())     # none drawn but the first

    def test_a_page_is_drawn_once_and_differs(self):
        first = peek.peek(self.pdf)["picture"]
        two = subprocess.run([sys.executable, "-I", CLI, "pdf-page", str(self.pdf), "2"], capture_output=True,
                             text=True, env=os.environ, timeout=30)
        d = json.loads(two.stdout)
        self.assertEqual((d["path"], d["page"]), (str(self.pdf), 2))
        self.assertTrue(Path(d["picture"]).stat().st_size)
        self.assertNotEqual(Path(d["picture"]).read_bytes(), Path(first).read_bytes())
        again = peek.pdf_page(self.pdf, 2)["picture"]
        self.assertEqual(again, d["picture"])
        self.assertEqual(peek.pdf_page(self.pdf, 1)["picture"], first)      # page 1 is peek's own

    def test_no_such_page(self):
        self.assertIsNone(peek.pdf_page(self.pdf, 9)["picture"])

    def test_a_file_gone_is_an_answer_not_an_error(self):
        gone = subprocess.run([sys.executable, "-I", CLI, "pdf-page", str(self.tmp / "gone.pdf"), "2"],
                              capture_output=True, text=True, env=os.environ, timeout=30)
        self.assertEqual(gone.returncode, 0, gone.stderr)
        self.assertEqual(json.loads(gone.stdout), {"path": str(self.tmp / "gone.pdf"), "page": 2, "picture": None})

    def test_only_the_newest_pages_are_kept(self):
        self.pdf.write_bytes(pdf_sample.pdf(5))
        with unittest.mock.patch.object(peek, "PAGES_KEEP", 2):
            for n in (2, 3, 4, 5):
                self.assertTrue(peek.pdf_page(self.pdf, n)["picture"])
                time.sleep(0.02)                                      # mtimes apart
        kept = sorted(p.name.split("-")[-1] for p in (self.tmp / "cache/nightdrive/files/peek/pages").iterdir())
        self.assertEqual(kept, ["4.png", "5.png"])

    def test_not_a_pdf_has_no_count(self):
        bad = self.tmp / "broken.pdf"
        bad.write_bytes(b"%PDF-1.4 nothing")
        self.assertIsNone(peek.pdf_pages(bad))


def _exif(orientation, little=True):
    """An APP1 Exif segment with only an orientation tag, in either byte order"""
    import struct
    e = "<" if little else ">"
    tiff = (b"II" if little else b"MM") + struct.pack(e + "HI", 42, 8) + struct.pack(e + "H", 1) \
        + struct.pack(e + "HHI", 0x0112, 3, 1) + struct.pack(e + "HH", orientation, 0) + struct.pack(e + "I", 0)
    body = b"Exif\0\0" + tiff
    return b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body


class Orientation(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def jpeg(self, name, app1=b""):
        try:
            import gi
            gi.require_version("GdkPixbuf", "2.0")
            from gi.repository import GdkPixbuf
        except (ImportError, ValueError):
            self.skipTest("needs GdkPixbuf")
        pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 40, 30)
        pb.fill(0x336699ff)
        plain = self.tmp / "plain.jpg"
        pb.savev(str(plain), "jpeg", [], [])
        raw = plain.read_bytes()
        p = self.tmp / name
        p.write_bytes(raw[:2] + app1 + raw[2:])     # right after SOI, where a camera writes it
        return p

    def test_sideways_photo_has_its_sides_swapped(self):
        for little in (True, False):
            with self.subTest(little=little):
                p = self.jpeg("side.jpg", _exif(6, little))
                self.assertEqual(peek.jpeg_orientation(p), 6)
                self.assertEqual(peek.peek(p)["pixels"], [30, 40])

    def test_upright_and_untagged_keep_theirs(self):
        for name, app1 in (("up.jpg", _exif(1)), ("down.jpg", _exif(3)), ("none.jpg", b"")):
            with self.subTest(name):
                self.assertEqual(peek.peek(self.jpeg(name, app1))["pixels"], [40, 30])

    def test_not_a_jpeg_has_none(self):
        p = self.tmp / "a.png"
        p.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.assertIsNone(peek.jpeg_orientation(p))


if __name__ == "__main__":
    unittest.main()
