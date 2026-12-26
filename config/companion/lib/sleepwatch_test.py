#!/usr/bin/env python3
"""The sleep inhibitor (sleepwatch.py) against a made-up logind and NetworkManager on a system bus of their own: it is
given back once the snapshot is written or the network is gone, whichever is first (#6081), and taken again after a wake
though logind refuses it at first (#6080)."""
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
<signal name="PrepareForSleep"><arg type="b"/></signal><signal name="PrepareForShutdown"><arg type="b"/></signal>
</interface><interface name="org.freedesktop.NetworkManager"><property name="State" type="u" access="read"/>
<signal name="StateChanged"><arg type="u"/></signal></interface></node>"""
HOLD = 1            # seconds, for sleepwatch.HOLD: the tests take less time
UP, ASLEEP, OFF = 70, 10, 20     # NetworkManager's states: a network, a sleep's, none
# The program under test: only the snapshot is made up, which takes the seconds given, one after another (0 at the end)
WATCH = """import sys, time
sys.path.insert(0, sys.argv[1])
import netstate, sleepwatch
sleepwatch.HOLD = float(sys.argv[2])
takes = [float(x) for x in sys.argv[3:]]
def before(sleep):
    print("before" if sleep else "before shutdown", flush=True)
    time.sleep(takes.pop(0) if takes else 0)
    print("written", flush=True)
net = netstate.Network()
heard = net.heard
def told(state):
    heard(state)
    if state is not None:       # None: NetworkManager isn't there, as at first
        print("network", state, flush=True)
net.heard = told
sleepwatch.start(before, lambda: True, net)
time.sleep(120)"""


def serve():
    """The made-up logind: "sleep", "wake N" (then N refusals), "shutdown" on its stdin; what happens to the inhibitor on
    its stdout. "sleep S" and "net S" have NetworkManager's state change to S too, which is there from the first "net"."""
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    manager, network = Gio.DBusNodeInfo.new_for_xml(XML).interfaces
    left = {"refuse": 0, "net": 0}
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
        what, number = words[0], int(words[1]) if words[1:] else None
        if what == "wake":
            left["refuse"] = number
        if what != "net":
            bus.emit_signal(None, "/org/freedesktop/login1", manager.name,
                            "PrepareForShutdown" if what == "shutdown" else "PrepareForSleep",
                            GLib.Variant("(b)", (what != "wake",)))
        if what != "wake" and number is not None:
            there, left["net"] = left["net"], number
            bus.emit_signal(None, "/org/freedesktop/NetworkManager", network.name, "StateChanged",
                            GLib.Variant("(u)", (number,)))
            if not there:
                Gio.bus_own_name_on_connection(bus, network.name, Gio.BusNameOwnerFlags.NONE, None, None)
        return True

    bus.register_object("/org/freedesktop/login1", manager, called, None, None)
    bus.register_object("/org/freedesktop/NetworkManager", network, None,
                        lambda *_: GLib.Variant("u", left["net"]), None)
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

    def start(self, *takes, net=None):
        """The program under test, its snapshots taking `takes` seconds; net: NetworkManager's state, None without it"""
        self.watch = self.program(sys.executable, "-c", WATCH, str(LIB), str(HOLD), *map(str, takes))
        self.expect("taken")
        if net is not None:
            self.tell(f"net {net}")
            self.said(f"network {net}")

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

    def said(self, *lines):
        self.assertEqual([self.line(self.watch) for _ in lines], list(lines))

    def released_in(self, what):
        """Seconds from telling it `what` until the inhibitor is given back"""
        at = time.monotonic()
        self.tell(what)
        self.expect("released")
        return time.monotonic() - at

    def tell(self, what):
        self.logind.stdin.write(f"{what}\n".encode())

    def test_given_back_once_the_snapshot_is_written(self):
        self.start(0.5)
        self.assertGreaterEqual(self.released_in("sleep"), 0.5)
        self.said("before", "written")

    def test_the_network_goes_with_the_sleep(self):
        # a lid close: NetworkManager acts on the same signal, and the write hangs. It was held logind's whole 5 s
        self.start(30, net=UP)
        self.assertLess(self.released_in(f"sleep {ASLEEP}"), 1)

    def test_no_network_before_the_sleep(self):
        self.start(30, net=UP)
        self.tell(f"net {OFF}")
        self.said(f"network {OFF}")
        self.assertLess(self.released_in("sleep"), 1)
        self.tell("wake 0")
        self.expect("taken")
        self.tell("sleep")
        self.expect("released")
        self.assertFalse(select.select([self.watch.stdout], [], [], 0.3)[0], "nothing was written without a network")

    def test_a_network_lost_awake_keeps_the_inhibitor(self):
        self.start(net=UP)
        self.tell(f"net {OFF}")
        self.said(f"network {OFF}")
        self.assertFalse(select.select([self.logind.stdout], [], [], 0.5)[0])

    def test_nobody_tells_of_the_network(self):
        # no NetworkManager, and the Hub doesn't answer: HOLD, and not logind's 5 s
        self.start(30)
        took = self.released_in("sleep")
        self.assertGreater(took, HOLD * 0.8)
        self.assertLess(took, HOLD + 1.5)

    def test_a_shutdown_waits_for_the_snapshot(self):
        # past HOLD, and whatever NetworkManager says: its network is there until the services have ended
        self.start(HOLD * 1.8, net=UP)
        self.assertGreaterEqual(self.released_in(f"shutdown {OFF}"), HOLD * 1.8)
        # each in its own thread: what the network's says may come between
        self.assertEqual({self.line(self.watch) for _ in range(3)}, {"before shutdown", f"network {OFF}", "written"})

    def test_a_write_from_the_last_sleep_ends_in_the_next(self):
        self.start(HOLD * 1.5, 30)
        self.tell("sleep")
        self.expect("released")             # after HOLD
        self.tell("wake 0")
        self.expect("taken")
        at = time.monotonic()
        self.tell("sleep")                  # the first write ends half a HOLD into this one, which has a write of its own
        self.expect("released")
        self.assertGreater(time.monotonic() - at, HOLD * 0.8)

    def test_refused_after_a_wake_it_is_taken_soon(self):
        self.start()
        self.tell("sleep")
        self.expect("released")
        self.said("before", "written")
        woke = time.monotonic()
        self.tell("wake 2")
        self.expect("refused", "refused", "taken")
        self.assertLess(time.monotonic() - woke, 20, "not only at the next look, a minute later")
        self.tell("sleep")
        self.expect("released")
        self.assertEqual(self.line(self.watch), "before", "the next sleep waits, and the refusals weren't logged")

    def test_a_sleep_while_it_is_being_asked_again(self):
        self.start()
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
