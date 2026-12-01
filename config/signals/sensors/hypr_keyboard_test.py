"""hypr_keyboard.py: keyboard.layout from activelayout, once per change, the main keyboard's at the start."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hypr_keyboard as K  # noqa: E402

FI = "Finnish (Macintosh, ajatusviivat)"
DEVICES = {"keyboards": [{"name": "apple-mtp-keyboard", "main": False, "active_keymap": FI},
                         {"name": "keyd-virtual-keyboard", "main": True, "active_keymap": FI}]}


class KeyboardTest(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.k = K.Keyboard(lambda t, d, k="event": self.sent.append((t, d, k)), lambda: DEVICES)

    def test_start_then_changes_once(self):
        self.k.start([], "", "", "")
        for kb in ("apple-mtp-keyboard", "keyd-virtual-keyboard"):
            self.k.line(f"activelayout>>{kb},{FI}")
        for kb in ("apple-mtp-keyboard", "keyd-virtual-keyboard"):
            self.k.line(f"activelayout>>{kb},English (US)")
        self.k.line("workspace>>2")
        self.assertEqual(self.sent, [("keyboard.layout", {"layout": FI}, "state"),
                                     ("keyboard.layout", {"layout": "English (US)"}, "state")])

    def test_no_hyprctl(self):
        k = K.Keyboard(self.sent.append, lambda: None)
        k.start([], "", "", "")
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
