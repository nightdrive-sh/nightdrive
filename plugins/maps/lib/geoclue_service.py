#!/usr/bin/env python3
"""A made-up GeoClue on a bus of its own, for the tests and the pictures: no test asks the real one, whose answer is where the user
is (#5994). As the real one it lets nobody start without a DesktopId, and tells each location by a signal.

  geoclue_service.py LAT,LNG,ACCURACY[/LAT,LNG,ACCURACY…] CMD…    runs CMD with it as the system bus; "" never knows, "deny" refuses
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# A bus where anyone may own any name, as the session's
BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-BUS Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:path=%s</listen><auth>EXTERNAL</auth>
<policy context="default"><allow send_destination="*" eavesdrop="false"/><allow own="*"/><allow receive_sender="*"/></policy></busconfig>"""
XML = """<node>
<interface name="org.freedesktop.GeoClue2.Manager"><method name="GetClient"><arg type="o" direction="out"/></method></interface>
<interface name="org.freedesktop.GeoClue2.Client"><method name="Start"/><method name="Stop"/>
  <property name="DesktopId" type="s" access="readwrite"/><property name="RequestedAccuracyLevel" type="u" access="readwrite"/>
  <signal name="LocationUpdated"><arg type="o"/><arg type="o"/></signal></interface>
<interface name="org.freedesktop.GeoClue2.Location"><property name="Latitude" type="d" access="read"/>
  <property name="Longitude" type="d" access="read"/><property name="Accuracy" type="d" access="read"/></interface></node>"""
NAME, CLIENT = "org.freedesktop.GeoClue2", "/org/freedesktop/GeoClue2/Client/1"


def serve(answers, log):
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    manager, client, location = Gio.DBusNodeInfo.new_for_xml(XML).interfaces
    given = {}

    def note(what):
        with open(log, "a") as f:
            f.write(what + "\n")

    def tell(n):
        if Path(log).with_name("hold").exists():
            return True         # again in a moment
        bus.emit_signal(None, CLIENT, client.name, "LocationUpdated", GLib.Variant("(oo)", ("/", f"{CLIENT}/Location/{n}")))
        return False

    def called(_bus, _sender, _path, _interface, method, _args, answer):
        note(method)
        if method == "GetClient":
            answer.return_value(GLib.Variant("(o)", (CLIENT,)))
            return
        if method == "Start" and (answers == "deny" or not given.get("DesktopId")):
            answer.return_dbus_error("org.freedesktop.DBus.Error.AccessDenied", "disallowed, no agent for UID 1000")
            return
        answer.return_value(None)
        for n in range(len(answers) if method == "Start" else 0):
            GLib.timeout_add(100 + 300 * n, tell, n)

    def put(_bus, _sender, _path, _interface, name, value):
        given[name] = value.unpack()
        note(f"{name}={given[name]}")
        return True
    bus.register_object("/org/freedesktop/GeoClue2/Manager", manager, called, None, None)
    bus.register_object(CLIENT, client, called, lambda *a: GLib.Variant("s", ""), put)
    for n, at in enumerate(answers if answers != "deny" else []):
        bus.register_object(f"{CLIENT}/Location/{n}", location, None,
                            lambda _b, _s, _p, _i, name, at=at: GLib.Variant("d", at[["Latitude", "Longitude", "Accuracy"].index(name)]), None)
    Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.NONE, lambda *_: print("ready", flush=True), None)
    GLib.MainLoop().run()


class Service:
    """The bus and the service, until close(). env: what who asks is run with. asked(): the calls that came.
    hold: it is asked and tells nothing until release(), so a test has its turn while the answer is on its way, however slow the machine"""
    def __init__(self, answers=(), hold=False):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.log = d / "log"
        if hold:
            (d / "hold").touch()
        (d / "bus.conf").write_text(BUS % (d / "bus"))
        self.env = {"DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={d / 'bus'}", "MAPS_GEOCLUE_AGENT": ""}
        self.bus = subprocess.Popen(["dbus-daemon", f"--config-file={d / 'bus.conf'}", "--nofork", "--print-address"], stdout=subprocess.PIPE, text=True)
        self.bus.stdout.readline()
        words = answers if isinstance(answers, str) else "/".join(",".join(map(str, a)) for a in answers)
        self.own = subprocess.Popen([sys.executable, __file__, "--serve", words, str(self.log)], env={**os.environ, **self.env}, stdout=subprocess.PIPE, text=True)
        self.own.stdout.readline()

    def asked(self):
        return self.log.read_text().split("\n")[:-1] if self.log.exists() else []

    def release(self):
        self.log.with_name("hold").unlink()

    def close(self):
        for p in (self.own, self.bus):
            p.terminate()
            p.wait()
            p.stdout.close()
        self.tmp.cleanup()


def read(words):
    return words if words == "deny" else [tuple(float(v) for v in a.split(",")) for a in words.split("/") if a]


if __name__ == "__main__":
    if sys.argv[1] == "--serve":
        serve(read(sys.argv[2]), sys.argv[3])
    else:
        made = Service(read(sys.argv[1]))
        try:
            sys.exit(subprocess.run(sys.argv[2:], env={**os.environ, **made.env}).returncode)
        finally:
            made.close()
