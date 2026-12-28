"""Tests for hypr/scripts/blueman-start: blueman-applet starts only once every Bluetooth adapter is on (#6192).

A made-up bluetoothd on a bus of the test's own stands for the system bus and the session's; the "applet" is a command
that writes a file.
"""
import os
import shutil
import subprocess
import tempfile
import time
import unittest

try:
    from gi.repository import Gio, GLib
except ImportError:
    Gio = None

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "blueman-start")
ADAPTER = "org.bluez.Adapter1"
QUIET = 0.7   # s in which an applet that shouldn't start would have
XML = """<node><interface name="org.freedesktop.DBus.ObjectManager">
  <method name="GetManagedObjects"><arg type="a{oa{sa{sv}}}" direction="out"/></method>
  <signal name="InterfacesAdded"><arg type="o"/><arg type="a{sa{sv}}"/></signal>
</interface></node>"""


@unittest.skipUnless(Gio and shutil.which("dbus-daemon"), "needs python3-gobject and dbus-daemon")
class BluemanStartTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.started = os.path.join(self.tmp.name, "started")
        daemon = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address"],
                                  stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.end, daemon)
        self.address = daemon.stdout.readline().strip()
        self.bus = Gio.DBusConnection.new_for_address_sync(
            self.address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
        self.addCleanup(self.bus.close_sync)
        self.adapters, self.asked = {}, 0
        self.bus.register_object("/", Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0], self.on_call)

    @staticmethod
    def end(proc):
        proc.kill()
        proc.wait()
        if proc.stdout:
            proc.stdout.close()

    def on_call(self, _bus, _sender, _path, _iface, _method, _args, call):
        self.asked += 1
        call.return_value(GLib.Variant("(a{oa{sa{sv}}})", ({
            path: {ADAPTER: {"Powered": GLib.Variant("b", on)}} for path, on in self.adapters.items()},)))

    def name(self, method, name):
        args = GLib.Variant("(su)", (name, 0)) if method == "RequestName" else GLib.Variant("(s)", (name,))
        self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", method, args,
                           None, Gio.DBusCallFlags.NONE, -1)

    def added(self, path, on):
        self.adapters[path] = on
        self.bus.emit_signal(None, "/", "org.freedesktop.DBus.ObjectManager", "InterfacesAdded", GLib.Variant(
            "(oa{sa{sv}})", (path, {ADAPTER: {"Powered": GLib.Variant("b", on)}})))

    def power(self, path, on):
        self.adapters[path] = on
        self.bus.emit_signal(None, path, "org.freedesktop.DBus.Properties", "PropertiesChanged", GLib.Variant(
            "(sa{sv}as)", (ADAPTER, {"Powered": GLib.Variant("b", on)}, [])))

    def start(self, command=None):
        proc = subprocess.Popen([SCRIPT, *(command or ["touch", self.started])],
                                env={"PATH": "/usr/bin:/bin", "HOME": self.tmp.name,
                                     "DBUS_SYSTEM_BUS_ADDRESS": self.address, "DBUS_SESSION_BUS_ADDRESS": self.address})
        self.addCleanup(self.end, proc)
        return proc

    def until(self, true, seconds):
        """Answers the script's calls until true() or the time is up."""
        end = time.monotonic() + seconds
        while not true() and time.monotonic() < end:
            GLib.MainContext.default().iteration(False)
            time.sleep(0.005)
        return true()

    def starts(self):
        self.assertTrue(self.until(lambda: os.path.exists(self.started), 10), "the applet didn't start")

    def waits(self, asked):
        """It has asked bluetoothd that many times, and the applet doesn't start."""
        self.assertTrue(self.until(lambda: self.asked >= asked, 10), "it never asked bluetoothd")
        self.assertFalse(self.until(lambda: os.path.exists(self.started), QUIET), "the applet started too early")

    def test_starts_at_once_when_bluetooth_is_on(self):
        self.adapters["/org/bluez/hci0"] = True
        self.name("RequestName", "org.bluez")
        self.start()
        self.starts()

    def test_waits_at_boot_for_the_adapter_and_its_power(self):
        self.start()
        self.assertFalse(self.until(lambda: os.path.exists(self.started), QUIET), "no bluetoothd yet")
        self.name("RequestName", "org.bluez")
        self.waits(1)
        self.added("/org/bluez/hci0", False)
        self.waits(2)
        self.power("/org/bluez/hci0", True)
        self.starts()

    def test_one_adapter_that_is_off_is_enough_to_wait(self):
        self.adapters.update({"/org/bluez/hci0": True, "/org/bluez/hci1": False})
        self.name("RequestName", "org.bluez")
        self.start()
        self.waits(1)
        self.power("/org/bluez/hci1", True)
        self.starts()

    def test_waits_for_the_applet_bluemans_window_started(self):
        self.adapters["/org/bluez/hci0"] = True
        self.name("RequestName", "org.bluez")
        self.name("RequestName", "org.blueman.Applet")
        self.start()
        self.waits(1)
        self.name("ReleaseName", "org.blueman.Applet")
        self.starts()

    def test_without_blueman_it_ends_with_0(self):
        self.assertEqual(self.start(["no-such-program"]).wait(10), 0)


if __name__ == "__main__":
    unittest.main()
