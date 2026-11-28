#!/usr/bin/python3 -I
"""Devices on the signal bus (Dashboard #3747 › Luettelo, #3758): nightdrive-signals-devices.service runs it.

  devices.py [--dir DIR]     DIR: the bus's sockets (wire.runtime_dir() unless given: the tests' and a worktree's own)

What it follows, each by its own signals, never by polling but the disks (devices.json has each signal's data):
  UPower      battery.low, battery.full, battery.level, power.ac (state)            dev_power.py
  BlueZ       bluetooth.connected / disconnected                                    dev_links.py
  udev        usb.added / removed                                                   dev_links.py
  UDisks2     storage.mounted / unmounted                                           dev_links.py
  pactl       audio.output (state), from `pactl subscribe`                          dev_audio.py
              audio.volume, audio.muted (state) per sink, from the same reads          dev_volume.py
  timedated   time.zone (state)
  the clock   sun.rise, sun.set at the time zone's city, ticked once a minute            dev_sun.py
  ppd         gamemode, lowpower (state), from the power profile                    dev_modes.py
  statvfs     disk.low, every 10 min (/ and the home folder's disk)                 dev_disk.py

A service that isn't there (no Bluetooth, no UDisks2) is left out; the rest work. Sending never waits (a datagram),
and a bus that isn't running loses the signal, nothing else.
"""
import argparse, json, os, socket, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import wire  # noqa: E402
import dev_audio, dev_disk, dev_links, dev_modes, dev_power, dev_sun, dev_volume  # noqa: E402

UPOWER, UPOWER_PATH = "org.freedesktop.UPower", "/org/freedesktop/UPower"
BLUEZ, UDISKS = "org.bluez", "org.freedesktop.UDisks2"
TIMEDATE = "org.freedesktop.timedate1"
PPD, PPD_PATH = "org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles"
PROPS, OBJMGR = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
AUDIO_SETTLE_MS = 300      # a burst of pactl's events (a Bluetooth device arriving) is read once, after it
PACTL_RETRY_S = 5          # PipeWire restarted: `pactl subscribe` again after this
UPOWER_BATTERY = 2         # UPower's Device.Type


class Sender:
    def __init__(self, directory):
        self.path = os.path.join(directory, "emit.sock")
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)

    def __call__(self, topic, data, kind="event"):
        msg = {"t": topic, "kind": kind, "src": "devices", "ts": round(time.time(), 3), "data": data}
        try:
            self.sock.sendto(json.dumps(msg, ensure_ascii=False).encode(), self.path)
        except OSError as e:
            print(f"devices: {topic} not sent ({e.strerror or e})", flush=True)


def zone():
    """The time zone from /etc/localtime's link, as timedated reads it, without waking timedated."""
    try:
        return os.readlink("/etc/localtime").split("zoneinfo/", 1)[1]
    except (OSError, IndexError):
        return ""


def run(directory):
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib

    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    send = Sender(directory)

    def call(name, path, iface, method, args=None, reply=None):
        return bus.call_sync(name, path, iface, method, args, GLib.VariantType(reply) if reply else None,
                             Gio.DBusCallFlags.NONE, 5000, None).unpack()

    def get_all(name, path, iface):
        try:
            return call(name, path, PROPS, "GetAll", GLib.Variant("(s)", (iface,)), "(a{sv})")[0]
        except GLib.Error:
            return {}

    def subscribe(name, iface, member, path, handler, arg0=None):
        bus.signal_subscribe(name, iface, member, path, arg0, Gio.DBusSignalFlags.NONE,
                             lambda _c, _s, p, _i, _m, params: handler(p, params.unpack()))

    def managed(name, path="/"):
        try:
            return call(name, path, OBJMGR, "GetManagedObjects", None, "(a{oa{sa{sv}}})")[0]
        except GLib.Error as e:
            print(f"devices: {name}: {e.message}", flush=True)
            return None

    # --- UPower ---
    power = dev_power.Power(send)
    timer = {"id": 0}

    def arm():
        if timer["id"]:
            GLib.source_remove(timer["id"])
            timer["id"] = 0
        due = power.due()
        if due is not None:
            def fire():
                timer["id"] = 0
                power.tick()
                arm()
                return False
            timer["id"] = GLib.timeout_add(max(0, int((due - time.monotonic()) * 1000)) + 20, fire)

    try:
        battery = next((p for p in call(UPOWER, UPOWER_PATH, UPOWER, "EnumerateDevices", None, "(ao)")[0]
                        if get_all(UPOWER, p, UPOWER + ".Device").get("Type") == UPOWER_BATTERY
                        and get_all(UPOWER, p, UPOWER + ".Device").get("PowerSupply")), None)
        power.on_battery(bool(get_all(UPOWER, UPOWER_PATH, UPOWER).get("OnBattery")), first=True)
    except GLib.Error as e:
        print(f"devices: no UPower: {e.message}", flush=True)
        battery = None

    def battery_props(first=False):
        p = get_all(UPOWER, battery, UPOWER + ".Device")
        if p:
            power.battery(p.get("Percentage", 0), p.get("State", 0),
                          p.get("ChargeEndThreshold", 0) if p.get("ChargeThresholdEnabled", True) else 0, first)

    def on_upower(path, args):
        if path == UPOWER_PATH and "OnBattery" in args[1]:
            power.on_battery(bool(args[1]["OnBattery"]))
            arm()
        elif path == battery and {"Percentage", "State"} & set(args[1]):
            battery_props()

    subscribe(UPOWER, PROPS, "PropertiesChanged", None, on_upower)
    if battery:
        battery_props(first=True)

    # --- BlueZ ---
    bt = dev_links.Bluetooth(send)
    names = {}

    def bt_device(path, props, first=False):
        names.setdefault(path, {}).update(props)
        p = names[path]
        if "Connected" in props:
            bt.device(p.get("Address", ""), p.get("Alias") or p.get("Name", ""), bool(props["Connected"]), first)

    for path, ifaces in (managed(BLUEZ) or {}).items():
        if BLUEZ + ".Device1" in ifaces:
            bt_device(path, ifaces[BLUEZ + ".Device1"], first=True)
    subscribe(BLUEZ, PROPS, "PropertiesChanged", None,
              lambda path, args: bt_device(path, args[1]) if args[0] == BLUEZ + ".Device1" else None)

    # --- UDisks2 ---
    disks = dev_links.Storage(send)
    blocks = {}

    def fs(path, first=False):
        b = blocks.get(path, {})
        disks.filesystem(path, dev_links.mount_paths(b.get("MountPoints")), b.get("IdLabel", ""),
                         bool(b.get("HintSystem")), first)

    for path, ifaces in (managed(UDISKS, "/org/freedesktop/UDisks2") or {}).items():
        if UDISKS + ".Filesystem" in ifaces:
            blocks[path] = {**ifaces.get(UDISKS + ".Block", {}), **ifaces[UDISKS + ".Filesystem"]}
            fs(path, first=True)

    def on_udisks_props(path, args):
        if args[0] == UDISKS + ".Filesystem" or (args[0] == UDISKS + ".Block" and path in blocks):
            blocks.setdefault(path, {}).update(args[1])
            if "MountPoints" in args[1]:
                fs(path)

    def on_udisks_added(_path, args):
        obj, ifaces = args
        if UDISKS + ".Filesystem" in ifaces:
            blocks[obj] = {**ifaces.get(UDISKS + ".Block", {}), **ifaces[UDISKS + ".Filesystem"]}
            fs(obj)

    def on_udisks_removed(_path, args):
        obj, ifaces = args
        if UDISKS + ".Filesystem" in ifaces and obj in blocks:
            blocks.pop(obj)
            disks.removed(obj)

    subscribe(UDISKS, PROPS, "PropertiesChanged", None, on_udisks_props)
    subscribe(UDISKS, OBJMGR, "InterfacesAdded", "/org/freedesktop/UDisks2", on_udisks_added)
    subscribe(UDISKS, OBJMGR, "InterfacesRemoved", "/org/freedesktop/UDisks2", on_udisks_removed)

    # --- udev: USB ---
    usb = dev_links.Usb(send)
    try:
        gi.require_version("GUdev", "1.0")
        from gi.repository import GUdev
        udev = GUdev.Client.new(["usb/usb_device"])

        def usb_event(action, d, first=False):
            props = {k: d.get_property(k) or "" for k in d.get_property_keys()}
            usb.uevent(action, d.get_sysfs_path(), props, d.get_sysfs_attr("bDeviceClass") == "09", first)

        for d in udev.query_by_subsystem("usb"):
            if d.get_devtype() == "usb_device":
                usb_event("add", d, first=True)
        udev.connect("uevent", lambda _c, action, d: usb_event(action, d)
                     if d.get_devtype() == "usb_device" else None)
    except (ValueError, ImportError) as e:
        print(f"devices: no udev for USB: {e}", flush=True)

    # --- timedated ---
    tz = {"zone": zone()}
    send("time.zone", {"zone": tz["zone"]}, "state")

    def on_time(_path, args):
        z = args[1].get("Timezone") or zone()
        if args[0] == TIMEDATE and z and z != tz["zone"]:
            tz["zone"] = z
            send("time.zone", {"zone": z}, "state")

    subscribe(TIMEDATE, PROPS, "PropertiesChanged", "/org/freedesktop/timedate1", on_time)

    # --- power-profiles-daemon: Game mode and Low power ---
    modes = dev_modes.Modes(send)
    profile = get_all(PPD, PPD_PATH, PPD).get("ActiveProfile")
    if profile is None:
        print("devices: no power-profiles-daemon: no gamemode or lowpower", flush=True)
    else:
        modes.profile(profile)
        subscribe(PPD, PROPS, "PropertiesChanged", PPD_PATH,
                  lambda _p, args: "ActiveProfile" in args[1] and modes.profile(args[1]["ActiveProfile"]))

    # --- the sound output ---
    audio = dev_audio.Audio(send)
    volume = dev_volume.Volume(send)
    pending = {"id": 0}

    def read_audio():
        pending["id"] = 0
        default, sinks = dev_audio.read()
        audio.update(default, sinks)
        volume.update(default, sinks)
        return False

    def follow_pactl():
        try:
            proc = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    text=True)
        except OSError as e:
            print(f"devices: no pactl: {e}", flush=True)
            return False
        read_audio()

        def on_line(src, cond):
            line = src.readline() if cond & GLib.IO_IN else ""
            if not line:
                proc.wait()
                GLib.timeout_add_seconds(PACTL_RETRY_S, follow_pactl)
                return False
            if dev_audio.relevant(line) and not pending["id"]:
                pending["id"] = GLib.timeout_add(AUDIO_SETTLE_MS, read_audio)
            return True

        GLib.io_add_watch(proc.stdout, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, on_line)
        return False

    follow_pactl()

    # --- disk space: disk.low, every CHECK_S in this loop (no timer or process of its own) ---
    disks = dev_disk.Disks(send)
    disks.check()
    GLib.timeout_add_seconds(dev_disk.CHECK_S, lambda: disks.check() or True)
    # --- sunrise and sunset: the wall clock once a minute (dev_sun.py), in the zone timedated tells ---
    sun = dev_sun.Sun(send, lambda: tz["zone"])
    GLib.timeout_add_seconds(60, lambda: sun.tick(time.time()) or True)
    print(f"devices: following for {directory}", flush=True)
    GLib.MainLoop().run()


def main():
    ap = argparse.ArgumentParser(description="Devices on the signal bus")
    ap.add_argument("--dir", default=None)
    args = ap.parse_args()
    try:
        run(args.dir or wire.runtime_dir())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
