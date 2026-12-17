"""dev_modes.py: ppd's profile as the gamemode and lowpower states, each only when it changes (#3759)."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dev_modes  # noqa: E402


class Modes(unittest.TestCase):
    def setUp(self):
        self.out = []
        self.m = dev_modes.Modes(lambda t, d, k: self.out.append((t, d["on"], k)))

    def test_start_tells_both(self):
        self.m.profile("balanced")
        self.assertEqual(self.out, [("gamemode", False, "state"), ("lowpower", False, "state")])

    def test_only_changes(self):
        self.m.profile("balanced")
        self.out.clear()
        self.m.profile("balanced")
        self.assertEqual(self.out, [])
        self.m.profile("performance")
        self.assertEqual(self.out, [("gamemode", True, "state")])
        self.out.clear()
        # Straight from one mode to the other: one goes off, the other on, gamemode first
        self.m.profile("power-saver")
        self.assertEqual(self.out, [("gamemode", False, "state"), ("lowpower", True, "state")])

    def test_unknown_profile_is_neither(self):
        self.m.profile("power-saver")
        self.out.clear()
        self.m.profile("unknown")
        self.assertEqual(self.out, [("lowpower", False, "state")])


if __name__ == "__main__":
    unittest.main()
