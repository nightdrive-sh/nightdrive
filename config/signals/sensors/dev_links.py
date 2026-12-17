"""Devices coming and going on the signal bus (Dashboard #3758): Bluetooth, USB and disks. devices.py feeds them from
BlueZ, udev and UDisks2; each class here only decides what to send.

  bluetooth.connected / .disconnected {name, address}   BlueZ's Device1.Connected; key: the address
  usb.added / .removed {name, id}                       udev's usb_device add and remove (hubs left out); key: name
  storage.mounted / .unmounted {label, path}            UDisks2's Filesystem.MountPoints, for disks that aren't the
                                                        system's own (HintSystem); key: path

What is there at the start isn't news: each class takes it in quietly (first=True).
"""


class Bluetooth:
    def __init__(self, send):
        self.send = send
        self.connected = {}       # address: name

    def device(self, address, name, connected, first=False):
        if not address or connected == (address in self.connected):
            return
        name = name or address
        if connected:
            self.connected[address] = name
        else:
            name = self.connected.pop(address, name)
        if not first:
            self.send("bluetooth.connected" if connected else "bluetooth.disconnected",
                      {"name": name, "address": address})


def usb_name(props):
    """A person's name for a USB device from its udev properties: the database's vendor and model, else the device's
    own strings, else vendor:product."""
    vendor = props.get("ID_VENDOR_FROM_DATABASE") or props.get("ID_VENDOR", "").replace("_", " ")
    model = props.get("ID_MODEL_FROM_DATABASE") or props.get("ID_MODEL", "").replace("_", " ")
    return " ".join(x for x in (vendor.strip(), model.strip()) if x) or usb_id(props)


def usb_id(props):
    v, p = props.get("ID_VENDOR_ID", ""), props.get("ID_MODEL_ID", "")
    return f"{v}:{p}" if v or p else ""


class Usb:
    def __init__(self, send):
        self.send = send
        self.devices = {}         # sysfs path: {name, id}; a removal's own properties may already be thin

    def uevent(self, action, path, props, is_hub=False, first=False):
        if is_hub or not path:
            return
        if action == "add":
            if path in self.devices:
                return
            data = {"name": usb_name(props), "id": usb_id(props)}
            if not data["id"]:
                return            # a root port or an interface, not a device someone plugged in
            self.devices[path] = data
            if not first:
                self.send("usb.added", data)
        elif action == "remove":
            data = self.devices.pop(path, None)
            if data:
                self.send("usb.removed", data)


class Storage:
    def __init__(self, send):
        self.send = send
        self.mounts = {}          # object path: (label, set of mount points)

    def filesystem(self, obj, mountpoints, label, system=False, first=False):
        """mountpoints: the paths it is mounted at now. obj: UDisks2's object path, label its IdLabel."""
        if system:
            return
        old_label, old = self.mounts.get(obj, ("", set()))
        new = set(mountpoints)
        label = label or old_label
        if new:
            self.mounts[obj] = (label, new)
        else:
            self.mounts.pop(obj, None)
        if first:
            return
        for path in sorted(new - old):
            self.send("storage.mounted", {"label": label or path.rsplit("/", 1)[-1], "path": path})
        for path in sorted(old - new):
            self.send("storage.unmounted", {"label": label or path.rsplit("/", 1)[-1], "path": path})

    def removed(self, obj):
        """The disk went without being unmounted first (pulled out): whatever it had is unmounted now."""
        self.filesystem(obj, [], "")


def mount_paths(aay):
    """UDisks2's MountPoints (aay: NUL-terminated byte strings) as text paths."""
    return [bytes(b).rstrip(b"\0").decode("utf-8", "replace") for b in aay or []]
