#!/usr/bin/env python3
"""Controllers' place over a crash, a restart and the user's close (shell.qml's AppPlace, #5906; kit/placeapp.py runs it):
the second device, a control picked on it and on the first. No service runs and no device is touched."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "config/quickshell/kit"))
import placeapp  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_home  # noqa: E402


class Controllers(placeapp.Case):
    name = "controllers"
    fields = """
            function read(): string {
                return JSON.stringify({ ready: place.live, device: win.device ? win.device.id : "", control: win.control ? win.control.id : "", picked: win.picked })
            }
            function go(): void { win.pick("pad5"); win.at = 1; win.pick(win.device.controls[4].id) }
            function shut(): void { win.closed() }"""

    def make(self):
        top = self.plugin("controllers")
        (top / "devices").symlink_to(ROOT / "plugins/controllers/devices")
        self.probe()
        home = self.root / "home"
        self.env["XDG_CONFIG_HOME"] = str(home / ".config")
        self.env["PATH"] = f"{home / '.local/bin'}:{self.env['PATH']}"
        fake_home.fill(home, {})
        fake_home.devices(home, self.env)

    def there(self, now):
        return now["device"] == "small" and now["picked"].get("launchkey-mk3") == "pad5" and now["picked"].get("small") == now["control"]

    def rest(self, now):
        return (now["device"], now["picked"], now["control"]) == ("small", {}, "knob1")

    def test_a_device_that_is_gone(self):
        self.went()
        self.restart()
        (self.root / "home/devices/small.json").unlink()
        self.start()
        now = self.still()
        self.assertEqual((now["device"], now["control"]), ("launchkey-mk3", "pad5"))

    def test_open_control_goes_over_it(self):
        """`controllers open CONTROL` as it starts the window"""
        self.went()
        self.restart()
        self.start()
        self.ipc("pick", "", "pad1", target="controllers")
        now = self.still()
        self.assertEqual((now["device"], now["control"]), ("launchkey-mk3", "pad1"))


if __name__ == "__main__":
    unittest.main()
