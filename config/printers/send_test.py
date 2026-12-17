#!/usr/bin/env python3
"""Tests for printing and changing (send.py) and the command (cli.py) against fake lp, cancel, lpoptions and soffice
(fakecups.py): what lp is given, Office documents through LibreOffice, the default, cancelling, --json and errors."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import choose  # noqa: E402
import cli  # noqa: E402
import fakecups  # noqa: E402
import send  # noqa: E402
from cups import CupsError  # noqa: E402
from fakecups import BROTHER, BROTHER_URI, HP, HP_URI  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.fake = fakecups.Fake()
        self.fake.network((HP, HP_URI), (BROTHER, BROTHER_URI))
        self.fake.answer("lpstat", f"system default destination: {HP}\n", when=["-d"])
        self.fake.answer("lp", f"request id is {HP}-42 (1 file(s))\n")
        self.files = tempfile.mkdtemp(prefix="print-test-")

    def tearDown(self):
        self.fake.close()
        shutil.rmtree(self.files, ignore_errors=True)

    def file(self, name, text="hello\n"):
        path = os.path.join(self.files, name)
        with open(path, "w") as f:
            f.write(text)
        return path


class Print(Base):
    def test_pdf_to_the_default_with_options(self):
        pdf = self.file("Report 1.pdf", "%PDF-1.4\n")
        got = send.print_file(pdf, copies=2, duplex="long", pages="1-3, 5")
        self.assertEqual(got, {"job": 42, "printer": HP, "file": pdf, "converted": False})
        self.assertEqual(self.fake.calls("lp"), [["-d", HP, "-t", "Report 1.pdf", "-n", "2",
                                                  "-o", "sides=two-sided-long-edge", "-P", "1-3,5", "--", pdf]])

    def test_named_printer_by_its_mdns_name(self):
        send.print_file(self.file("a.txt"), printer="Brother HL-L2350DW", duplex="off")
        lp = self.fake.calls("lp")[0]
        self.assertEqual(lp[:2], ["-d", BROTHER])
        self.assertIn("sides=one-sided", lp)

    def test_no_default_says_what_to_do(self):
        self.fake.answer("lpstat", "no system default destination\n", when=["-d"])
        with self.assertRaisesRegex(CupsError, "No default printer: name one with --printer"):
            send.print_file(self.file("a.txt"))
        self.assertEqual(self.fake.calls("lp"), [])

    def test_office_through_libreoffice(self):
        self.fake.answer("soffice", touch=True)
        doc = self.file("Letter.docx", "PK")
        got = send.print_file(doc)
        self.assertTrue(got["converted"])
        soffice = self.fake.calls("soffice")[0]
        self.assertIn("--headless", soffice)
        self.assertTrue(soffice[0].startswith("-env:UserInstallation=file://"))  # a profile of its own
        lp = self.fake.calls("lp")[0]
        self.assertEqual(lp[3], "Letter.docx")  # the title is the document's, not the PDF's
        self.assertTrue(lp[-1].endswith("/Letter.pdf"))
        self.assertFalse(os.path.exists(os.path.dirname(lp[-1])))  # the PDF went with its folder

    def test_office_without_libreoffice(self):
        with mock.patch.object(send, "libreoffice", return_value=None):
            with self.assertRaisesRegex(CupsError, "needs LibreOffice"):
                send.print_file(self.file("Sheet.xlsx", "PK"))

    def test_conversion_that_fails(self):
        self.fake.answer("soffice", err="Error: source file could not be loaded\n", rc=1)
        with self.assertRaisesRegex(CupsError, "could not be loaded"):
            send.print_file(self.file("Broken.odt", "x"))
        self.assertEqual(self.fake.calls("lp"), [])

    def test_pictures_cups_has_no_filter_for_go_as_png(self):
        # GIF, BMP, WebP, HEIC, AVIF: cups-filters takes them to braille only (#4812)
        self.fake.answer("magick", touch="last")
        for name in ("Cat.gif", "Scan.bmp", "Photo.webp", "IMG_1.heic", "Pic.avif"):
            got = send.print_file(self.file(name, "x"))
            self.assertTrue(got["converted"], name)
            magick = self.fake.calls("magick")[-1]
            # Its coder named (not taken from the content), the first frame
            coder = {".heic": "heic", ".bmp": "bmp"}.get(os.path.splitext(name)[1], os.path.splitext(name)[1][1:])
            self.assertRegex(magick[0], f"^{coder}:.*/picture\\[0\\]$")
            lp = self.fake.calls("lp")[-1]
            self.assertEqual(lp[3], name)
            self.assertTrue(lp[-1].endswith("/print.png"))   # not the name: % in it is ImageMagick's escape

    def test_a_percent_in_the_name(self):
        self.fake.answer("magick", touch="last")
        self.assertTrue(send.print_file(self.file("Offer 10%d.gif", "x"))["converted"])
        self.assertEqual(self.fake.calls("lp")[-1][3], "Offer 10%d.gif")

    def test_pictures_cups_takes_go_as_they_are(self):
        for name in ("a.png", "b.jpg", "c.tiff", "d.svg", "e.pnm"):
            self.assertFalse(send.print_file(self.file(name, "x"))["converted"], name)
        self.assertEqual(self.fake.calls("magick"), [])

    def test_a_picture_imagemagick_cant_read(self):
        self.fake.answer("magick", err="magick: no decode delegate for this image format `HEIC'\n", rc=1)
        with self.assertRaisesRegex(CupsError, "Couldn't turn IMG_2.heic into a PNG.*no decode delegate"):
            send.print_file(self.file("IMG_2.heic", "x"))
        self.assertEqual(self.fake.calls("lp"), [])

    def test_heic_through_gdkpixbuf(self):
        # Fedora's ImageMagick has no HEIC: GdkPixbuf's glycin reads it (#5153). A HEIC made here (Files' heif_sample)
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../plugins/files/lib"))
        import heif_sample
        try:
            path = os.path.join(self.files, "IMG_3.heic")
            heif_sample.make(path)
        except Exception as e:
            self.skipTest(f"can't make a HEIC here: {e}")
        if not send.pixbuf_png(path, self.files, "heic"):
            self.skipTest("GdkPixbuf doesn't read HEIC here (glycin-loaders, libheif-ffmpeg)")
        got = send.print_file(path)
        self.assertTrue(got["converted"])
        self.assertEqual(self.fake.calls("magick"), [])
        self.assertTrue(self.fake.calls("lp")[-1][-1].endswith("/print.png"))

    def test_heic_whose_content_is_another_format_isnt_read_by_gdkpixbuf(self):
        path = self.file("IMG_4.heic", '<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"/>')
        self.assertIsNone(send.pixbuf_png(path, self.files, "heic"))

    def test_what_isnt_printed(self):
        for name, args, error in [
            ("a.zip", {}, "isn't something to print"),
            ("a.pdf", {"copies": 0}, "Copies"),
            ("a.pdf", {"pages": "first"}, "Pages"),
            ("a.pdf", {"duplex": "both"}, "Duplex"),
        ]:
            with self.subTest(name=name, args=args), self.assertRaisesRegex(CupsError, error):
                send.print_file(self.file(name, "PK"), **args)
        with self.assertRaisesRegex(CupsError, "No file"):
            send.print_file(os.path.join(self.files, "missing.pdf"))
        self.assertEqual(self.fake.calls("lp"), [])

    def test_lp_error(self):
        self.fake.answer("lp", rc=1, err="lp: The printer or class does not exist.\n")
        with self.assertRaisesRegex(CupsError, "does not exist"):
            send.print_file(self.file("a.txt"))

    def test_testpage(self):
        got = send.testpage("hp laserjet m209dw (545cde)")
        self.assertEqual(got, {"job": 42, "printer": HP})
        self.assertIn(self.fake.calls("lp")[0][-1], (send.TESTPAGE, send.TESTPAGE_PDF))


class Change(Base):
    def test_cancel_one_by_either_name(self):
        self.assertEqual(send.cancel(f"{HP}-12"), {"canceled": [12]})
        self.assertEqual(send.cancel("13"), {"canceled": [13]})
        self.assertEqual(self.fake.calls("cancel"), [["12"], ["13"]])
        with self.assertRaises(CupsError):
            send.cancel("latest")

    def test_cancel_all_of_one_printer(self):
        self.fake.answer("ipptool", [
            {"group-tag": "job-attributes-tag", "job-id": 5, "job-state": 3,
             "job-printer-uri": f"ipp://localhost/printers/{HP}"},
            {"group-tag": "job-attributes-tag", "job-id": 6, "job-state": 3,
             "job-printer-uri": f"ipp://localhost/printers/{BROTHER}"},
        ], when=["jobs.test"])
        self.assertEqual(send.cancel(everything=True, printer=HP), {"canceled": [5]})
        self.assertEqual(self.fake.calls("cancel"), [["-a", HP]])

    def test_cancel_all_with_nothing_waiting(self):
        self.fake.answer("ipptool", [], when=["jobs.test"])
        self.assertEqual(send.cancel(everything=True), {"canceled": []})
        self.assertEqual(self.fake.calls("cancel"), [])

    def test_set_default(self):
        with self.memory(ssid="Home") as path:
            self.assertEqual(send.set_default("brother hl-l2350dw"), {"default": BROTHER, "network": "Home"})
            self.assertEqual(self.fake.calls("lpoptions"), [["-d", BROTHER]])
            m = choose.load(path)
        # The Brother doesn't answer over IPP here: remembered by its mDNS name, without a UUID
        self.assertEqual(m["networks"]["Home"], {"uuid": None, "dnssd_name": "Brother HL-L2350DW", "name": BROTHER})

    def test_set_default_remembers_for_this_wifi_and_as_latest(self):
        with self.memory(ssid=None) as path:  # a cable: only the latest choice
            send.set_default(HP)
            m = choose.load(path)
        self.assertEqual(m["networks"], {})
        self.assertEqual(m["recent"][0]["uuid"], fakecups.HP_UUID)

    @contextlib.contextmanager
    def memory(self, ssid):
        """choose.py's memory in the test's folder, and network.ssid() saying ssid, never the desktop's."""
        state = os.path.join(self.files, "state")
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": state}), mock.patch("network.ssid", return_value=ssid):
            yield os.path.join(state, "nightdrive", "printers.json")


class Command(Base):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_list_json_either_side(self):
        for argv in (["--json"], ["list", "--json"], ["--json", "list"]):
            code, out, _ = self.run_cli(*argv)
            self.assertEqual(code, 0)
            self.assertEqual([p["name"] for p in json.loads(out)], [HP, BROTHER])

    def test_list_text(self):
        code, out, _ = self.run_cli()
        self.assertIn("* HP LaserJet M209dw (545CDE)  (idle · Toner low)", out)
        self.assertIn("Brother HL-L2350DW  (unreachable)", out)

    def test_error_json_and_exit(self):
        code, out, err = self.run_cli("print", self.file("a.pdf"), "--printer", "Canon", "--json")
        self.assertEqual(code, 1)
        self.assertIn("No printer 'Canon'", json.loads(out)["error"])
        self.assertIn("nightdrive printers: No printer", err)

    def test_print_a_name_that_isnt_utf8(self):
        """Files' Print (--wire, "%E4" the byte): the file prints as it is, CUPS gets UTF-8 names (IPP's must be), and
        --json is ASCII, as a UTF-8 stdout can't write the name's lone surrogate (#4895)"""
        raw = os.fsencode(self.files) + b"/k\xe4yr\xe4 100%.pdf"
        with open(raw, "wb") as f:
            f.write(b"%PDF-1.4\n")
        wired = self.files.replace("%", "%25") + "/k%E4yr%E4 100%25.pdf"
        code, out, _ = self.run_cli("--wire", "print", wired, "--json")
        self.assertEqual(code, 0)
        out.encode("ascii")
        self.assertEqual(os.fsencode(json.loads(out)["file"]), raw)
        lp = self.fake.calls("lp")[0]
        title = "k�yr� 100%.pdf"
        self.assertEqual(lp[3], title)
        self.assertEqual(os.path.basename(lp[-1]), title)       # the link lp named the document after
        self.assertFalse(os.path.exists(lp[-1]))                 # gone with its folder

    def test_print_duplex_without_value_is_long_edge(self):
        code, out, _ = self.run_cli("print", self.file("a.pdf"), "--duplex")
        self.assertEqual((code, out.strip()), (0, f"Job 42 on {HP}"))
        self.assertIn("sides=two-sided-long-edge", self.fake.calls("lp")[0])

    def test_default_read_and_cancel_needs_one(self):
        self.assertEqual(self.run_cli("default", "--json")[1].strip(), json.dumps({"default": HP}, indent=1))
        self.assertEqual(self.run_cli("cancel")[0], 1)


if __name__ == "__main__":
    unittest.main()
