"""Where this computer is, from GeoClue (the system's location service, org.freedesktop.GeoClue2), read once (#5994).

It works the place out from the Wi-Fi networks around, which it asks of an outside service (service() below), and gives a
guess by the network address meanwhile, or alone where there is no Wi-Fi: that may be a city off, and its accuracy says so.
So only here.py calls this, once the user has said yes.

GeoClue (2.8.2) refuses everyone until the user's session has an agent, also those its configuration allows. GNOME has one
of its own; elsewhere it is the one that comes with GeoClue, which no one starts under Hyprland. While an agent runs, GeoClue
lets any program outside a sandbox ask without a question, so it isn't left running: it is started for the lookup and
ended with it. One the user has running already stays (a second one ends by itself).
"""
import configparser
import math
import os
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

import fetch

NAME = "org.freedesktop.GeoClue2"
DESKTOP_ID = "nightdrive-maps"
EXACT = 8               # GClueAccuracyLevel: as near as it can
AGENT = "/usr/libexec/geoclue-2.0/demos/agent"
AGENT_ENV = "MAPS_GEOCLUE_AGENT"        # another in its place, "" for none (the tests)
CONF = Path("/etc/geoclue")
START = 12              # s for GeoClue to start, its agent to come and the lookup to be let through
TOTAL = 20              # s for an answer
BETTER = 6              # s for a better one after each: the guess by the address comes first, the Wi-Fi's a scan later
GOOD = 100              # m: nothing better is worth waiting for
SERVICES = {"api.beacondb.net": "BeaconDB", "api.positon.xyz": "Positon", "www.googleapis.com": "Google"}


def service(conf=CONF):
    """Whose service GeoClue asks about the networks, for the question: BeaconDB unless the machine's settings say another"""
    c = configparser.ConfigParser(interpolation=None, strict=False)
    for f in [conf / "geoclue.conf", *sorted(conf.glob("conf.d/*.conf"))]:
        try:
            c.read(f)
        except (configparser.Error, UnicodeDecodeError):
            pass
    host = urlsplit(c.get("wifi", "url", fallback="")).hostname or "api.beacondb.net"
    return SERVICES.get(host, host)


def modem(net=Path("/sys/class/net")):
    """Whether there is a mobile modem: its cell is then sent with the networks"""
    return any(net.glob("ww*"))


def _agent():
    path = os.environ.get(AGENT_ENV, AGENT)
    if not path or not os.access(path, os.X_OK):
        return None
    # Ended with this process too, however it ends (the window stops a lookup it no longer needs)
    return subprocess.Popen(["setpriv", "--pdeathsig", "TERM", path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def locate():
    """{lat, lng, accuracy (m)}, the best that came; fetch.Error says why there is none. Never prints what it got."""
    try:
        import gi
        gi.require_version("Gio", "2.0")
        from gi.repository import Gio, GLib
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    except Exception as e:      # no PyGObject, no system bus: GLib.Error has no name before gi loads
        raise fetch.Error("The system's location service (GeoClue) can't be reached.") from e
    agent = _agent()
    try:
        return _ask(bus, Gio, GLib)
    except GLib.Error as e:
        kind = Gio.DBusError.get_remote_error(e) or ""
        if kind.endswith(".ServiceUnknown"):
            raise fetch.Error("GeoClue, which finds where a computer is, isn't installed: sudo dnf install geoclue2") from e
        if kind.endswith(".AccessDenied"):
            raise fetch.Error("GeoClue, the system's location service, doesn't let Maps ask.") from e
        raise fetch.Error("GeoClue, the system's location service, didn't answer.") from e
    finally:
        if agent:
            agent.terminate()
            agent.wait()


def _ask(bus, Gio, GLib):
    def call(path, interface, method, args=None):
        return bus.call_sync(NAME, path, interface, method, args, None, Gio.DBusCallFlags.NONE, START * 1000, None)

    # Starts GeoClue where it isn't running, and waits for the agent
    client, = call("/org/freedesktop/GeoClue2/Manager", NAME + ".Manager", "GetClient").unpack()
    best, came = None, 0
    began = time.monotonic()
    loop = GLib.MainLoop()

    def updated(_bus, _sender, _path, _interface, _signal, given):
        nonlocal best, came
        try:
            at = call(given.unpack()[1], "org.freedesktop.DBus.Properties", "GetAll", GLib.Variant("(s)", (NAME + ".Location",))).unpack()[0]
        except GLib.Error:
            return              # gone already, for a newer one
        new = {"lat": at["Latitude"], "lng": at["Longitude"], "accuracy": at["Accuracy"]}
        if not all(math.isfinite(v) for v in new.values()) or abs(new["lat"]) > 90 or abs(new["lng"]) > 180 or new["accuracy"] < 0:
            return
        if best is None or new["accuracy"] < best["accuracy"]:
            best, came = new, time.monotonic()
        if best["accuracy"] <= GOOD:
            loop.quit()

    def enough():
        now = time.monotonic()
        if now - began > TOTAL or best and now - came > BETTER:
            loop.quit()
        return True
    heard = bus.signal_subscribe(NAME, NAME + ".Client", "LocationUpdated", client, None, Gio.DBusSignalFlags.NONE, updated)
    clock = GLib.timeout_add(250, enough)
    try:
        for name, value in (("DesktopId", GLib.Variant("s", DESKTOP_ID)), ("RequestedAccuracyLevel", GLib.Variant("u", EXACT))):
            call(client, "org.freedesktop.DBus.Properties", "Set", GLib.Variant("(ssv)", (NAME + ".Client", name, value)))
        call(client, NAME + ".Client", "Start")
        loop.run()
    finally:
        GLib.source_remove(clock)
        bus.signal_unsubscribe(heard)
        try:
            call(client, NAME + ".Client", "Stop")
        except GLib.Error:
            pass
    if not best:
        raise fetch.Error("Where this computer is couldn't be found.")
    return best
