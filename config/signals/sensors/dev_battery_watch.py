"""Follows UPower's devices for dev_battery.py (#4649), in devices.py's loop: no polling.

A change is read SETTLE_S after the last one: a device that connects comes in pieces (the kernel's driver first, BlueZ's
a moment later, its level after that). Nothing is read while there is no notification server (a login, Quickshell
restarting): a warning sent then would be marked as given and never be seen. Without one for SERVER_WAIT_S it goes on
all the same, as a rule of the user's may want the signal.
"""
import subprocess

import dev_battery

SETTLE_S = 5
SERVER_WAIT_S = 60
RETRY_S = 30            # the bus was away
UPOWER, UPOWER_PATH = "org.freedesktop.UPower", "/org/freedesktop/UPower"
DISPLAY_DEVICE = UPOWER_PATH + "/devices/DisplayDevice"
SERVER = "org.freedesktop.Notifications"
MATTERS = {"Percentage", "State", "BatteryLevel", "IsPresent", "Model", "Serial", "Type", "PowerSupply"}


def clear(tag):
    """The notification and its row (CloseNotification would leave the row: printers/notify.py)."""
    try:
        subprocess.run(["qs", "ipc", "call", "notifications", "removeTag", dev_battery.APP, tag],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"devices: {tag} not taken away: {e}", flush=True)


class Watch:
    """call, get_all and subscribe are devices.py's, on the system bus."""

    def __init__(self, send, call, get_all, subscribe, clear=clear, path=None):
        from gi.repository import Gio, GLib
        self.GLib = GLib
        self.call, self.get_all = call, get_all
        self.batteries = dev_battery.Batteries(send, clear, path)
        self.own = {DISPLAY_DEVICE}      # the computer's own supplies: the battery changes every half a minute
        self.ready = False
        self.timer = 0
        subscribe(UPOWER, "org.freedesktop.DBus.Properties", "PropertiesChanged", None, self.changed)
        subscribe(UPOWER, UPOWER, "DeviceAdded", UPOWER_PATH, lambda _p, _a: self.later())
        self.waited = GLib.timeout_add_seconds(SERVER_WAIT_S, self.no_server)
        Gio.bus_watch_name(Gio.BusType.SESSION, SERVER, Gio.BusNameWatcherFlags.NONE,
                           lambda *_: self.server(True), lambda *_: self.server(False))

    def server(self, there):
        if there and self.waited:
            self.GLib.source_remove(self.waited)
            self.waited = 0
        elif not there and not self.waited:
            self.waited = self.GLib.timeout_add_seconds(SERVER_WAIT_S, self.no_server)
        self.ready = there
        if there:
            self.later()

    def no_server(self):
        self.waited = 0
        self.ready = True
        self.later()
        return False

    def changed(self, path, args):
        if path.startswith(UPOWER_PATH + "/devices/") and path not in self.own and MATTERS & set(args[1]):
            self.later()

    def later(self, seconds=SETTLE_S):
        if self.timer:
            self.GLib.source_remove(self.timer)
        self.timer = self.GLib.timeout_add_seconds(seconds, self.read)

    def read(self):
        self.timer = 0
        if not self.ready:
            return False         # server() reads once it is there
        try:
            paths = self.call(UPOWER, UPOWER_PATH, UPOWER, "EnumerateDevices", None, "(ao)")[0]
        except self.GLib.Error as e:
            print(f"devices: no UPower: {e.message}", flush=True)
            return False
        devices = []
        for path in paths:
            if path in self.own:
                continue
            p = self.get_all(UPOWER, path, UPOWER + ".Device")
            if p.get("PowerSupply"):
                self.own.add(path)
            elif p:
                devices.append(p)
        if not self.batteries.update(devices):
            self.later(RETRY_S)
        return False
