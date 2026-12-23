#!/usr/bin/env python3
"""A quit key's abort in a test window leaves no core and is no failure, any other crash fails the test (#5845): with
no core left, nothing else would tell of it."""
import signal
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import appkeys  # noqa: E402

EXAMPLE = "config/quickshell/kit-example"


@unittest.skipUnless(appkeys.available(), "no Quickshell")
class Crash(unittest.TestCase):
    def test_quit(self):
        with appkeys.App(EXAMPLE) as app:
            limits = Path("/proc", str(app.proc.pid), "limits").read_text()
            self.assertRegex(limits, r"Max core file size +1 +1 ")
            self.assertEqual(app.press("ctrl+q"), {})
            self.assertFalse(app.running())

    def test_ended_by_the_test(self):
        with appkeys.App(EXAMPLE) as app:
            self.assertTrue(app.state())

    def test_crash(self):
        for sig in (signal.SIGSEGV, signal.SIGABRT):
            with self.subTest(sig=sig.name):
                app = appkeys.App(EXAMPLE)
                app.proc.send_signal(sig)
                app.proc.wait(20)
                with self.assertRaisesRegex(AssertionError, "crashed \\(%s\\)" % sig.name):
                    app.close()
                self.assertFalse(Path(app.root).exists(), "its home is removed all the same")
                app.close()                         # again, as a test's cleanup may: told once


if __name__ == "__main__":
    unittest.main()
