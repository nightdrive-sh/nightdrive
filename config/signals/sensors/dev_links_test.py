"""dev_links.py: Bluetooth, USB and disks coming and going."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dev_links as L  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.send = lambda t, d, k="event": self.sent.append((t, d))


class BluetoothTest(Base):
    def test_connect_disconnect_once(self):
        b = L.Bluetooth(self.send)
        b.device("AA:BB", "Keyboard", True, first=True)
        b.device("CC:DD", "AirPods", True)
        b.device("CC:DD", "AirPods", True)
        b.device("CC:DD", "", False)
        b.device("AA:BB", "Keyboard", False)
        self.assertEqual(self.sent, [("bluetooth.connected", {"name": "AirPods", "address": "CC:DD"}),
                                     ("bluetooth.disconnected", {"name": "AirPods", "address": "CC:DD"}),
                                     ("bluetooth.disconnected", {"name": "Keyboard", "address": "AA:BB"})])

    def test_never_connected_disconnects_quietly(self):
        L.Bluetooth(self.send).device("EE:FF", "Mouse", False)
        self.assertEqual(self.sent, [])


class UsbTest(Base):
    STICK = {"ID_VENDOR_FROM_DATABASE": "SanDisk Corp.", "ID_MODEL": "Cruzer_Blade", "ID_VENDOR_ID": "0781",
             "ID_MODEL_ID": "5567"}

    def test_add_remove_with_the_name_it_had(self):
        u = L.Usb(self.send)
        u.uevent("add", "/sys/1-1", self.STICK)
        u.uevent("add", "/sys/1-1", self.STICK)
        u.uevent("remove", "/sys/1-1", {})
        want = {"name": "SanDisk Corp. Cruzer Blade", "id": "0781:5567"}
        self.assertEqual(self.sent, [("usb.added", want), ("usb.removed", want)])

    def test_hubs_ports_and_the_start(self):
        u = L.Usb(self.send)
        u.uevent("add", "/sys/hub", self.STICK, is_hub=True)
        u.uevent("add", "/sys/usb1", {})
        u.uevent("add", "/sys/1-2", self.STICK, first=True)
        u.uevent("remove", "/sys/unknown", {})
        self.assertEqual(self.sent, [])
        u.uevent("remove", "/sys/1-2", {})
        self.assertEqual(self.sent[0][0], "usb.removed")

    def test_name_falls_back_to_the_id(self):
        self.assertEqual(L.usb_name({"ID_VENDOR_ID": "1234", "ID_MODEL_ID": "abcd"}), "1234:abcd")


class StorageTest(Base):
    def test_mount_unmount(self):
        s = L.Storage(self.send)
        s.filesystem("/b/sda1", [], "BACKUP")
        s.filesystem("/b/sda1", ["/run/media/u/BACKUP"], "BACKUP")
        s.filesystem("/b/sda1", [], "")
        self.assertEqual(self.sent, [("storage.mounted", {"label": "BACKUP", "path": "/run/media/u/BACKUP"}),
                                     ("storage.unmounted", {"label": "BACKUP", "path": "/run/media/u/BACKUP"})])

    def test_system_start_and_pulled_out(self):
        s = L.Storage(self.send)
        s.filesystem("/b/nvme", ["/"], "", system=True)
        s.filesystem("/b/sdb1", ["/run/media/u/STICK"], "", first=True)
        self.assertEqual(self.sent, [])
        s.removed("/b/sdb1")
        self.assertEqual(self.sent, [("storage.unmounted", {"label": "STICK", "path": "/run/media/u/STICK"})])

    def test_mount_paths(self):
        self.assertEqual(L.mount_paths([b"/run/media/u/X\0"]), ["/run/media/u/X"])
        self.assertEqual(L.mount_paths(None), [])


if __name__ == "__main__":
    unittest.main()
