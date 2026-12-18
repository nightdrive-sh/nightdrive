#!/usr/bin/env python3
"""books.py and epub.py: the library's folder read (titles, covers, books apart from magazines), an EPUB's parts in
reading order with their names (from the contents, else their headings, taken off the text), a part's title page, a
long part cut in even pieces, its pictures out of the zip, and where a book was left; a part nested too deep or too
big to unpack (a zip bomb) leaves only itself out. On a throwaway home."""

import contextlib
import io
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

HOME = tempfile.mkdtemp(prefix="reader-test-")
os.environ.update(HOME=HOME, XDG_CONFIG_HOME=HOME + "/.config", XDG_DATA_HOME=HOME + "/.local/share",
                  XDG_CACHE_HOME=HOME + "/.cache")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import books  # noqa: E402
import epub  # noqa: E402

LIBRARY = os.path.join(HOME, "Documents", "Books")
real_render = books.pdf.render


def tearDownModule():
    shutil.rmtree(HOME, ignore_errors=True)


def png(w, h):
    raw = b"".join(b"\0" + b"\x80" * w * 3 for _ in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def make_epub(path, long_part=0, gallery=0):
    z = zipfile.ZipFile(path, "w")
    z.writestr("mimetype", "application/epub+zip")
    z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
               '<rootfile full-path="OPS/book.opf"/></rootfiles></container>')
    z.writestr("OPS/img/cover.png", png(200, 300))
    z.writestr("OPS/img/map.png", png(400, 250))
    pages = {
        "part.xhtml": "<h1>Part One</h1>",
        "c1.xhtml": "<header><h1>The River</h1></header><p>%s</p><figure><img src='img/map.png'/>"
                    "<figcaption>The map</figcaption></figure><p>After.</p>" % ("Words. " * 60),
        "c2.xhtml": "<h2>II</h2>" + "<p>Line.</p>" * long_part if long_part else "<h2>II</h2><p>Short.</p>",
        "empty.xhtml": "",
    }
    if gallery:     # a chapter of pictures, one of them with a space in its name
        z.writestr("OPS/img/my pic.png", png(300, 200))
        pages["gallery.xhtml"] = "<h2>Plates</h2>" + "<p><img src='img/my%20pic.png'/></p>" * gallery
    for name, body in pages.items():
        z.writestr("OPS/" + name, "<html xmlns='http://www.w3.org/1999/xhtml'><body>%s</body></html>" % body)
    z.writestr("OPS/nav.xhtml", "<html xmlns:epub='http://www.idpf.org/2007/ops'><body><nav epub:type='toc'><ol>"
               "<li><a href='part.xhtml'>Part One</a></li><li><a href='c1.xhtml#top'>The River</a></li></ol></nav></body></html>")
    items = "".join('<item id="%s" href="%s" media-type="application/xhtml+xml"/>' % (n[:-6], n) for n in pages)
    z.writestr("OPS/book.opf", '<package xmlns="http://www.idpf.org/2007/opf"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
               '<dc:title>Winter</dc:title><dc:creator>E. Marsh</dc:creator></metadata><manifest>' + items +
               '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
               '<item id="cov" href="img/cover.png" media-type="image/png" properties="cover-image"/></manifest><spine>'
               + "".join('<itemref idref="%s"/>' % n[:-6] for n in pages) + "</spine></package>")
    z.close()


class Epub(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HOME)

    def test_parts_and_names(self):
        path = os.path.join(self.dir, "b.epub")
        make_epub(path)
        b = epub.Book(path)
        self.assertEqual((b.title, b.author, b.cover), ("Winter", "E. Marsh", "OPS/img/cover.png"))
        parts = epub.chapters(b)
        self.assertEqual([p["title"] for p in parts], ["Part One", "The River", "II"])
        self.assertEqual(parts[0]["blocks"], [])                        # a title page: its name alone
        self.assertEqual([x["t"] for x in parts[1]["blocks"]], ["p", "img", "p"])    # the heading taken off
        self.assertEqual(parts[1]["blocks"][1]["cap"], "The map")
        self.assertEqual(parts[1]["blocks"][1]["src"], "OPS/img/map.png")

    def test_long_part_in_even_pieces(self):
        path = os.path.join(self.dir, "long.epub")
        make_epub(path, long_part=epub.PART_BLOCKS * 2 + 10)
        parts = epub.chapters(epub.Book(path))[2:]
        self.assertEqual(len(parts), 3)
        self.assertTrue(all(len(p["blocks"]) <= epub.PART_BLOCKS for p in parts))
        self.assertEqual([bool(p["title"]) for p in parts], [True, False, False])
        self.assertEqual(parts[1]["cont"], "II")


class Limits(unittest.TestCase):
    """What a book's file may hold that no book should: a part nested thousands deep, a part or a cover that unpacks to
    more than MEMBER_LIMIT (a zip bomb). That part is left out, or the book has no cover: the rest reads."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=HOME)

    def rewrite(self, path, name, body):
        """The epub with one file's text replaced (zipfile can't replace a member in place)."""
        src = zipfile.ZipFile(path)
        members = [(i.filename, src.read(i)) for i in src.infolist()]
        src.close()
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for n, data in members:
                z.writestr(n, body if n == name else data)

    def test_deep_part_reads(self):
        path = os.path.join(self.dir, "deep.epub")
        make_epub(path)
        self.rewrite(path, "OPS/c2.xhtml", "<html><body><h2>II</h2>" + "<div>" * 30000 + "<p>Down here.</p>" +
                     "</div>" * 30000 + "</body></html>")
        parts = epub.chapters(epub.Book(path))
        self.assertEqual(parts[-1]["title"], "II")
        self.assertIn("Down here.", parts[-1]["blocks"][-1]["h"])

    def test_bomb_left_out(self):
        path = os.path.join(self.dir, "bomb.epub")
        make_epub(path)
        limits = epub.MEMBER_LIMIT, epub.TEXT_LIMIT
        epub.MEMBER_LIMIT = epub.TEXT_LIMIT = 64 * 1024
        try:
            self.rewrite(path, "OPS/c2.xhtml", "<html><body><p>" + "x" * (200 * 1024) + "</p></body></html>")
            self.rewrite(path, "OPS/img/cover.png", png(200, 300) + b"\0" * (200 * 1024))
            b = epub.Book(path)
            with self.assertRaises(epub.TooBig):
                b.text("OPS/c2.xhtml")
            self.assertEqual([p["title"] for p in epub.chapters(b)], ["Part One", "The River"])
            os.makedirs(LIBRARY, exist_ok=True)
            shutil.copy(path, os.path.join(LIBRARY, "bomb.epub"))
            entry = next(x for x in books.scan()["books"] if x["path"].endswith("bomb.epub"))
            self.assertNotIn("error", entry)                    # listed as a book, only without its cover
            self.assertIsNone(entry["cover"])
        finally:
            epub.MEMBER_LIMIT, epub.TEXT_LIMIT = limits
            with contextlib.suppress(OSError):
                os.remove(os.path.join(LIBRARY, "bomb.epub"))

    def test_text_has_a_lower_limit(self):
        # A part's text is parsed into a tree many times its size: one past TEXT_LIMIT, and the parts past the book's
        # BOOK_TEXT_LIMIT, are left out
        path = os.path.join(self.dir, "text.epub")
        make_epub(path)
        self.rewrite(path, "OPS/c1.xhtml", "<html><body><h1>The River</h1><p>" + "y" * 5000 + "</p></body></html>")
        limits = epub.TEXT_LIMIT, epub.BOOK_TEXT_LIMIT
        try:
            epub.TEXT_LIMIT = 4000
            self.assertEqual([p["title"] for p in epub.chapters(epub.Book(path))], ["Part One", "II"])
            b = epub.Book(path)
            size = lambda n: b.zip.getinfo("OPS/" + n).file_size
            epub.TEXT_LIMIT, epub.BOOK_TEXT_LIMIT = 10 ** 6, b.text_read + size("part.xhtml") + size("c1.xhtml")
            self.assertEqual([p["title"] for p in epub.chapters(epub.Book(path))], ["Part One", "The River"])
        finally:
            epub.TEXT_LIMIT, epub.BOOK_TEXT_LIMIT = limits

    def test_damaged_picture_left_out(self):
        # A picture whose bytes don't match the zip's CRC: the part opens without it
        os.makedirs(LIBRARY, exist_ok=True)
        path = os.path.join(LIBRARY, "damaged.epub")
        make_epub(path)
        data = bytearray(Path(path).read_bytes())
        at = data.find(png(400, 250)) + 60          # inside the map's pixels (stored, not compressed)
        data[at:at + 8] = b"\xff" * 8
        Path(path).write_bytes(bytes(data))
        try:
            bid = books.book_id(path)
            books.scan()
            part = books.chapter(bid, 1)
            self.assertEqual(part["title"], "The River")
            self.assertEqual([b["t"] for b in part["blocks"]], ["p", "p"])
        finally:
            os.remove(path)


class Pictures(unittest.TestCase):
    def test_every_picture_and_its_name(self):
        # A web page keeps 12 pictures; a book all of them, and a picture's escaped name is found in the zip
        path = os.path.join(LIBRARY, "plates.epub")
        os.makedirs(LIBRARY, exist_ok=True)
        make_epub(path, gallery=20)
        try:
            bid = books.book_id(path)
            books.scan()
            part = books.chapter(bid, 3)
            self.assertEqual(part["title"], "Plates")
            imgs = [b for b in part["blocks"] if b["t"] == "img"]
            self.assertEqual(len(imgs), 20)
            self.assertTrue(all(os.path.exists(b["path"]) for b in imgs))
        finally:
            os.remove(path)


class Library(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutil.rmtree(LIBRARY, ignore_errors=True)
        os.makedirs(os.path.join(LIBRARY, "Lehdet"))
        make_epub(os.path.join(LIBRARY, "winter.epub"))
        Path(LIBRARY, "broken.epub").write_bytes(b"not a zip")

    def test_scan(self):
        got = books.scan()
        self.assertEqual(got["dir"], LIBRARY)
        by = {os.path.basename(b["path"]): b for b in got["books"]}
        self.assertEqual(by["winter.epub"]["title"], "Winter")
        self.assertEqual(by["winter.epub"]["kind"], "book")
        self.assertEqual((by["winter.epub"]["cover"]["w"], by["winter.epub"]["cover"]["h"]), (200, 300))
        self.assertTrue(by["broken.epub"]["error"])                   # listed, with what went wrong

    def test_part_and_position(self):
        bid = books.book_id(os.path.join(LIBRARY, "winter.epub"))
        part = books.chapter(bid, 1)
        self.assertEqual((part["count"], part["title"]), (3, "The River"))
        img = next(b for b in part["blocks"] if b["t"] == "img")
        self.assertTrue(os.path.exists(img["path"]))
        self.assertEqual((img["iw"], img["ih"]), (400, 250))
        books.position(bid, {"part": 1, "b": 2, "start": 0}, 0.5)
        entry = next(b for b in books.scan()["books"] if b["id"] == bid)
        self.assertEqual((entry["pos"]["part"], entry["progress"]), (1, 0.5))

    def test_gone_book_forgotten(self):
        path = os.path.join(LIBRARY, "gone.epub")
        make_epub(path)
        bid = books.book_id(path)
        books.scan()
        self.assertTrue(os.path.isdir(books.cache_dir(bid)))
        os.remove(path)
        books.scan()
        self.assertFalse(os.path.exists(books.cache_dir(bid)))      # its cache goes with it

    def test_passing_failure_tried_again(self):
        # poppler missing when the library was read: not remembered as a broken file
        path = os.path.join(LIBRARY, "Lehdet", "later.pdf")
        Path(path).write_bytes(b"%PDF-1.4\n")
        real = books.pdf.info

        def missing(p):
            raise books.pdf.Error("pdfinfo is missing (poppler-utils)")
        books.pdf.info = missing
        try:
            first = next(b for b in books.scan()["books"] if b["path"] == path)
            self.assertIn("missing", first["error"])
            books.pdf.info = lambda p: {"pages": 12, "title": "", "author": "", "w": 595.0, "h": 842.0}
            books.pdf.render = lambda *a: None
            again = next(b for b in books.scan()["books"] if b["path"] == path)
            self.assertNotIn("error", again)
            self.assertEqual((again["kind"], again["pages"]), ("magazine", 12))
        finally:
            books.pdf.info = real
            books.pdf.render = real_render
            os.remove(path)

    def test_magazine_or_book(self):
        info = {"w": 595.0, "pages": 84}
        self.assertEqual(books._kind(os.path.join(LIBRARY, "Lehdet", "m.pdf"), LIBRARY, {"w": 400, "pages": 300}), "magazine")
        self.assertEqual(books._kind(os.path.join(LIBRARY, "m.pdf"), LIBRARY, info), "magazine")
        self.assertEqual(books._kind(os.path.join(LIBRARY, "m.pdf"), LIBRARY, {"w": 432, "pages": 320}), "book")
        self.assertEqual(books._kind(os.path.join(LIBRARY, "Kirjat", "m.pdf"), LIBRARY, info), "book")


@unittest.skipUnless(shutil.which("pdftoppm") and shutil.which("pdfinfo"), "needs poppler-utils")
class Pdf(unittest.TestCase):
    def test_pages_render(self):
        # A two-page PDF by hand: the smallest that poppler reads
        objs = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>",
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >>",
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >>"]
        out, offsets = io.BytesIO(), []
        out.write(b"%PDF-1.4\n")
        for i, o in enumerate(objs, 1):
            offsets.append(out.tell())
            out.write(b"%d 0 obj\n%s\nendobj\n" % (i, o.encode()))
        xref = out.tell()
        out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
        for off in offsets:
            out.write(b"%010d 00000 n \n" % off)
        out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref))
        path = os.path.join(LIBRARY, "issue-3.pdf")
        Path(path).write_bytes(out.getvalue())
        entry = next(b for b in books.scan()["books"] if b["path"] == path)
        self.assertEqual((entry["kind"], entry["pages"], entry["title"]), ("magazine", 2, "Issue 3"))
        got = books.pages(entry["id"], 410, [1, 2])
        self.assertEqual(got["height"], 500)                          # in steps of 100
        self.assertTrue(all(os.path.exists(p) for p in got["pages"].values()))
        # Another issue under the same name: its pages are drawn anew, not the old ones shown
        old = got["pages"]["1"]
        Path(path).write_bytes(out.getvalue() + b"\n")
        books.scan()
        self.assertFalse(os.path.exists(old))


if __name__ == "__main__":
    unittest.main()
