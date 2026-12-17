"""devices.py's D-Bus wiring for Bluetooth and disks (#4682), apart from GLib so the tests can drive it with a fake
bus: each function subscribes its handlers and takes in what is there at the start, then returns the dev_links object.

bus: an object with
  managed(name, path)                      GetManagedObjects' dict, or None when the service isn't there
  get_all(name, path, iface)               the interface's properties, {} on an error
  subscribe(name, iface, member, path, handler, arg0=None)   handler(object path, unpacked args)
"""
import dev_links

BLUEZ, UDISKS = "org.bluez", "org.freedesktop.UDisks2"
UDISKS_PATH = "/org/freedesktop/UDisks2"
DEVICE1 = BLUEZ + ".Device1"
PROPS, OBJMGR = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"


def bluez(send, bus):
    """bluetooth.connected / .disconnected. A device paired after the start comes with BlueZ's InterfacesAdded: before
    #4682 only the start's devices were known, and a new one's PropertiesChanged (Connected alone, no Address) was
    dropped until the service restarted."""
    bt = dev_links.Bluetooth(send)
    names = {}                    # object path: Device1's properties so far

    def device(path, props, first=False):
        if path not in names and "Address" not in props:
            # Not seen yet (a signal raced InterfacesAdded, or it was missed): ask for the rest once
            names[path] = dict(bus.get_all(BLUEZ, path, DEVICE1))
        names.setdefault(path, {}).update(props)
        p = names[path]
        if "Connected" in props:
            bt.device(p.get("Address", ""), p.get("Alias") or p.get("Name", ""), bool(props["Connected"]), first)

    def added(_path, args):
        obj, ifaces = args
        if DEVICE1 in ifaces:
            device(obj, ifaces[DEVICE1])

    def removed(_path, args):
        obj, ifaces = args
        p = names.pop(obj, None) if DEVICE1 in ifaces else None
        if p:                     # unpaired while connected: it is gone, say so
            bt.device(p.get("Address", ""), p.get("Alias") or p.get("Name", ""), False)

    for path, ifaces in (bus.managed(BLUEZ, "/") or {}).items():
        if DEVICE1 in ifaces:
            device(path, ifaces[DEVICE1], first=True)
    bus.subscribe(BLUEZ, PROPS, "PropertiesChanged", None,
                  lambda path, args: device(path, args[1]) if args[0] == DEVICE1 else None)
    bus.subscribe(BLUEZ, OBJMGR, "InterfacesAdded", "/", added)
    bus.subscribe(BLUEZ, OBJMGR, "InterfacesRemoved", "/", removed)
    return bt


def udisks(send, bus):
    """storage.mounted / .unmounted from UDisks2's Filesystem.MountPoints."""
    storage = dev_links.Storage(send)
    blocks = {}                   # object path: Block's and Filesystem's properties so far

    def fs(path, first=False):
        b = blocks.get(path, {})
        storage.filesystem(path, dev_links.mount_paths(b.get("MountPoints")), b.get("IdLabel", ""),
                           bool(b.get("HintSystem")), first)

    def props(path, args):
        if args[0] == UDISKS + ".Filesystem" or (args[0] == UDISKS + ".Block" and path in blocks):
            blocks.setdefault(path, {}).update(args[1])
            if "MountPoints" in args[1]:
                fs(path)

    def added(_path, args):
        obj, ifaces = args
        if UDISKS + ".Filesystem" in ifaces:
            blocks[obj] = {**ifaces.get(UDISKS + ".Block", {}), **ifaces[UDISKS + ".Filesystem"]}
            fs(obj)

    def removed(_path, args):
        obj, ifaces = args
        if UDISKS + ".Filesystem" in ifaces and obj in blocks:
            blocks.pop(obj)
            storage.removed(obj)

    for path, ifaces in (bus.managed(UDISKS, UDISKS_PATH) or {}).items():
        if UDISKS + ".Filesystem" in ifaces:
            blocks[path] = {**ifaces.get(UDISKS + ".Block", {}), **ifaces[UDISKS + ".Filesystem"]}
            fs(path, first=True)
    bus.subscribe(UDISKS, PROPS, "PropertiesChanged", None, props)
    bus.subscribe(UDISKS, OBJMGR, "InterfacesAdded", UDISKS_PATH, added)
    bus.subscribe(UDISKS, OBJMGR, "InterfacesRemoved", UDISKS_PATH, removed)
    return storage
