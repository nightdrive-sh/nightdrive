#!/usr/bin/env python3
"""The sleep inhibitor (sleepwatch.py) against a made-up logind on a system bus of its own: it is given back once the
snapshot is written, and taken again after a wake though logind refuses it at first (#6080)."""
import importlib.util
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parent
BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-BUS Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:path=%s</listen><auth>EXTERNAL</auth>
<policy context="default"><allow send_destination="*" eavesdrop="false"/><allow own="*"/><allow receive_sender="*"/></policy></busconfig>"""
XML = """<node><interface name="org.freedesktop.login1.Manager">
<method name="Inhibit"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/>
  <arg type="s" direction="in"/><arg type="h" direction="out"/></method>
<signal name="PrepareForSleep"><arg type="b"/></signal></interface></node>"""
# The program under test: only the snapshot is made up
WATCH = """import sys, time
sys.path.insert(0, sys.argv[1])
import sleepwatch
sleepwatch.start(lambda: print("before", flush=True), lambda: True)
time.sleep(120)"""


def serve():
    """The made-up logind: "sleep", "wake N" (then N refusals) on its stdin; what happens to the inhibitor on its stdout."""
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    manager = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
    left = {"refuse": 0}
    # unbuffered: a second line read along with the first would wait unseen, as the loop watches the pipe
    stdin = open(0, "rb", buffering=0, closefd=False)

    def say(what):
        print(what, flush=True)

    def gone(fd, _condition):
        os.close(fd)
        say("released")
        return False

    def called(_bus, _sender, _path, _interface, _method, _args, answer):
        if left["refuse"]:
            left["refuse"] -= 1
            say("refused")
            answer.return_dbus_error("org.freedesktop.login1.OperationInProgress", "already running")
            return
        ours, theirs = os.pipe()
        fds = Gio.UnixFDList.new()
        fds.append(theirs)
        os.close(theirs)
        GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, ours, GLib.IOCondition.HUP, gone)
        say("taken")
        answer.return_value_with_unix_fd_list(GLib.Variant("(h)", (0,)), fds)

    def told(_fd, _condition):
        words = stdin.readline().decode().split()
        if not words:
            return False
        if words[0] == "wake":
            left["refuse"] = int(words[1])
        bus.emit_signal(None, "/org/freedesktop/login1", manager.name, "PrepareForSleep",
                        GLib.Variant("(b)", (words[0] == "sleep",)))
        return True

    bus.register_object("/org/freedesktop/login1", manager, called, None, None)
    GLib.unix_fd_add_full(GLib.PRIORITY_DEFAULT, 0, GLib.IOCondition.IN | GLib.IOCondition.HUP, told)
    Gio.bus_own_name_on_connection(bus, "org.freedesktop.login1", Gio.BusNameOwnerFlags.NONE, lambda *_: say("ready"), None)
    GLib.MainLoop().run()


@unittest.skipUnless(shutil.which("dbus-daemon") and importlib.util.find_spec("gi"), "needs dbus-daemon and python3-gobject")
class Inhibitor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        (d / "bus.conf").write_text(BUS % (d / "bus"))
        self.env = {**os.environ, "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={d / 'bus'}"}
        bus = self.program("dbus-daemon", f"--config-file={d / 'bus.conf'}", "--nofork", "--print-address")
        self.line(bus)
        self.logind = self.program(sys.executable, __file__, "--serve", stdin=subprocess.PIPE)
        self.expect("ready")
        self.watch = self.program(sys.executable, "-c", WATCH, str(LIB))
        self.expect("taken")

    def program(self, *cmd, **more):
        # unbuffered, so that select() tells of every line
        p = subprocess.Popen(cmd, env=self.env, stdout=subprocess.PIPE, bufsize=0, **more)

        def end():
            p.kill()
            p.wait()
            for f in (p.stdin, p.stdout):
                if f:
                    f.close()
        self.addCleanup(end)
        return p

    def line(self, p, seconds=20):
        if not select.select([p.stdout], [], [], seconds)[0]:
            self.fail(f"nothing in {seconds} s")
        return p.stdout.readline().decode().strip()

    def expect(self, *lines):
        self.assertEqual([self.line(self.logind) for _ in lines], list(lines))

    def tell(self, what):
        self.logind.stdin.write(f"{what}\n".encode())

    def test_given_back_once_the_snapshot_is_written(self):
        self.tell("sleep")
        self.expect("released")
        self.assertEqual(self.line(self.watch), "before")

    def test_refused_after_a_wake_it_is_taken_soon(self):
        self.tell("sleep")
        self.expect("released")
        self.assertEqual(self.line(self.watch), "before")
        woke = time.monotonic()
        self.tell("wake 2")
        self.expect("refused", "refused", "taken")
        self.assertLess(time.monotonic() - woke, 20, "not only at the next look, a minute later")
        self.tell("sleep")
        self.expect("released")
        self.assertEqual(self.line(self.watch), "before", "the next sleep waits, and the refusals weren't logged")

    def test_a_sleep_while_it_is_being_asked_again(self):
        self.tell("sleep")
        self.expect("released")
        self.tell("wake 1")
        self.expect("refused")
        self.tell("sleep")
        self.tell("wake 0")
        self.expect("taken")


if __name__ == "__main__":
    if sys.argv[1:] == ["--serve"]:
        serve()
    else:
        unittest.main()
