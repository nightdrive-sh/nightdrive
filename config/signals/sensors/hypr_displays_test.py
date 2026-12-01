"""hypr_displays.py: displays plugged in and out, from socket2's lines."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hypr_displays  # noqa: E402


class DisplaysTest(unittest.TestCase):
    def setUp(self):
        self.t = 100.0
        self.sent = []
        self.d = hypr_displays.Displays(lambda t, d, k="event": self.sent.append((t, d)), now=lambda: self.t)
        self.d.start([], "", "1", "eDP-1")

    def test_added_at_once_with_its_model(self):
        self.d.line("monitoradded>>DP-1")
        self.d.line("monitoraddedv2>>2,DP-1,Dell Inc. DELL U2723QE, ABC")
        self.assertEqual(self.sent, [("display.added", {"name": "DP-1", "description": "Dell Inc. DELL U2723QE, ABC"})])

    def test_removed_after_it_settles(self):
        self.d.line("monitorremovedv2>>2,DP-1,Dell")
        self.d.tick()
        self.assertEqual(self.sent, [])
        self.assertEqual(self.d.due(), 100.0 + hypr_displays.SETTLE_S)
        self.t += hypr_displays.SETTLE_S
        self.d.tick()
        self.assertEqual(self.sent, [("display.removed", {"name": "DP-1", "description": "Dell"})])
        self.assertIsNone(self.d.due())

    def test_a_flicker_sends_nothing(self):
        self.d.line("monitorremovedv2>>2,DP-1,Dell")
        self.t += 1
        self.d.line("monitoraddedv2>>3,DP-1,Dell")
        self.t += 5
        self.d.tick()
        self.assertEqual(self.sent, [])

    def test_other_lines_and_garbage(self):
        for raw in ("openwindow>>a,1,kitty,x", "monitoraddedv2>>", "nonsense", "monitorremoved>>DP-1"):
            self.d.line(raw)
        self.d.tick()
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
