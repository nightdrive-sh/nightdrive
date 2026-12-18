#!/usr/bin/env python3
"""BluetoothDevices.js (#4763), the list the Bluetooth menu and launcher level share: parse's fields and order (a name
with "|"; the paired by group and name, the rest as found, no row moving as devices connect or are found, #5390),
isHidden, needsRepair, and LIST_SCRIPT run against a stand-in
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
    def parse(self, lines, order=None):
        return node("const order = input.order; const out = B.parse(input.text, order)\n"
                    "console.log(JSON.stringify({ out, order }))", {"text": "\n".join(lines), "order": order or {}})

    def names(self, lines, order):
        """parse's names; order is changed in place as the caller's is"""
        got = self.parse(lines, order)
        order.clear()
        order.update(got["order"])
        return [d["name"] for d in got["out"]]

    def test_fields(self):
        got = self.parse(["AA:01|1|1|1|80|1|-50|input-mouse|MX Master"])["out"]
        self.assertEqual(got, [{"mac": "AA:01", "connected": True, "paired": True, "bonded": True, "battery": "80",
                                "named": True, "icon": "input-mouse", "name": "MX Master"}])

    def test_a_name_with_a_bar_and_no_rssi(self):
        got = self.parse(["AA:02|0|0|0||1||phone|Jo's | phone", "", "too|short"])
        self.assertEqual(len(got["out"]), 1, "an empty or short line is no device")
        d = got["out"][0]
        self.assertEqual(d["name"], "Jo's | phone")
        self.assertEqual(d["icon"], "phone")

    def test_paired_by_group_then_name(self):
        lines = ["AA:01|0|1|1||1||phone|Pixel", "AA:02|1|1|1||1||audio-headset|Buds",
                 "AA:03|0|1|1||1||input-mouse|Mouse", "AA:04|1|1|1||1||input-keyboard|Keys",
                 "AA:05|0|1|1||1|||Xbox Wireless Controller", "AA:06|0|1|1||1||audio-card|Amp",
                 "AA:07|0|0|0||1|-40|input-mouse|Unpaired mouse"]
        self.assertEqual(self.names(lines, {}),
                         ["Keys", "Mouse", "Xbox Wireless Controller", "Amp", "Buds", "Pixel", "Unpaired mouse"],
                         "input (a controller by its name too), then sound, then the rest; the unpaired after them")

    def test_connecting_moves_no_row(self):
        before = ["AA:01|1|1|1||1||input-keyboard|Keys", "AA:02|0|1|1||1||audio-headset|Buds",
                  "AA:03|0|0|0||1|-80||TV"]
        after = ["AA:01|0|1|1||1||input-keyboard|Keys", "AA:02|1|1|1||1||audio-headset|Buds",
                 "AA:03|0|0|0||1|-80||TV"]
        order = {}
        self.assertEqual(self.names(before, order), self.names(after, order))

    def test_found_devices_go_last_in_the_order_found(self):
        order = {}
        first = ["AA:10|0|0|0||1|-90||Zeta far", "AA:11|0|0|0||1|-40||Yonder near", "AA:12|0|0|0||1|||Alpha",
                 "AA:13|0|1|1||1||input-mouse|Mouse"]
        self.assertEqual(self.names(first, order), ["Mouse", "Yonder near", "Alpha", "Zeta far"],
                         "found at once: near ones first, then by name")
        later = first + ["AA:14|0|0|0||1|-30||Aardvark very near"]
        self.assertEqual(self.names(later, order), ["Mouse", "Yonder near", "Alpha", "Zeta far", "Aardvark very near"],
                         "a new find goes last, however near and whatever its name")
        signal = [line.replace("|-90|", "|-30|") for line in later]
        self.assertEqual(self.names(signal, order), ["Mouse", "Yonder near", "Alpha", "Zeta far", "Aardvark very near"],
                         "a stronger signal later moves nothing")

    def test_gone_and_back_goes_last(self):
        order = {}
        a, b, c = "AA:20|0|0|0||1|||A", "AA:21|0|0|0||1|||B", "AA:22|0|0|0||1|||C"
        self.names([a, b, c], order)
        self.names([b, c], order)
        self.assertEqual(self.names([a, b, c], order), ["B", "C", "A"])

    def test_pairing_takes_it_up_and_unpairing_puts_it_last(self):
        order = {}
        a, b = "AA:30|0|0|0||1|||Alpha", "AA:31|0|0|0||1|||Beta"
        self.names([a, b], order)
        self.assertEqual(self.names(["AA:30|1|1|1||1|||Alpha", b], order), ["Alpha", "Beta"])
        self.assertEqual(self.names([a, b], order), ["Beta", "Alpha"])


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
