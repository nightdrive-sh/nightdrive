#!/usr/bin/env python3
"""Awake while the printer on this computer prints (#4570), against the fake OctoPrint and a Keep Awake that only writes down what it is asked: `.github/ci/check.py --test plugins/forge/lib/awake_test.py`."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import awake  # noqa: E402
import fake_octoprint as fake  # noqa: E402
import library  # noqa: E402
import octoprint  # noqa: E402
import shapes  # noqa: E402
from printer import PrinterError  # noqa: E402

HOLD, RELEASE = ("hold", "forge", "Forge prints Pipe hook", "15"), ("release", "forge")


class Awake(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fake.JOB_SECONDS = 600
        srv = fake.serve(0, shapes.KEY)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.machine = fake.Handler.printer
        url = "http://127.0.0.1:%d" % srv.server_address[1]
        env = mock.patch.dict(os.environ, {"FORGE_LIBRARY": os.path.join(tmp.name, "Prints"), "FORGE_OCTOPRINT_URL": url,
                                           "FORGE_OCTOPRINT_KEY": shapes.KEY})
        env.start()
        self.addCleanup(env.stop)
        self.op = octoprint.OctoPrint(url, shapes.KEY)
        with library.new("Pipe hook") as self.p:
            pass
        self.gcode = self.p.path("plate.gcode")
        with open(self.gcode, "w", encoding="ascii") as f:
            f.write("G28\n")
        self.asked, self.works, self.now, self.here = [], True, 1000, True
        self.k = self.keeper()

    def keeper(self, **other):
        def keep(*args):
            self.asked.append(args)
            return self.works
        return awake.Keeper(**{"here": lambda url: self.here, "keep": keep, "wall": lambda: self.now, **other})

    def step(self):
        """The seconds to the next look, and what Keep Awake was asked."""
        self.asked = []
        return self.k.step(), self.asked

    def begin(self, name="pipe-hook.gcode"):
        self.op.start(self.gcode, name)

    def test_from_start_to_end(self):
        self.assertEqual(self.step(), (awake.POLL, [RELEASE]))      # one left by an earlier run
        self.assertEqual(self.step(), (awake.POLL, []))
        self.begin()
        self.assertEqual(self.step(), (awake.POLL, [HOLD]))
        self.assertEqual(self.step(), (awake.POLL, []))
        self.op.pause()
        self.now += awake.RENEW
        self.assertEqual(self.step(), (awake.POLL, [HOLD]))         # a pause keeps it too
        self.op.resume()
        self.machine.started -= 700
        self.assertEqual(self.step(), (awake.POLL, [RELEASE]))
        self.assertEqual(self.step(), (awake.POLL, []))

    def test_stopped_or_broken(self):
        for end in (self.op.stop, lambda: self.machine.breaks("Error: Thermal runaway")):
            self.begin()
            self.assertEqual(self.step()[1], [HOLD])
            end()
            self.assertEqual(self.step()[1], [RELEASE])

    def test_begun_on_octoprints_page(self):
        self.begin("Benchy v2.gcode")
        self.assertEqual(self.step()[1], [("hold", "forge", "Forge prints Benchy v2", "15")])

    def test_a_crash_takes_it_over(self):
        self.begin()
        self.step()
        self.k = self.keeper()
        self.assertEqual(self.step()[1], [HOLD])

    def test_no_answer_leaves_it_to_the_lease(self):
        self.begin()
        self.step()
        self.now += awake.RENEW
        with mock.patch.object(octoprint.OctoPrint, "look", side_effect=PrinterError("no answer")):
            self.assertEqual(self.step(), (awake.POLL, []))
        self.assertEqual(self.step(), (awake.POLL, [HOLD]))

    def test_keep_awake_fails(self):
        self.begin()
        self.works = False
        self.assertEqual(self.step()[1], [HOLD])
        self.assertEqual(self.step()[1], [HOLD])                    # tried again
        self.works = True
        self.step()
        self.assertEqual(self.step()[1], [])

    def test_the_printer_on_another_computer(self):
        self.begin()
        self.here, asked = False, mock.Mock()
        self.k = self.keeper(driver=asked)
        self.assertEqual(self.step(), (awake.IDLE, [RELEASE]))
        self.assertEqual(self.step(), (awake.IDLE, []))
        asked.assert_not_called()

    def test_which_address_is_here(self):
        for url, here in (("http://127.0.0.1:5000", True), ("http://localhost:5000", True), ("http://192.0.2.1:5000", False),
                          ("http://", False), ("http://[", False)):
            self.assertEqual(awake.is_here(url), here, url)

    def test_the_command_is_there(self):
        self.assertTrue(os.access(awake.KEEP_AWAKE, os.X_OK))


if __name__ == "__main__":
    unittest.main()
