"""Inbox files for <audio>/<video> (media.py): byte ranges as iOS asks for them, and Ogg converted to AAC once.

    python3 config/companion/lib/media_test.py
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import media  # noqa: E402


class Range(unittest.TestCase):
    def test_ranges(self):
        r = media.byte_range
        self.assertIsNone(r(None, 100))
        self.assertIsNone(r("", 100))
        self.assertEqual(r("bytes=0-1", 100), (0, 1))            # iOS's first probe
        self.assertEqual(r("bytes=10-", 100), (10, 99))          # open-ended
        self.assertEqual(r("bytes=90-500", 100), (90, 99))       # past the end: cut to it
        self.assertEqual(r("bytes=-30", 100), (70, 99))          # the last 30
        self.assertEqual(r("bytes=-500", 100), (0, 99))
        self.assertIsNone(r("bytes=0-1,5-9", 100))               # several: the whole file
        self.assertIsNone(r("items=0-1", 100))
        for bad in ("bytes=100-", "bytes=5-2", "bytes=-0"):
            with self.assertRaises(ValueError):
                r(bad, 100)


class FakeHandler:
    """What media.send uses of BaseHTTPRequestHandler: the request's headers, and the answer's"""
    def __init__(self, rng=None):
        self.headers = {"Range": rng} if rng else {}
        self.sent, self.code = {}, None
        self.wfile = io.BytesIO()

    def send_response(self, code):
        self.code = code

    def send_header(self, k, v):
        self.sent[k] = v

    def end_headers(self):
        pass


class Send(unittest.TestCase):
    """A file's type is its sender's (#4776): nothing but pictures, sound, video and PDF opens on the page's origin,
    and nothing opened there runs a script."""
    def serve(self, name, ctype, rng=None):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, name)
        with open(path, "wb") as f:
            f.write(b"<script>fetch('/api/actions/1',{method:'POST'})</script>")
        h = FakeHandler(rng)
        media.send(h, path, ctype)
        return h

    def test_html_and_script_are_downloads_in_a_sandbox(self):
        for name, ctype in (("a.html", "text/html"), ("x.js", "text/javascript"), ("p.svg", "image/svg+xml"),
                            ("b.xhtml", "application/xhtml+xml"), ("n.txt", "text/plain"), ("q", "")):
            h = self.serve(name, ctype)
            self.assertTrue(h.sent["Content-Disposition"].startswith("attachment;"), name)
            self.assertTrue(h.sent["Content-Security-Policy"].startswith("sandbox;"), name)
            self.assertNotIn("allow-scripts", h.sent["Content-Security-Policy"])

    def test_a_wrong_type_is_neither_inline_nor_a_header(self):
        for ctype in ("text/html\r\nX-Evil: 1", "IMAGE/PNG; x=1", "nonsense"):
            h = self.serve("a.html", ctype)
            self.assertRegex(h.sent["Content-Type"], r"^[\w.+-]+/[\w.+-]+$")
        self.assertEqual(self.serve("a.png", "IMAGE/PNG; x=1").sent["Content-Type"], "image/png")
        self.assertEqual(self.serve("a.html", "text/html\r\nX: 1").sent["Content-Type"], "application/octet-stream")

    def test_media_stays_inline(self):
        for name, ctype in (("p.jpg", "image/jpeg"), ("v.ogg", "audio/ogg"), ("c.mp4", "video/mp4")):
            h = self.serve(name, ctype)
            self.assertTrue(h.sent["Content-Disposition"].startswith("inline;"), name)
            self.assertTrue(h.sent["Content-Security-Policy"].startswith("sandbox;"), name)
            self.assertEqual(h.sent["Content-Type"], ctype)
        h = self.serve("c.mp4", "video/mp4", "bytes=0-1")             # ranges as before
        self.assertEqual((h.code, h.sent["Content-Range"], h.wfile.getvalue()), (206, "bytes 0-1/56", b"<s"))

    def test_pdf_inline_without_sandbox(self):
        h = self.serve("r.pdf", "application/pdf")
        self.assertTrue(h.sent["Content-Disposition"].startswith("inline;"))
        self.assertNotIn("Content-Security-Policy", h.sent)

    def test_name_in_the_header(self):
        d = self.serve('sää "x".html', "text/html").sent["Content-Disposition"]
        self.assertIn('filename="s__ _x_.html"', d)
        self.assertIn("filename*=UTF-8''s%C3%A4%C3%A4%20%22x%22.html", d)


def encoders():
    if not shutil.which("ffmpeg"):
        return ""
    return subprocess.run(["ffmpeg", "-v", "error", "-encoders"], capture_output=True, text=True).stdout


ENC = encoders()


@unittest.skipUnless(" aac " in ENC and " libvorbis " in ENC, "needs ffmpeg with aac and libvorbis")
class Convert(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.cache = media.CACHE
        media.CACHE = os.path.join(self.dir, "cache")
        self.addCleanup(setattr, media, "CACHE", self.cache)

    def test_ogg_once(self):
        src = os.path.join(self.dir, "note.ogg")
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=d=1", "-c:a", "libvorbis",
                        src], check=True)
        out = media.as_m4a(src, "audio/ogg")
        with open(out, "rb") as f:
            self.assertEqual(f.read(12)[4:8], b"ftyp")              # an MP4 container
        self.assertEqual(media.as_m4a(src, "audio/ogg"), out)        # from the cache the second time
        self.assertEqual(os.listdir(media.CACHE), [os.path.basename(out)])

    def test_not_audio(self):
        with self.assertRaises(media.MediaError):
            media.as_m4a(__file__, "video/webm")


if __name__ == "__main__":
    unittest.main()
