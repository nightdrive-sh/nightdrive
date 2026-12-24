#!/usr/bin/env python3
"""BatteryWatch.qml's warnings with a charger that is too weak (#5864): UPower says Charging, as a Mac may, and the
10 % and 5 % warnings come all the same, with the open windows kept.

The file itself runs in Quickshell (offscreen) with a made-up UPower and Notifs, in a throwaway home whose scripts only
write down how they were called."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

UPOWER = """pragma Singleton
import QtQuick
QtObject {
    property bool onBattery: false
    property QtObject displayDevice: QtObject {
        property bool ready: true
        property bool isLaptopBattery: true
        property real percentage: 0.12
        property int state: 1
        property real timeToEmpty: 0
    }
}
"""
STATE = "import QtQuick\nQtObject { enum State { Unknown, Charging, Discharging } }\n"
NOTIFS = """pragma Singleton
import QtQuick
QtObject { property var history: []; property bool dnd: true; property bool locked: false }
"""
# Each step (percent, UPower's state, on battery) after the one before has had time to be asked about and told
SHELL = """
import QtQuick
import Quickshell
import "upower"
ShellRoot {
    BatteryWatch { askMs: 100 }
    Timer {
        property var steps: %s
        running: true; interval: 700; repeat: true
        onTriggered: {
            if (!steps.length) return Qt.quit()
            const [pct, state, onBattery] = steps.shift()
            UPower.displayDevice.state = state
            UPower.onBattery = onBattery
            UPower.displayDevice.percentage = pct / 100
        }
    }
}
"""
LOG = '#!/bin/bash\necho "${0##*/} $*" >> "$HOME/log"\n'
CHARGING, DISCHARGING = 1, 2


def run(steps, weak):
    """The calls made: low-power offer (10 %), gdbus (5 %), reopen session save."""
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        conf, scripts, bar, bin_ = home / "qs", home / ".config/hypr/scripts", home / ".config/topbar/scripts", home / "bin"
        for d in (conf / "upower", scripts, bar, bin_):
            d.mkdir(parents=True)
        source = (HERE / "BatteryWatch.qml").read_text()
        assert "import Quickshell.Services.UPower" in source
        (conf / "BatteryWatch.qml").write_text(source.replace("import Quickshell.Services.UPower", 'import "upower"'))
        (conf / "Notifs.qml").write_text(NOTIFS)
        (conf / "qmldir").write_text("singleton Notifs 1.0 Notifs.qml\nBatteryWatch 1.0 BatteryWatch.qml\n")
        (conf / "upower/UPower.qml").write_text(UPOWER)
        (conf / "upower/UPowerDeviceState.qml").write_text(STATE)
        (conf / "upower/qmldir").write_text("singleton UPower 1.0 UPower.qml\n"
                                            "UPowerDeviceState 1.0 UPowerDeviceState.qml\n")
        (conf / "shell.qml").write_text(SHELL % str([[p, s, b] for p, s, b in steps]).replace("True", "true")
                                        .replace("False", "false"))
        fakes = {bin_ / "gdbus": LOG, bar / "charger.py": f"#!/bin/bash\nexit {0 if weak else 1}\n"}
        fakes.update({scripts / n: LOG for n in ("low-power", "reopen", "sounds", "signals")})
        for path, text in fakes.items():
            path.write_text(text)
            path.chmod(0o755)
        env = dict(os.environ, HOME=tmp, PATH=f"{bin_}:{os.environ['PATH']}", QT_QPA_PLATFORM="offscreen", NO_COLOR="1")
        done = subprocess.run(["qs", "-p", str(conf / "shell.qml")], env=env, capture_output=True, text=True, timeout=30)
        output = done.stdout + done.stderr
        if "Configuration Loaded" not in output or "Error" in output:
            raise AssertionError("BatteryWatch.qml didn't run:\n" + output)
        log = home / "log"
        lines = log.read_text().splitlines() if log.exists() else []
        return [x for x in lines if x.startswith(("low-power offer", "gdbus", "reopen"))]


@unittest.skipUnless(shutil.which("qs"), "needs Quickshell (qs)")
class BatteryWatch(unittest.TestCase):
    def test_weak_charger_warns_though_charging(self):
        calls = run([(11, CHARGING, False), (10, CHARGING, False), (9, CHARGING, False), (5, CHARGING, False)], True)
        offers = [c for c in calls if c.startswith("low-power")]
        last = [c for c in calls if c.startswith("gdbus")]
        self.assertEqual((len(offers), len(last)), (1, 1), calls)
        self.assertIn("10 % left. The charger is too weak", offers[0])
        self.assertIn("5 % left. The charger is too weak", last[0])
        self.assertIn("reopen session save", calls)

    def test_good_charger_is_quiet(self):
        self.assertEqual(run([(10, CHARGING, False), (5, CHARGING, False)], False), [])

    def test_on_battery_as_before(self):
        # weak is what the script would say, but nothing is plugged in: it isn't asked
        calls = run([(10, DISCHARGING, True), (5, DISCHARGING, True)], True)
        self.assertIn("10 % left. Time to plug in the charger.", calls[0])
        self.assertTrue(any("Plug in the charger now." in c for c in calls), calls)


if __name__ == "__main__":
    unittest.main()
