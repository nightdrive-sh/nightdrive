"""What the window reads from the command (window.py): the drawings with each control's action, and Home Assistant's things."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import layouts  # noqa: E402
import levels  # noqa: E402
import mapping  # noqa: E402
import window  # noqa: E402


class WindowTest(unittest.TestCase):
    def setUp(self):
        self.device = layouts.load()[0]
        if os.path.exists(mapping.ndsettings.path(mapping.AREA)):
            os.remove(mapping.ndsettings.path(mapping.AREA))

    def control(self, cid):
        return next(c for c in window.devices()["devices"][0]["controls"] if c["id"] == cid)

    def test_a_control_says_what_it_does_and_came_with(self):
        self.assertEqual({k: self.control("knob1")[k] for k in ("action", "start", "own", "signal")},
                         {"action": "volume.system", "start": "volume.system", "own": False, "signal": "launchkey.knob.1"})
        mapping.put(self.device, "knob1", "")
        self.assertEqual((self.control("knob1")["action"], self.control("knob1")["own"]), ("", True))
        mapping.put(self.device, "knob1", None)
        self.assertFalse(self.control("knob1")["own"])

    def test_everything_is_on_the_drawing(self):
        d = window.devices()["devices"][0]
        for part in d["controls"] + d["drawn"]:
            self.assertTrue(part["x"] >= 0 and part["y"] >= 0 and part["x"] + part["w"] <= d["w"] and part["y"] + part["h"] <= d["h"], part)

    def test_every_action_has_an_icon_the_apps_have(self):
        with open(os.path.join(layouts.DEVICES, "../../../config/quickshell/Icons.qml"), encoding="utf-8") as f:
            icons = f.read()
        for a in window.devices()["actions"]:
            self.assertIn(f'"{a["icon"]}":', icons)

    def ask(self, script, configured=True):
        with tempfile.TemporaryDirectory() as d:
            config, command = os.path.join(d, "config"), os.path.join(d, "home-assistant")
            if configured:
                open(config, "w").close()
            with open(command, "w") as f:
                f.write("#!/bin/sh\n" + script)
            os.chmod(command, 0o755)
            with mock.patch.object(window, "CONFIG", config), mock.patch.object(levels.Light, "command", command):
                return window.things()

    def test_home_assistants_things_an_action_can_have(self):
        states = [{"id": "lock.front", "domain": "lock", "name": "Front door"},
                  {"id": "light.b", "domain": "light", "name": "b lamp", "on": True, "dimmable": True, "bright": 0.456, "area": "Study"},
                  {"id": "switch.a", "domain": "switch", "name": "A plug"}, {"id": "scene.z", "domain": "scene", "name": "Z", "fav": True}]
        got = self.ask("cat <<'EOF'\n%s\nEOF\n" % json.dumps(states))
        self.assertEqual(got["home"], "")
        self.assertEqual([t["id"] for t in got["things"]], ["scene.z", "switch.a", "light.b"], "pinned first, no locks")
        self.assertEqual((got["things"][2]["bright"], got["things"][2]["dim"], got["things"][2]["area"]), (46, True, "Study"))

    def test_why_there_are_none(self):
        self.assertEqual(self.ask("", configured=False), {"home": "none", "things": []})
        self.assertEqual(self.ask("echo 'home-assistant: not reached' >&2; exit 1"), {"home": "not reached", "things": []})
        self.assertEqual(self.ask("echo oops")["things"], [])


if __name__ == "__main__":
    unittest.main()
