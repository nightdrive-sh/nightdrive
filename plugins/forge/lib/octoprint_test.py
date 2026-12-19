#!/usr/bin/env python3
"""The printer over OctoPrint's API, against the fake one (fake_octoprint.py): states, connecting before a print, and a key that goes nowhere else (#4468): `.github/ci/check.py --test plugins/forge/lib/octoprint_test.py`."""
import http.server
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_octoprint as fake  # noqa: E402
import octoprint  # noqa: E402
import printer  # noqa: E402
from printer import PrinterError  # noqa: E402

KEY = "test-key-not-real"
PICTURE = b"\xff\xd8 a jpeg"


class OctoPrint(unittest.TestCase):
    def setUp(self):
        fake.JOB_SECONDS = 60
        srv = fake.serve(0, KEY, PICTURE)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.url = "http://127.0.0.1:%d" % srv.server_address[1]
        self.op, self.machine = octoprint.OctoPrint(self.url, KEY), fake.Handler.printer
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.gcode = os.path.join(self.tmp.name, "plate.gcode")
        with open(self.gcode, "wb") as f:
            f.write(b"G28\r\n; --x\n")

    def test_a_print(self):
        self.op.start(self.gcode, "hook.gcode")
        self.assertEqual(self.machine.files, {"hook.gcode": b"G28\r\n; --x\n"})
        self.machine.started -= 15
        s = self.op.status()
        self.assertEqual((s["state"], s["busy"], s["file"], s["elapsed"]), ("printing", True, "hook.gcode", 15))
        self.assertAlmostEqual(s["progress"], 25, 0)
        self.assertIn(s["left"], (44, 45))
        self.assertEqual((s["nozzle"], s["bed"]), ({"actual": 210, "target": 210}, {"actual": 60, "target": 60}))
        self.op.pause()
        self.assertEqual(self.op.status()["state"], "paused")
        self.op.resume()
        self.assertEqual(self.op.status()["state"], "printing")
        with self.assertRaisesRegex(PrinterError, "busy with hook.gcode"):
            self.op.start(self.gcode, "other.gcode")
        self.op.stop()
        s = self.op.status()
        self.assertEqual((s["state"], s["busy"], s["done"], s["file"]), ("idle", False, False, None))

    def test_done(self):
        self.op.start(self.gcode, "hook.gcode")
        self.machine.started -= 100
        s = self.op.status()
        self.assertEqual((s["state"], s["busy"], s["done"], s["file"], s["progress"]), ("idle", False, True, "hook.gcode", 100))

    def test_nothing_to_stop(self):
        for command in (self.op.pause, self.op.resume, self.op.stop):
            with self.assertRaisesRegex(PrinterError, "^nothing is"):
                command()

    def test_a_printer_switched_on_later_is_connected_first(self):
        self.machine.state = "Offline"
        s = self.op.status()
        self.assertEqual((s["state"], s["nozzle"]), ("off", None))
        self.op.start(self.gcode, "hook.gcode")
        self.assertEqual(self.op.status()["state"], "printing")

    def test_a_printer_that_is_off_is_told_and_nothing_sent(self):
        self.machine.state, self.machine.powered = "Offline", False
        with mock.patch.object(octoprint, "CONNECT", 0.6), self.assertRaisesRegex(PrinterError, "switched on"):
            self.op.start(self.gcode, "hook.gcode")
        self.assertEqual(self.machine.files, {})

    def test_a_wrong_key_is_told_and_not_echoed(self):
        op = octoprint.OctoPrint(self.url, "wrong-secret")
        s = op.status()
        self.assertEqual(s["state"], "error")
        self.assertNotIn("wrong-secret", s["message"])
        with self.assertRaisesRegex(PrinterError, "API key"):
            op.start(self.gcode, "hook.gcode")

    def test_octoprints_words_for_a_state(self):
        for text, state in (("Printing from SD", "printing"), ("Cancelling", "printing"), ("Pausing", "paused"),
                            ("Operational", "idle"), ("Offline", "off"), ("Opening serial connection", "off"),
                            ("Offline after error", "error"), ("Error: Thermal runaway", "error"), ("", "off")):
            self.assertEqual(octoprint.OctoPrint.read_job({}, text)["state"], state, text)

    def test_camera(self):
        self.assertEqual(self.op.camera(), PICTURE)
        fake.Handler.snapshot = None
        with self.assertRaisesRegex(PrinterError, "no camera"):
            self.op.camera()

    def test_the_servers_own_camera_address_is_read_through_the_server(self):
        op = octoprint.OctoPrint("http://printer.example", KEY)
        proxied = "http://printer.example/webcam/?action=snapshot"
        for said, urls in (("http://127.0.0.1:8080/?action=snapshot", [proxied, "http://printer.example:8080/?action=snapshot"]),
                           ("http://localhost/webcam/?action=snapshot", [proxied]),
                           ("/cam/still", ["http://printer.example/cam/still"]), ("http://cam.example/a.jpg", ["http://cam.example/a.jpg"])):
            with mock.patch.object(op, "call", return_value={"webcam": {"snapshotUrl": said}}):
                self.assertEqual(op.camera_urls(), urls, said)

    def test_a_plain_octoprint_without_octopis_proxy_has_its_camera_on_its_own_port(self):
        """pip/venv OctoPrint has no /webcam/: the snapshot's port on the server's host answers instead (#5489)."""
        op = octoprint.OctoPrint("http://printer.example:5000", KEY)
        asked = []

        def opener(url, timeout):
            asked.append(url)
            if url == "http://printer.example:8080/?action=snapshot":
                return mock.MagicMock(**{"__enter__.return_value.read.return_value": PICTURE})
            raise OSError("HTTP Error 404")

        with mock.patch.object(op, "call", return_value={"webcam": {"snapshotUrl": "http://127.0.0.1:8080/?action=snapshot"}}), \
                mock.patch.object(octoprint.OPENER, "open", side_effect=opener):
            self.assertEqual(op.camera(), PICTURE)
            self.assertEqual(asked, ["http://printer.example:5000/webcam/?action=snapshot", "http://printer.example:8080/?action=snapshot"])
            asked.clear()
            with mock.patch.object(op, "camera_urls", return_value=["http://printer.example:5000/webcam/?action=snapshot"]), \
                    self.assertRaisesRegex(PrinterError, "doesn't answer"):
                op.camera()


class Status(unittest.TestCase):
    """printer.status: for the top bar, so quick and without an error whatever the network does."""

    def ask(self, url):
        with mock.patch.dict(os.environ, {"FORGE_OCTOPRINT_URL": url, "FORGE_OCTOPRINT_KEY": KEY}):
            start = time.monotonic()
            s = printer.status()
            self.assertLess(time.monotonic() - start, printer.DEADLINE + 1)
            return s

    def server(self, handler):
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return "http://127.0.0.1:%d" % srv.server_address[1]

    def test_no_printer_set(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
            self.assertEqual(printer.status()["state"], "unset")

    def test_a_server_that_is_off(self):
        self.assertEqual(self.ask("http://127.0.0.1:9"), printer.STATUS)

    def test_a_name_lookup_that_hangs(self):
        gate = threading.Event()
        self.addCleanup(gate.set)
        with mock.patch.object(octoprint.OctoPrint, "status", lambda self: gate.wait(20) and {}), \
                mock.patch.object(printer, "DEADLINE", 0.3):
            self.assertEqual(self.ask("http://x.example"), printer.STATUS)

    def test_something_else_at_the_address(self):
        class Page(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"<html>")
        self.assertEqual(self.ask(self.server(Page))["state"], "error")

    def test_a_redirect_doesnt_get_the_key(self):
        seen = []

        class Other(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                seen.append(self.path)
                self.send_response(200)
                self.end_headers()
        other = self.server(Other)

        class Moved(Other):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", other + "/stolen")
                self.end_headers()
        self.assertEqual(self.ask(self.server(Moved))["state"], "error")
        self.assertEqual(seen, [])


if __name__ == "__main__":
    unittest.main()
