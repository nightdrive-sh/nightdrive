"""dev_battery_watch.py: what it reads and when, with a made-up UPower and no bus."""
import os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
try:
    from gi.repository import GLib  # noqa: F401
except ImportError:
    GLib = None
import dev_battery_watch as w  # noqa: E402

DEV = w.UPOWER_PATH + "/devices/"
LAPTOP = {"Type": 2, "PowerSupply": True, "State": 2, "Percentage": 5.0, "BatteryLevel": 1}
PEN = {"Type": 13, "PowerSupply": False, "State": 2, "Percentage": 15.0, "BatteryLevel": 1, "Model": "Pen", "Serial": "p1"}


@unittest.skipUnless(GLib, "needs python3-gobject")
class WatchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.devices = {DEV + "bat": LAPTOP, DEV + "pen": PEN}
        self.sent, self.taken = [], True
        self.w = w.Watch(self.send, lambda *_: (list(self.devices),), lambda _n, path, _i: self.devices[path],
                         lambda *_: None, lambda _tag: None, os.path.join(tmp.name, "s.json"))
        self.addCleanup(self.stop)

    def stop(self):
        for source in (self.w.timer, self.w.waited):
            if source:
                GLib.source_remove(source)

    def send(self, _topic, data):
        if self.taken:
            self.sent.append(data["name"])
        return self.taken

    def fire(self):
        """The pending read, at once."""
        self.assertTrue(self.w.timer)
        GLib.source_remove(self.w.timer)
        self.w.read()

    def test_waits_for_the_notification_server(self):
        self.w.changed(DEV + "pen", ("", {"Percentage": 15.0}, []))
        self.fire()
        self.assertEqual(self.sent, [])
        self.w.server(True)
        self.fire()
        self.assertEqual(self.sent, ["Pen"])
        self.w.server(False)
        self.w.server(True)         # Quickshell restarted
        self.fire()
        self.assertEqual(self.sent, ["Pen"])

    def test_no_server_at_all(self):
        GLib.source_remove(self.w.waited)
        self.w.no_server()
        self.fire()
        self.assertEqual(self.sent, ["Pen"])

    def test_the_computers_own_battery_reads_nothing(self):
        self.w.server(True)
        self.fire()
        for path, change in (("bat", "Percentage"), ("DisplayDevice", "Percentage"), ("pen", "UpdateTime")):
            self.w.changed(DEV + path, ("", {change: 1}, []))
            self.assertEqual(self.w.timer, 0, path)

    def test_tries_again_when_the_bus_was_away(self):
        self.taken = False
        self.w.server(True)
        self.fire()
        self.taken = True
        self.fire()
        self.assertEqual(self.sent, ["Pen"])


if __name__ == "__main__":
    unittest.main()
