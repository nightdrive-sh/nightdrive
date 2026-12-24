#!/usr/bin/python3 -I
"""Devices on the signal bus (Dashboard #3747 › Luettelo, #3758): nightdrive-signals-devices.service runs it.

  devices.py [--dir DIR]     DIR: the bus's sockets (wire.runtime_dir() unless given: the tests' and a worktree's own)

What it follows, each by its own signals, never by polling but the disks (devices.json has each signal's data):
  UPower      battery.low, battery.full, battery.level, power.ac (state)            dev_power.py
              device.battery_low: a mouse's, a keyboard's, headphones'                 dev_battery.py
  sysfs       battery.charger_weak, read at UPower's changes, and every 10 s while one
              may be too weak                                                          dev_charger.py
  BlueZ       bluetooth.connected / disconnected                                    dev_links.py, dev_bus.py
  udev        usb.added / removed                                                   dev_links.py
  UDisks2     storage.mounted / unmounted                                           dev_links.py, dev_bus.py
  pactl       audio.output (state), from `pactl subscribe`                          dev_audio.py
              audio.volume, audio.muted (state) per sink, from the same reads          dev_volume.py
  timedated   time.zone (state)
  the clock   sun.rise, sun.set at the time zone's city, ticked once a minute            dev_sun.py
  ppd         gamemode, lowpower (state), from the power profile                    dev_modes.py
  statvfs     disk.low, every 10 min (/ and the home folder's disk)                 dev_disk.py

A service that isn't there (no Bluetooth, no UDisks2) is left out; the rest work. Sending never waits (a datagram),
and a bus that isn't running loses an event; a state goes again once it is back (sender.py).
"""
import argparse, functools, os, subprocess, sys, time, types

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import wire  # noqa: E402
import sender  # noqa: E402
import dev_audio, dev_battery_watch, dev_bus, dev_charger, dev_disk, dev_links, dev_modes, dev_power, dev_sun, dev_volume  # noqa: E402

UPOWER, UPOWER_PATH = "org.freedesktop.UPower", "/org/freedesktop/UPower"
TIMEDATE = "org.freedesktop.timedate1"
PPD, PPD_PATH = "org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles"
PROPS, OBJMGR = "org.freedesktop.DBus.Properties", "org.freedesktop.DBus.ObjectManager"
AUDIO_SETTLE_MS = 300      # a burst of pactl's events (a Bluetooth device arriving) is read once, after it
PACTL_RETRY_S = 5          # PipeWire restarted: `pactl subscribe` again after this
UPOWER_BATTERY = 2         # UPower's Device.Type


# The sensors' shared sender (sender.py): a state the bus missed while away goes again once it is back (#3801)
Sender = functools.partial(sender.Sender, src="devices")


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
                          p.get("ChargeEndThreshold", 0) if p.get("ChargeThresholdEnabled", True) else 0, first, weak.weak)

    weak = dev_charger.Charger(send, lambda s, again: GLib.timeout_add_seconds(s, again), turned=battery_props)

    def on_upower(path, args):
        if battery and path in (UPOWER_PATH, battery):
            weak.changed()
        if path == UPOWER_PATH and "OnBattery" in args[1]:
            power.on_battery(bool(args[1]["OnBattery"]))
            arm()
        elif path == battery and {"Percentage", "State"} & set(args[1]):
            battery_props()

    subscribe(UPOWER, PROPS, "PropertiesChanged", None, on_upower)
    if battery:
        weak.changed(first=True)      # first: battery_props goes by it
        battery_props(first=True)
    dev_battery_watch.Watch(send, call, get_all, subscribe)

    # --- BlueZ and UDisks2: dev_bus.py, apart so the tests drive it with a fake bus ---
    dbus = types.SimpleNamespace(managed=managed, get_all=get_all, subscribe=subscribe)
    dev_bus.bluez(send, dbus)
    dev_bus.udisks(send, dbus)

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
            proc = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as e:
            print(f"devices: no pactl: {e}", flush=True)
            return False
        read_audio()
        reader = dev_audio.Lines(proc.stdout.fileno())

        def on_lines(_fd, _cond):
            # Every line that came, not one a wake-up: a burst's later lines would wait in a buffer (#4682)
            lines = reader.read()
            if lines is None:
                proc.stdout.close()
                proc.wait()
                GLib.timeout_add_seconds(PACTL_RETRY_S, follow_pactl)
                return False
            if any(dev_audio.relevant(line) for line in lines) and not pending["id"]:
                pending["id"] = GLib.timeout_add(AUDIO_SETTLE_MS, read_audio)
            return True

        GLib.io_add_watch(proc.stdout.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, on_lines)
        return False

    follow_pactl()

    # --- disk space: disk.low, every CHECK_S in this loop (no timer or process of its own) ---
    # Its own name: run()'s locals live as long as its closures, and one bound twice gave UDisks2's handlers this
    # object instead of dev_links.Storage, so storage.* never went (#4682; devices_test.py checks no name is reused)
    space = dev_disk.Disks(send)
    space.check()
    GLib.timeout_add_seconds(dev_disk.CHECK_S, lambda: space.check() or True)
    # --- sunrise and sunset: the wall clock once a minute (dev_sun.py), in the zone timedated tells ---
    sun = dev_sun.Sun(send, lambda: tz["zone"], path=os.path.join(directory, dev_sun.SENT_FILE))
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
