#!/usr/bin/env python3
"""BluetoothDevices.js (#4763), the list the Bluetooth menu and launcher level share: parse's fields and order (a name
with "|", a device with no RSSI, near once seen), isHidden, needsRepair, and LIST_SCRIPT run against a stand-in
bluetoothctl, where a device whose driver has only steps shows Low or Critical, never BlueZ's percentage.

The library is QML's JavaScript with no QML in it, so node runs it.

    .github/ci/check.py --test config/quickshell/bluetooth_devices_test.py
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent / "BluetoothDevices.js"
NODE = shutil.which("node")

# The library's functions and vars, from its text without .pragma (a QML-only line)
LOAD = """
const fs = require("fs")
const src = fs.readFileSync(process.argv[1], "utf8").replace(/^\\.pragma library$/m, "")
const B = new Function(src + "; return { parse, isHidden, needsRepair, batteryText, iconFor, LIST_SCRIPT, NEAR_RSSI }")()
const input = JSON.parse(fs.readFileSync(0, "utf8"))
"""


def node(body, data=None):
    p = subprocess.run([NODE, "-e", LOAD + body, str(LIB)], input=json.dumps(data), capture_output=True, text=True,
                       timeout=30)
    if p.returncode != 0:
        raise AssertionError(p.stderr)
    return json.loads(p.stdout)


@unittest.skipUnless(NODE, "needs node to run the library")
class Parse(unittest.TestCase):
    def parse(self, lines, seen=None):
        return node("const seen = input.seen; const out = B.parse(input.text, seen)\n"
                    "console.log(JSON.stringify({ out, seen }))", {"text": "\n".join(lines), "seen": seen or {}})

    def test_fields(self):
        got = self.parse(["AA:01|1|1|1|80|1|-50|input-mouse|MX Master"])["out"]
        self.assertEqual(got, [{"mac": "AA:01", "connected": True, "paired": True, "bonded": True, "battery": "80",
                                "named": True, "near": True, "icon": "input-mouse", "name": "MX Master"}])

    def test_a_name_with_a_bar_and_no_rssi(self):
        got = self.parse(["AA:02|0|0|0||1||phone|Jo's | phone", "", "too|short"])
        self.assertEqual(len(got["out"]), 1, "an empty or short line is no device")
        d = got["out"][0]
        self.assertEqual(d["name"], "Jo's | phone")
        self.assertFalse(d["near"], "no RSSI is not near")
        self.assertEqual(d["icon"], "phone")
        self.assertEqual(got["seen"], {})

    def test_order_and_near_once_seen(self):
        lines = ["AA:10|0|0|0||1|-90||Zeta far", "AA:11|0|0|0||1|-40||Yonder near",
                 "AA:12|0|1|1||1|||Paired", "AA:13|1|1|1||1|||Connected", "AA:14|0|0|0||1|||Alpha seen before"]
        got = self.parse(lines, {"AA:14": True})
        self.assertEqual([d["name"] for d in got["out"]],
                         ["Connected", "Paired", "Alpha seen before", "Yonder near", "Zeta far"])
        self.assertEqual(got["seen"], {"AA:14": True, "AA:11": True})

    def test_the_near_line_is_inclusive(self):
        rssi = node("console.log(B.NEAR_RSSI)")
        got = self.parse([f"AA:20|0|0|0||1|{rssi}||Edge"])["out"][0]
        self.assertTrue(got["near"])


@unittest.skipUnless(NODE, "needs node to run the library")
class Rows(unittest.TestCase):
    def check(self, fn, devices):
        return node(f"console.log(JSON.stringify(input.map(d => B.{fn}(d))))", devices)

    def test_is_hidden(self):
        devices = [{"named": False, "paired": False, "connected": False},
                   {"named": True, "paired": False, "connected": False},
                   {"named": False, "paired": True, "connected": False},
                   {"named": False, "paired": False, "connected": True}]
        self.assertEqual(self.check("isHidden", devices), [True, False, False, False])

    def test_needs_repair(self):
        devices = [{"paired": True, "bonded": False, "icon": "input-gaming"},
                   {"paired": True, "bonded": True, "icon": "input-gaming"},
                   {"paired": False, "bonded": False, "icon": "input-mouse"},
                   {"paired": True, "bonded": False, "icon": "audio-headset"},
                   {"paired": True, "bonded": False, "icon": ""}]
        self.assertEqual(self.check("needsRepair", devices), [True, False, False, False, False])

    def test_battery_text(self):
        self.assertEqual(self.check("batteryText", [{"battery": "80"}, {"battery": "Low"}, {"battery": ""}]),
                         ["80%", "Low", ""])


# Stand-ins for the programs LIST_SCRIPT calls: bluetoothctl answers from files, battery-steps from STEPS
BLUETOOTHCTL = """#!/bin/sh
case $1 in
devices) cat "$FAKE/devices" ;;
info) cat "$FAKE/info-$2" ;;
esac
"""


def info(name, paired="yes", bonded="yes", connected="yes", battery=None, rssi=None, icon="input-mouse"):
    lines = [f"\tName: {name}", f"\tIcon: {icon}", f"\tPaired: {paired}", f"\tBonded: {bonded}",
             f"\tConnected: {connected}"]
    if battery is not None:
        lines.append(f"\tBattery Percentage: 0x{battery:02x} ({battery})")
    if rssi is not None:
        lines.append(f"\tRSSI: 0xffffffc4 ({rssi})")
    return "\n".join(lines) + "\n"


@unittest.skipUnless(NODE, "needs node to run the library")
class ListScript(unittest.TestCase):
    def run_script(self, devices, steps):
        script = node("console.log(JSON.stringify(B.LIST_SCRIPT))")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            fake, bindir, scripts = root / "fake", root / "bin", root / "home/.config/hypr/scripts"
            for p in (fake, bindir, scripts):
                p.mkdir(parents=True)
            (fake / "devices").write_text("".join(f"Device {mac} {name}\n" for mac, name, _ in devices))
            for mac, _, text in devices:
                (fake / f"info-{mac}").write_text(text)
            for name, text in (("bluetoothctl", BLUETOOTHCTL), ("systemctl", "#!/bin/sh\nexit 0\n")):
                (bindir / name).write_text(text)
                (bindir / name).chmod(0o755)
            (scripts / "battery-steps").write_text("#!/bin/sh\nprintf '%s' \"$STEPS\"\n")
            (scripts / "battery-steps").chmod(0o755)
            env = {"HOME": str(root / "home"), "PATH": f"{bindir}:/usr/bin:/bin", "FAKE": str(fake), "STEPS": steps}
            p = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.splitlines()

    def test_lines_and_the_steps_battery(self):
        devices = [("AA:01", "MX Vertical", info("MX Vertical", battery=100)),
                   ("AA:02", "Old Mouse", info("Old Mouse", battery=100)),
                   ("AA:03", "Headphones", info("Headphones", battery=70, rssi=-60, icon="audio-headset")),
                   ("AA:04", "Pad | Two", info("Pad | Two", bonded="no", connected="no", icon="input-gaming"))]
        steps = "AA:01 Low\nAA:02 Good\n"
        self.assertEqual(self.run_script(devices, steps), [
            "AA:01|1|1|1|Low|1||input-mouse|MX Vertical",       # steps say Low: that, not BlueZ's 100
            "AA:02|1|1|1||1||input-mouse|Old Mouse",            # steps say another step: nothing, not 100
            "AA:03|1|1|1|70|1|-60|audio-headset|Headphones",    # no steps: BlueZ's percentage
            "AA:04|0|1|0||1||input-gaming|Pad | Two",
        ])


if __name__ == "__main__":
    unittest.main()
