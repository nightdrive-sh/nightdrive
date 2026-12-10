#!/usr/bin/env python3
"""Tests for URF made here for a URF-only printer (urf.py, #4930): which printer needs it, its paper, resolution and
colour, the pages picked, and with Ghostscript the URF's header (its page count, the bug CUPS's filter has) and what
send.py gives lp (no -P, the .urf), the printer's answer stood in by fakecups.py's ipptool."""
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
GS = shutil.which("gs") and os.path.exists(os.path.join(urf.FILTER_DIR, "texttopdf"))


def header(path):
    """(page count, bits per pixel, colour space, width, height, dpi) of a URF's first page."""
    with open(path, "rb") as f:
        d = f.read(44)
    assert d[:8] == b"UNIRAST\0", d[:8]
    return (struct.unpack(">I", d[8:12])[0], d[12], d[13], *struct.unpack(">III", d[24:36]))


def make_pdf(path, pages):
    os.system(f"gs -q -sDEVICE=pdfwrite -o '{path}' -c '1 1 {pages} {{ pop showpage }} for' >/dev/null 2>&1")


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

    def test_a_dnssd_or_local_queue(self):
        dests = [{"name": "Q", "uri": "dnssd://P._ipp._tcp.local/?uuid=1"}]
        with mock.patch.object(urf.cups, "destinations", return_value=dests), \
                mock.patch.object(urf.cups, "ipp", return_value=SAMSUNG_IPP[1:]) as ipp:
            self.assertEqual(urf.attributes("Q"), SAMSUNG_ATTRS)
            self.assertEqual(ipp.call_args[0][0], "ipp://P._ipp._tcp.local/")  # ipptool refuses dnssd://
        with mock.patch.object(urf.cups, "destinations", return_value=[{"name": "Q", "uri": "usb://Samsung/C43x"}]):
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

    def test_text_through_cups_filters(self):
        txt = os.path.join(self.tmp, "a (1).txt")  # ( ) in a name gs reads as a PostScript string
        with open(txt, "w") as f:
            f.write("hello\n")
        out = urf.prepare(txt, "text/plain", self.tmp, SAMSUNG_ATTRS)
        self.assertEqual(header(out)[0], 1)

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
