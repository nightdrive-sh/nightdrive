"""dev_bus.py: devices.py's BlueZ and UDisks2 wiring, driven by a fake bus (#4682)."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dev_bus as B  # noqa: E402

FS, BLOCK = B.UDISKS + ".Filesystem", B.UDISKS + ".Block"


class FakeBus:
    """managed() and get_all() from dicts; subscribe() keeps each handler, emit() calls it as GLib would."""

    def __init__(self, objects=None, props=None):
        self.objects, self.props, self.handlers = objects or {}, props or {}, []

    def managed(self, name, path="/"):
        return self.objects.get(name)

    def get_all(self, name, path, iface):
        return self.props.get((name, path, iface), {})

    def subscribe(self, name, iface, member, path, handler, arg0=None):
        self.handlers.append((name, iface, member, path, handler))

    def emit(self, name, iface, member, obj_path, args):
        hit = [h for (n, i, m, p, h) in self.handlers if (n, i, m) == (name, iface, member) and p in (None, obj_path)]
        for h in hit:
            h(obj_path, args)
        return len(hit)


def mp(path):
    return [list(path.encode()) + [0]]


class Base(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.send = lambda t, d, k="event": self.sent.append((t, d))


class UdisksTest(Base):
    def test_stick_mounted_and_pulled(self):
        bus = FakeBus({B.UDISKS: {"/b/root": {FS: {"MountPoints": mp("/")}, BLOCK: {"HintSystem": True}}}})
        B.udisks(self.send, bus)
        self.assertEqual(self.sent, [])
        dev = "/org/freedesktop/UDisks2/block_devices/sdb1"
        bus.emit(B.UDISKS, B.OBJMGR, "InterfacesAdded", B.UDISKS_PATH,
                 (dev, {BLOCK: {"IdLabel": "STICK", "HintSystem": False}, FS: {"MountPoints": []}}))
        bus.emit(B.UDISKS, B.PROPS, "PropertiesChanged", dev, (FS, {"MountPoints": mp("/run/media/u/STICK")}, []))
        bus.emit(B.UDISKS, B.OBJMGR, "InterfacesRemoved", B.UDISKS_PATH, (dev, [FS, BLOCK]))
        self.assertEqual(self.sent, [("storage.mounted", {"label": "STICK", "path": "/run/media/u/STICK"}),
                                     ("storage.unmounted", {"label": "STICK", "path": "/run/media/u/STICK"})])

    def test_no_udisks(self):
        B.udisks(self.send, FakeBus())
        self.assertEqual(self.sent, [])


class BluezTest(Base):
    def test_known_device(self):
        bus = FakeBus({B.BLUEZ: {"/org/bluez/hci0/dev_AA": {B.DEVICE1: {
            "Address": "AA", "Alias": "Keyboard", "Connected": True}}}})
        B.bluez(self.send, bus)
        bus.emit(B.BLUEZ, B.PROPS, "PropertiesChanged", "/org/bluez/hci0/dev_AA", (B.DEVICE1, {"Connected": False}, []))
        self.assertEqual(self.sent, [("bluetooth.disconnected", {"name": "Keyboard", "address": "AA"})])

    def test_paired_after_start(self):
        """A device paired while the sensor runs comes with InterfacesAdded, then Connected alone."""
        bus = FakeBus({B.BLUEZ: {}})
        B.bluez(self.send, bus)
        path = "/org/bluez/hci0/dev_CC"
        self.assertTrue(bus.emit(B.BLUEZ, B.OBJMGR, "InterfacesAdded", "/",
                                 (path, {B.DEVICE1: {"Address": "CC", "Alias": "AirPods", "Connected": False}})))
        bus.emit(B.BLUEZ, B.PROPS, "PropertiesChanged", path, (B.DEVICE1, {"Connected": True}, []))
        bus.emit(B.BLUEZ, B.OBJMGR, "InterfacesRemoved", "/", (path, [B.DEVICE1]))
        self.assertEqual(self.sent, [("bluetooth.connected", {"name": "AirPods", "address": "CC"}),
                                     ("bluetooth.disconnected", {"name": "AirPods", "address": "CC"})])

    def test_unknown_path_asks_bluez(self):
        """Connected for a path never seen (InterfacesAdded missed): its properties are asked for."""
        path = "/org/bluez/hci0/dev_EE"
        bus = FakeBus({B.BLUEZ: {}}, {(B.BLUEZ, path, B.DEVICE1): {"Address": "EE", "Name": "Mouse"}})
        B.bluez(self.send, bus)
        bus.emit(B.BLUEZ, B.PROPS, "PropertiesChanged", path, (B.DEVICE1, {"Connected": True}, []))
        self.assertEqual(self.sent, [("bluetooth.connected", {"name": "Mouse", "address": "EE"})])


if __name__ == "__main__":
    unittest.main()
