#!/usr/bin/env python3
"""A Bluetooth device whose driver knows only steps (an MX Vertical, always 100 % to BlueZ): its step, never BlueZ's
percentage, in battery-steps, `devices bluetooth`, the Bluetooth menu's list and the Connected notification (#4650).
BlueZ, the kernel's folder and the notification server are made up."""
import importlib.machinery, importlib.util, json, os, shutil, subprocess, sys, tempfile, types, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
LIST_JS = os.path.join(HERE, "../../quickshell/BluetoothDevices.js")
MOUSE, KEYBOARD = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"
BLUETOOTHCTL = f"""#!/bin/bash
case $1 in
  show) echo "Powered: yes" ;;
  devices) echo "Device {MOUSE} MX Vertical"; echo "Device {KEYBOARD} Keychron K8" ;;
  info) printf '\\tName: x\\n\\tIcon: input-mouse\\n\\tPaired: yes\\n\\tBonded: yes\\n\\tConnected: yes\\n'
        [[ $2 == {MOUSE} ]] && printf '\\tBattery Percentage: 0x64 (100)\\n' || printf '\\tBattery Percentage: 0x50 (80)\\n' ;;
esac
"""


class Made(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.supplies = os.path.join(self.dir, "power_supply")
        os.makedirs(os.path.join(self.dir, "bin"))
        for name, text in (("bluetoothctl", BLUETOOTHCTL), ("systemctl", "#!/bin/bash\nexit 0\n")):
            path = os.path.join(self.dir, "bin", name)
            with open(path, "w") as f:
                f.write(text)
            os.chmod(path, 0o755)
        # The menu's script finds battery-steps in the home's config
        os.makedirs(os.path.join(self.dir, ".config/hypr"))
        os.symlink(HERE, os.path.join(self.dir, ".config/hypr/scripts"))
        self.env = {**os.environ, "HOME": self.dir, "POWER_SUPPLY_DIR": self.supplies,
                    "PATH": os.path.join(self.dir, "bin") + ":" + os.environ["PATH"]}

    def supply(self, name, **files):
        d = os.path.join(self.supplies, name)
        os.makedirs(d, exist_ok=True)
        for k, v in files.items():
            with open(os.path.join(d, k), "w") as f:
                f.write(v + "\n")

    def mouse(self, level):
        self.supply("hidpp_battery_4", serial_number=MOUSE.lower(), capacity_level=level)

    def run_(self, *cmd):
        return subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=30, check=True).stdout


class StepsTest(Made):
    def steps(self):
        return self.run_(os.path.join(HERE, "battery-steps"))

    def test_only_steps_of_bluetooth_devices(self):
        self.assertEqual(self.steps(), "")     # no folder at all (a container)
        self.mouse("Low")
        self.supply("BAT0", serial_number="F8Y2", capacity_level="Full", capacity="100")
        self.supply("hid-percent", serial_number=KEYBOARD.lower(), capacity_level="Normal", capacity="80")
        self.supply("hidpp_battery_5", serial_number="405e-12-34-56-78", capacity_level="Low")     # a USB receiver's
        self.assertEqual(self.steps(), MOUSE + " Low\n")


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class DevicesTest(Made):
    def batteries(self):
        out = json.loads(self.run_(os.path.join(HERE, "devices"), "bluetooth"))
        return {d["mac"]: (d["battery"], d["battery_step"]) for d in out["connected"]}

    def test_step_in_a_field_of_its_own(self):
        for level, step in (("Low", "low"), ("Critical", "critical"), ("Normal", "normal"), ("Unknown", None)):
            self.mouse(level)
            self.assertEqual(self.batteries(), {MOUSE: (None, step), KEYBOARD: (80, None)}, level)

    def test_without_a_driver_bluez_counts(self):
        self.assertEqual(self.batteries(), {MOUSE: (100, None), KEYBOARD: (80, None)})


@unittest.skipUnless(shutil.which("node"), "needs node")
class MenuTest(Made):
    def texts(self):
        run = ('const src = require("fs").readFileSync(process.argv[1], "utf8").replace(".pragma library", "")\n'
               'const B = new Function(src + "; return { LIST_SCRIPT, parse, batteryText }")()\n'
               'const out = require("child_process").execFileSync("bash", ["-c", B.LIST_SCRIPT], { encoding: "utf8" })\n'
               'console.log(JSON.stringify(B.parse(out, {}).map(d => [d.mac, B.batteryText(d)])))')
        return dict(json.loads(self.run_("node", "-e", run, LIST_JS)))

    def test_low_and_critical_otherwise_nothing(self):
        for level, text in (("Low", "Low"), ("Critical", "Critical"), ("Normal", ""), ("Full", ""), ("Unknown", "")):
            self.mouse(level)
            self.assertEqual(self.texts(), {MOUSE: text, KEYBOARD: "80%"}, level)


def load_notify():
    """bt-notify with D-Bus and GLib made up: no bus, and timers run when the test says."""
    dbus = types.ModuleType("dbus")
    dbus.DBusException = type("DBusException", (Exception,), {})
    dbus.UInt32, dbus.Boolean = int, lambda v, **_: v
    dbus.mainloop = types.ModuleType("dbus.mainloop")
    dbus.mainloop.glib = types.ModuleType("dbus.mainloop.glib")
    repo = types.ModuleType("gi.repository")
    repo.Gio, repo.GLib = mock.Mock(), mock.Mock()
    fakes = {"dbus": dbus, "dbus.mainloop": dbus.mainloop, "dbus.mainloop.glib": dbus.mainloop.glib,
             "gi": types.ModuleType("gi"), "gi.repository": repo}
    loader = importlib.machinery.SourceFileLoader("bt_notify", os.path.join(HERE, "bt-notify"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("bt_notify", loader))
    with mock.patch.dict(sys.modules, fakes), mock.patch.object(sys, "dont_write_bytecode", True):
        loader.exec_module(mod)
    return mod


class NotifyTest(unittest.TestCase):
    PATH = "/org/bluez/hci0/dev_X"

    def setUp(self):
        self.m = load_notify()
        self.steps, self.percent, self.icon = {}, None, "input-mouse"
        self.timers, self.bodies = [], []
        self.m.shown = lambda *_: True
        self.m.steps = lambda: self.steps
        self.m.GLib.timeout_add = lambda ms, f, *a: self.timers.append((ms, f, a))
        n = self.n = object.__new__(self.m.Notifier)
        n.shown, n.actions, n.notify = {}, {}, mock.Mock()
        n.notify.Notify = self.notify
        n.props = lambda _p, iface: ({"Alias": "X", "Address": MOUSE, "Icon": self.icon} if iface == self.m.DEVICE
                                     else {} if self.percent is None else {"Percentage": self.percent})

    def notify(self, _app, replaces, _icon, _name, body, *_):
        self.bodies.append(body)
        return replaces or len(self.bodies)

    def connect(self, yes=True):
        self.n.on_properties(self.m.DEVICE, {"Connected": yes}, [], path=self.PATH)

    def level(self, pct):
        self.percent = pct
        self.n.on_interfaces(self.PATH, {self.m.BATTERY: {"Percentage": pct}})

    def wait(self):
        timers, self.timers = sorted(self.timers, key=lambda t: t[0]), []
        for _ms, f, args in timers:
            f(*args)

    def test_driver_after_bluez(self):
        for step, after in (("Low", ["Connected, battery low"]), ("Critical", ["Connected, battery almost empty"]),
                            ("Normal", []), ("Unknown", [])):
            self.setUp()
            self.connect()
            self.level(100)                # BlueZ first, the driver a moment later
            self.steps = {MOUSE: step}
            self.wait()
            self.assertEqual(self.bodies, ["Connected"] + after, step)

    def test_bluez_level_there_at_connect_waits_too(self):
        self.percent = 100
        self.connect()
        self.steps = {MOUSE: "Normal"}
        self.wait()
        self.assertEqual(self.bodies, ["Connected"])

    def test_driver_without_bluez_level(self):
        self.connect()
        self.steps = {MOUSE: "Low"}
        self.wait()
        self.assertEqual(self.bodies, ["Connected", "Connected, battery low"])

    def test_input_device_with_a_percentage(self):
        self.connect()
        self.level(80)
        self.wait()
        self.assertEqual(self.bodies, ["Connected", "Connected 80%"])

    def test_headphones_at_once(self):
        self.icon = "audio-headset"
        self.connect()
        self.level(80)
        self.assertEqual(self.bodies, ["Connected", "Connected 80%"])
        self.connect()
        self.assertEqual(self.bodies[2:], ["Connected 80%"])
        self.assertEqual(self.timers, [])

    def test_gone_before_the_wait_is_over(self):
        self.connect()
        self.level(80)
        self.connect(False)
        self.wait()
        self.assertEqual(self.bodies, ["Connected", "Disconnected"])


if __name__ == "__main__":
    unittest.main()
