#!/usr/bin/env python3
"""Tests for URF made here for a URF-only printer (urf.py, #4930): which printer needs it, its paper, resolution and
colour, the pages picked, and with Ghostscript the URF's header (its page count, the bug CUPS's filter has) and what
send.py gives lp (no -P, the .urf), the printer's answer stood in by fakecups.py's ipptool. And the size a Samsung C43x
can't read, a little over 512 KiB (urf_size.py, #5082)."""
import os
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fakecups  # noqa: E402
import send  # noqa: E402
import urf  # noqa: E402
import urf_size  # noqa: E402
from cups import CupsError  # noqa: E402
from fakecups import HP, HP_URI  # noqa: E402

# A Samsung C43x as it answered (#4928): URF and Samsung's own GDI, no PDF or PWG Raster
SAMSUNG = "Samsung_C43x_Series_SEC842519277286"
SAMSUNG_URI = "ipp://SEC842519277286.local:631/ipp/print"
SAMSUNG_IPP = [
    {"group-tag": "operation-attributes-tag", "attributes-charset": "utf-8"},
    {"group-tag": "printer-attributes-tag",
     "document-format-supported": ["application/octet-stream", "application/x-COLOR-GDI", "image/urf"],
     "urf-supported": "CP255,IFU0,IS1,MT1-4,OB10,PQ4,RS300,SRGB24,V1.4".split(","),
     "media-default": "iso_a4_210x297mm", "print-color-mode-default": "color"},
]
SAMSUNG_ATTRS = SAMSUNG_IPP[1]
# The driverless PPD CUPS made for it (lpadmin -m everywhere, trimmed) and a maker's driver PPD
SAMSUNG_PPD = """*PPD-Adobe: "4.3"
*cupsFilter2: "image/urf image/urf 100 -"
*cupsUrfSupported: "CP255,IFU0,IS1,MT1-4,OB10,PQ4,RS300,SRGB24,V1.4"
*DefaultPageSize: A4
*PageSize A4: "<</PageSize[595.275590551181 841.889763779528]>>setpagedevice"
*PageSize Letter: "<</PageSize[612 792]>>setpagedevice"
*DefaultColorModel: RGB
"""
DRIVER_PPD = """*PPD-Adobe: "4.3"
*cupsFilter2: "application/vnd.cups-raster application/vnd.samsung-qpdl 0 rastertospl"
*DefaultPageSize: Letter
*PageSize Letter/US Letter: "<</PageSize[612 792]>>setpagedevice"
*DefaultDuplex: DuplexNoTumble
"""
GS = shutil.which("gs") and os.path.exists(os.path.join(urf.FILTER_DIR, "texttopdf"))


def header(path):
    """(page count, bits per pixel, colour space, width, height, dpi) of a URF's first page."""
    with open(path, "rb") as f:
        d = f.read(44)
    assert d[:8] == b"UNIRAST\0", d[:8]
    return (struct.unpack(">I", d[8:12])[0], d[12], d[13], *struct.unpack(">III", d[24:36]))


def make_pdf(path, pages):
    os.system(f"gs -q -sDEVICE=pdfwrite -o '{path}' -c '1 1 {pages} {{ pop showpage }} for' >/dev/null 2>&1")


def page_header(width, height, pixel=3):
    return bytes([pixel * 8, 1, 1, 0]) + bytes(8) + struct.pack(">III", width, height, 300) + bytes(8)


def pixels(data):
    """A URF decoded: [(width, height, the page's bytes)], failing on one that isn't whole or has too much."""
    pages, p = [], 12
    while p < len(data):
        pixel = data[p] // 8
        width, height = struct.unpack(">II", data[p + 12:p + 20])
        p += 32
        page = b""
        while len(page) < width * height * pixel:
            times, p, line = data[p] + 1, p + 1, b""
            while len(line) < width * pixel:
                code, p = data[p], p + 1
                if code == 128:
                    line = line.ljust(width * pixel, b"\xff")
                elif code < 128:
                    line, p = line + data[p:p + pixel] * (code + 1), p + pixel
                else:
                    line, p = line + data[p:p + (257 - code) * pixel], p + (257 - code) * pixel
            assert len(line) == width * pixel, "a line too long"
            page += line * times
        assert len(page) == width * height * pixel, "a page too long"
        pages.append((width, height, page))
    return pages


class Size(unittest.TestCase):
    """A Samsung C43x fails on a URF a little over 512 KiB, whatever is on the page (#5082)."""
    KB = 1024

    def test_the_sizes_tried_on_the_printer(self):
        for printed in (69149, 512602, 709880, 736488, 1210304):
            self.assertEqual(urf_size.target(printed), printed)
        self.assertEqual(urf_size.target(533696), (512 + 156) * self.KB)  # the letter it failed on

    def test_no_size_stays_near_the_mark(self):
        for size in range(500 * self.KB, 1300 * self.KB, 777):
            got = urf_size.target(size)
            self.assertGreaterEqual(got, size)
            self.assertFalse(501 * self.KB < got < 668 * self.KB or 1013 * self.KB < got < 1180 * self.KB, (size, got))

    def stream(self, lines, width=300, pages=1):
        """pages of the same lines, [(times, packets)]"""
        page = page_header(width, sum(t for t, _ in lines)) + b"".join(bytes([t - 1]) + p for t, p in lines)
        return b"UNIRAST\0" + struct.pack(">I", pages) + page * pages

    W, K = b"\xff\xff\xff", b"\0\0\0"
    BLANK = (b"\x7f" + W) * 2 + b"\x2b" + W                                     # 300 white
    TEXT = b"\x63" + W + b"\x09" + K + b"\xfe" + W + K + b"\x01\x02\x03" + b"\x80"  # runs, 3 pixels as they are, the rest blank

    def test_the_same_pixels_in_more_bytes(self):
        data = self.stream([(256, self.BLANK), (1, self.TEXT), (3, self.TEXT), (44, self.BLANK)], pages=3)
        for more in (1, 13, 500, 5000, 20000, 60000):  # a line, all the repeats, shorter packets
            got = urf_size.grow(data, len(data) + more)
            self.assertGreaterEqual(len(got), len(data) + more)
            self.assertEqual(got[:12], data[:12])
            self.assertEqual(pixels(got), pixels(data))
        self.assertLess(len(urf_size.grow(data, len(data) + 500)), len(data) + 600)  # no more than it takes

    def test_a_page_without_repeated_lines(self):
        packet = bytes([129]) + bytes(range(128)) * 3  # 128 pixels as they are
        data = self.stream([(1, packet * 2 + bytes([213]) + bytes(132))] * 50)
        got = urf_size.grow(data, len(data) + 2000)
        self.assertGreaterEqual(len(got), len(data) + 2000)
        self.assertEqual(pixels(got), pixels(data))

    def test_a_file_of_521_kib_is_rewritten_and_others_left(self):
        with tempfile.TemporaryDirectory(prefix="urf-test-") as tmp:
            path = os.path.join(tmp, "a.urf")
            line = (b"\0" + self.W + b"\0" + self.K) * 150  # 1201 bytes with its repeat byte
            for lines, left in ((400, True), (444, False), (600, True)):
                data = self.stream([(1, line)] * lines + [(200, self.BLANK)] * 3)
                with open(path, "wb") as f:
                    f.write(data)
                urf_size.fit(path)
                with open(path, "rb") as f:
                    got = f.read()
                self.assertEqual(got == data, left, len(data))
                self.assertEqual(len(got), urf_size.target(len(got)))
                self.assertEqual(pixels(got), pixels(data))


class Pure(unittest.TestCase):
    def test_needed_only_without_pdf_or_pwg(self):
        self.assertTrue(urf.needed(SAMSUNG_ATTRS))
        self.assertFalse(urf.needed({"document-format-supported": ["image/urf", "application/pdf"]}))
        self.assertFalse(urf.needed({"document-format-supported": ["image/urf", "image/pwg-raster"]}))
        self.assertFalse(urf.needed({"document-format-supported": "application/pdf"}))
        self.assertFalse(urf.needed(None))  # the printer didn't answer: CUPS as before

    def test_page_size(self):
        self.assertEqual(urf.page_size("iso_a4_210x297mm"), (595.28, 841.89))
        self.assertEqual(urf.page_size("na_letter_8.5x11in"), (612, 792))
        self.assertEqual(urf.page_size(None), (595.28, 841.89))
        self.assertEqual(urf.page_size("custom"), (595.28, 841.89))

    def test_raster(self):
        self.assertEqual(urf.raster(SAMSUNG_ATTRS), (300, urf.SRGB))
        self.assertEqual(urf.raster({"urf-supported": ["RS300-600", "W8", "SRGB24"]}), (300, urf.SRGB))
        mono = {"urf-supported": ["RS600", "W8", "SRGB24"], "print-color-mode-default": "monochrome"}
        self.assertEqual(urf.raster(mono), (600, urf.SGRAY))
        self.assertEqual(urf.raster({"urf-supported": ["W8"]}), (urf.DEFAULT_DPI, urf.SGRAY))  # only gray
        # Monochrome by default but no W8: URF can't be gray for it
        self.assertEqual(urf.raster({"urf-supported": ["SRGB24"], "print-color-mode-default": "monochrome"})[1],
                         urf.SRGB)

    def test_picked(self):
        self.assertEqual(urf.picked(None, 3), [1, 2, 3])
        self.assertEqual(urf.picked("1-3,5,8-", 9), [1, 2, 3, 5, 8, 9])
        self.assertEqual(urf.picked("4,1,1,2-3", 5), [1, 2, 3, 4])  # in order, each once: gs's PageList
        self.assertEqual(urf.picked("2-9", 4), [2, 3, 4])
        self.assertEqual(urf.picked("7", 4), [])
        self.assertEqual(urf.picked("0-2", 4), [1, 2])  # no page 0 for gs's PageList

    def test_from_a_driverless_ppd(self):
        got = urf.from_ppd(SAMSUNG_PPD)
        self.assertTrue(urf.needed(got))
        self.assertEqual(urf.page_size(got["media-default"]), (595.28, 841.89))
        self.assertEqual(urf.raster(got), (300, urf.SRGB))
        self.assertEqual(got["sides-default"], "one-sided")

    def test_a_makers_driver_is_left_to_it(self):
        got = urf.from_ppd(DRIVER_PPD)
        self.assertFalse(urf.needed(got))
        self.assertEqual(urf.page_size(got["media-default"]), (612, 792))
        self.assertEqual(got["sides-default"], "two-sided-long-edge")

    def test_a_queue_with_a_ppd_isnt_asked_over_ipp(self):
        # The printer may be asleep: the local PPD decides, without ipptool's wait
        with mock.patch.object(urf, "queue_ppd", return_value=SAMSUNG_PPD), \
                mock.patch.object(urf.cups, "ipp") as ipp:
            self.assertTrue(urf.needed(urf.attributes(SAMSUNG)))
        ipp.assert_not_called()

    def test_a_dnssd_or_local_queue(self):
        dests = [{"name": "Q", "uri": "dnssd://P._ipp._tcp.local/?uuid=1"}]
        with mock.patch.object(urf, "queue_ppd", return_value=None), \
                mock.patch.object(urf.cups, "destinations", return_value=dests), \
                mock.patch.object(urf.cups, "ipp", return_value=SAMSUNG_IPP[1:]) as ipp:
            self.assertEqual(urf.attributes("Q"), SAMSUNG_ATTRS)
            self.assertEqual(ipp.call_args[0][0], "ipp://P._ipp._tcp.local/")  # ipptool refuses dnssd://
        with mock.patch.object(urf, "queue_ppd", return_value=None), \
                mock.patch.object(urf.cups, "destinations", return_value=[{"name": "Q", "uri": "usb://Samsung/C43x"}]):
            self.assertIsNone(urf.attributes("Q"))


@unittest.skipUnless(GS, "needs Ghostscript and cups-filters")
class Render(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="urf-test-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_page_count_in_the_header(self):
        pdf = os.path.join(self.tmp, "five.pdf")
        make_pdf(pdf, 5)
        out = urf.prepare(pdf, "application/pdf", self.tmp, SAMSUNG_ATTRS)
        # 5 pages, 24-bit sRGB (URF's 1), A4 at 300 dpi
        self.assertEqual(header(out), (5, 24, 1, 2480, 3508, 300))

    def test_pages_picked_are_counted(self):
        pdf = os.path.join(self.tmp, "five.pdf")
        make_pdf(pdf, 5)
        self.assertEqual(header(urf.prepare(pdf, "application/pdf", self.tmp, SAMSUNG_ATTRS, "2-3,5"))[0], 3)
        with self.assertRaisesRegex(CupsError, "Pages 7: the document has 5"):
            urf.prepare(pdf, "application/pdf", self.tmp, SAMSUNG_ATTRS, "7")

    def test_the_printers_default_sides_without_duplex(self):
        pdf = os.path.join(self.tmp, "two.pdf")
        make_pdf(pdf, 2)
        attrs = dict(SAMSUNG_ATTRS, **{"sides-default": "two-sided-long-edge"})
        with open(urf.prepare(pdf, "application/pdf", self.tmp, attrs), "rb") as f:
            self.assertEqual(f.read(15)[14], 3)  # the page header's duplex: long edge (1 is one-sided)

    def test_text_through_cups_filters(self):
        txt = os.path.join(self.tmp, "a (1).txt")  # ( ) in a name gs reads as a PostScript string
        with open(txt, "w") as f:
            f.write("hello\n")
        out = urf.prepare(txt, "text/plain", self.tmp, SAMSUNG_ATTRS)
        self.assertEqual(header(out)[0], 1)

    def test_a_render_is_kept_off_the_printers_mark(self):
        # A blank page is small: the mark is put just under it
        pdf = os.path.join(self.tmp, "one.pdf")
        make_pdf(pdf, 1)
        with open(urf.prepare(pdf, "application/pdf", self.tmp, SAMSUNG_ATTRS), "rb") as f:
            small = f.read()
        with mock.patch.multiple(urf_size, BUFFER=len(small) - 50, NEAR=10, MARGIN=3000):
            with open(urf.prepare(pdf, "application/pdf", self.tmp, SAMSUNG_ATTRS), "rb") as f:
                got = f.read()
        self.assertGreaterEqual(len(got), len(small) - 50 + 3000)
        self.assertEqual(pixels(got), pixels(small))

    def test_a_type_for_a_png_first(self):
        self.assertIsNone(urf.prepare("x.svg", "image/svg+xml", self.tmp, SAMSUNG_ATTRS))


class Send(unittest.TestCase):
    def setUp(self):
        self.fake = fakecups.Fake()
        self.fake.network((HP, HP_URI), (SAMSUNG, SAMSUNG_URI))
        self.fake.answer("ipptool", SAMSUNG_IPP, when=[SAMSUNG_URI, "format.test"])
        self.fake.answer("lp", f"request id is {SAMSUNG}-7 (1 file(s))\n")
        self.tmp = tempfile.mkdtemp(prefix="urf-test-")

    def tearDown(self):
        self.fake.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    @unittest.skipUnless(GS, "needs Ghostscript and cups-filters")
    def test_urf_only_printer_gets_a_urf_without_page_ranges(self):
        pdf = os.path.join(self.tmp, "Report.pdf")
        make_pdf(pdf, 5)
        with mock.patch.object(urf, "render", wraps=urf.render) as render:
            got = send.print_file(pdf, printer=SAMSUNG, copies=2, duplex="long", pages="2-4")
        self.assertEqual(got["job"], 7)
        self.assertEqual(render.call_args[0][3:], ("2-4", "long"))
        lp = self.fake.calls("lp")[0]
        self.assertEqual(lp[:8], ["-d", SAMSUNG, "-t", "Report.pdf", "-n", "2", "-o", "sides=two-sided-long-edge"])
        self.assertNotIn("-P", lp)  # the pages are rendered: the printer would pick again from the URF
        self.assertTrue(lp[-1].endswith("/print.urf"))

    def test_other_printer_as_before(self):
        pdf = os.path.join(self.tmp, "Report.pdf")
        with open(pdf, "w") as f:
            f.write("%PDF-1.4\n")
        self.fake.answer("lp", f"request id is {HP}-42 (1 file(s))\n")
        with mock.patch.object(urf, "prepare") as prepare:
            send.print_file(pdf, printer=HP, pages="1-2")
        prepare.assert_not_called()
        self.assertEqual(self.fake.calls("lp")[0][-4:], ["-P", "1-2", "--", pdf])

    @unittest.skipUnless(GS, "needs Ghostscript and cups-filters")
    def test_testpage(self):
        got = send.testpage(SAMSUNG)
        self.assertEqual(got, {"job": 7, "printer": SAMSUNG})
        self.assertTrue(self.fake.calls("lp")[0][-1].endswith("/print.urf"))


if __name__ == "__main__":
    unittest.main()
