"""Every window of Nightdrive's apps has an AppTestKeys (#4266).

Without one, `nightdrive testwin keys` has to give the window Hyprland's focus for its keys, and the window the user is
in blinks inactive each time a session types into its test window (kit/AppTestKeys.qml)."""
# verify-scans: plugins/*/app/*.qml config/welcome/*.qml config/displays/*.qml config/claude-access/*.qml config/settings/*.qml
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
# The apps' QML: each plugin's app/ and the core's own windows built on the kit (not the bar's shell or the greeter)
DIRS = [*sorted(ROOT.glob("plugins/*/app")), ROOT / "config/welcome", ROOT / "config/displays",
        ROOT / "config/claude-access", ROOT / "config/settings"]
WINDOW = re.compile(r"^\s*FloatingWindow\s*\{", re.M)
KEYS = re.compile(r"^\s*AppTestKeys\s*\{", re.M)


class TestKeysEverywhere(unittest.TestCase):
    def test_each_window(self):
        seen = 0
        for d in DIRS:
            for f in sorted(d.glob("*.qml")):
                if f.is_symlink():   # a shared component linked in (Icons.qml, Spin.qml)
                    continue
                text = f.read_text()
                windows = len(WINDOW.findall(text))
                seen += windows
                self.assertEqual(len(KEYS.findall(text)), windows,
                                 f"{f.relative_to(ROOT)}: each FloatingWindow needs an AppTestKeys {{}}")
        self.assertGreater(seen, 15, "no app windows found: has the layout changed?")


if __name__ == "__main__":
    unittest.main()
