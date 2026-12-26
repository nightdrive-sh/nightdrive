#!/usr/bin/env python3
"""Nightdrive's own Sleep has the sessions' snapshot on the Hub before it sleeps, and never waits for one that can't get
there (#6081): the real hypr/scripts/power against a Companion with made-up sessions, a Hub in memory and a systemctl
that only notes when it was asked, in a runtime folder of their own (no signal bus there).

    .github/ci/check.py --test config/companion/lib/sleepsave_test.py
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
import calendarcopy  # noqa: E402
import netstate  # noqa: E402
import sleepsave  # noqa: E402
import snapshot  # noqa: E402
import state  # noqa: E402
import testhub  # noqa: E402  (config/hub/lib, on the path through snapshot)

POWER = LIB.parents[1] / "hypr/scripts/power"
UP, ASLEEP, LOCAL = 70, 10, 50      # NetworkManager's states (netstate.py)


class SleepTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "bin").mkdir()
        (self.dir / "nightdrive").mkdir()
        self.slept = self.dir / "slept"
        (self.dir / "bin/systemctl").write_text(f'#!/bin/sh\necho "$@" > "{self.slept}"\ndate +%s.%N >> "{self.slept}"\n')
        (self.dir / "bin/systemctl").chmod(0o755)
        self.hub = testhub.TestHub()
        self.addCleanup(self.hub.stop)
        self.cfg = {"url": self.hub.url}
        self.state = self.companion()
        self.path = self.dir / "nightdrive/companion-sleep.sock"
        srv = sleepsave.serve(self.state.save, str(self.path))
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

    def companion(self):
        """A State with the demo's sessions, but the real writer to the Hub in memory. Its loop looks when woken."""
        s = state.State(demo=True)
        s.snapshot = snapshot.Writer(name="desk", config=lambda: self.cfg, pressing=snapshot.pressing, gone=s._offline)
        s.sessions = mock.Mock(blind=False)
        s.sessions.look.return_value = [{"id": "0xa1", "state": "working"}]
        s.network.heard(UP)
        threading.Thread(target=s.loop, daemon=True).start()
        self.assertTrue(self.wait_for(lambda: self.on_hub() == ["working"]), "the ordinary write")
        return s

    def on_hub(self):
        body = self.hub.live("companion").get("desk/sessions.json")
        return [x["state"] for x in json.loads(body)["sessions"]] if body else None

    def wait_for(self, check, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if check():
                return True
            time.sleep(0.02)
        return False

    def sleep(self):
        """`power sleep`: the seconds until systemctl was asked"""
        at = time.time()
        subprocess.run([str(POWER), "sleep"], check=True, timeout=20, env={
            "PATH": f"{self.dir / 'bin'}:/usr/bin:/bin", "XDG_RUNTIME_DIR": str(self.dir), "HOME": str(self.dir)})
        what, when = self.slept.read_text().split("\n")[:2]
        self.assertEqual(what, "suspend")
        return float(when) - at

    def test_saved_before_the_sleep(self):
        self.state.sessions.look.return_value = [{"id": "0xa1", "state": "waiting"}]
        self.assertLess(self.sleep(), 1.5)
        self.assertEqual(self.on_hub(), ["waiting"])        # nothing woke the loop but Sleep: from its own look
        # logind's word of the sleep comes next: it is on the Hub already, and nothing is written again
        with mock.patch.object(self.state.snapshot, "flush", side_effect=AssertionError("written twice")):
            self.state.before_sleep()

    def test_no_hub(self):
        self.cfg = None
        self.assertLess(self.sleep(), 0.5)

    def test_no_network(self):
        for gone in (LOCAL, ASLEEP):
            self.routed(False)
            self.state.network.heard(gone)
            with mock.patch.object(self.state.snapshot, "write", side_effect=AssertionError("written")):
                self.assertLess(self.sleep(), 0.5)

    def routed(self, there):
        """The kernel's default route: with one, LOCAL is a network that NetworkManager didn't make"""
        p = mock.patch.object(netstate, "default_route", lambda: there)
        p.start()
        self.addCleanup(p.stop)

    def test_a_network_that_is_not_networkmanagers(self):
        self.routed(True)
        self.state.network.heard(LOCAL)
        self.state.sessions.look.return_value = [{"id": "0xa1", "state": "waiting"}]
        self.sleep()
        self.assertEqual(self.on_hub(), ["waiting"])

    def test_the_kernels_routes(self):
        head = "Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\n"
        lan = "wld0\t0001A8C0\t00000000\t0001\t0\t0\t600\t00FFFFFF\t0\t0\t0\n"
        out = "wld0\t00000000\t0101A8C0\t0003\t0\t0\t600\t00000000\t0\t0\t0\n"
        # the kernel's own "unreachable" default, on lo, is no way out
        none6 = f"{'0' * 32} 00 {'0' * 32} 00 {'0' * 32} ffffffff 00000001 00000000 00200200       lo\n"
        out6 = none6.replace("      lo", "    wld0")
        for v4, v6, there in ((head + lan + out, none6, True), (head + lan, none6, False), (head, out6, True)):
            (self.dir / "route").write_text(v4)
            (self.dir / "ipv6_route").write_text(v6)
            self.assertIs(netstate.default_route(str(self.dir)), there)

    def silent(self):
        """A Hub that takes the connection and never answers"""
        s = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(s.close)
        self.cfg = {"url": "http://127.0.0.1:%d" % s.getsockname()[1]}

    def test_a_hub_that_does_not_answer(self):
        self.silent()
        with mock.patch("builtins.print"):
            took = self.sleep()
            self.assertGreater(took, 1)
            self.assertLess(took, 2.2)
            self.assertTrue(self.wait_for(self.state.snapshot.failing))
            self.assertLess(self.sleep(), 0.5)              # known by now: not tried again for the next one

    def test_companion_not_running(self):
        self.path.unlink()
        self.assertLess(self.sleep(), 0.5)
        socket.socket(socket.AF_UNIX).bind(str(self.path))   # and one that died, its socket left
        self.assertLess(self.sleep(), 0.5)

    def test_a_network_gone_during_the_look_is_not_written_to(self):
        # a lid close, from logind's word of it: the look ends after the Wi-Fi
        def look():
            self.state.network.heard(ASLEEP)
            return [{"id": "0xa1", "state": "waiting"}]
        self.state.sessions.look.side_effect = look
        self.state.calendarcopy = mock.Mock(spec=calendarcopy.Copy)
        copy = self.state.calendarcopy.writer = snapshot.Writer(file="calendar.json", gone=self.state._offline)
        self.state.calendarcopy.flush.side_effect = lambda timeout: time.sleep(0.3) or copy.flush(timeout)
        with mock.patch.object(snapshot.Writer, "write", side_effect=AssertionError("written")) as write:
            self.state.before_sleep()
            time.sleep(0.3)         # nor by the writer's own thread, which the look woke
            write.assert_not_called()
        # awake again: what changed goes at once, not a minute after a failure
        self.state.sessions.look.side_effect = None
        self.state.sessions.look.return_value = [{"id": "0xa1", "state": "waiting"}]
        self.state.snapshot.written_at = 0
        self.state.network.heard(UP)
        self.assertTrue(self.wait_for(lambda: self.on_hub() == ["waiting"]))

    def test_a_shutdown_writes_as_before(self):
        self.state.network.heard(LOCAL)
        self.state.sessions.look.return_value = [{"id": "0xa1", "state": "waiting"}]
        self.state.before_sleep(sleep=False)
        self.assertEqual(self.on_hub(), ["waiting"])


if __name__ == "__main__":
    unittest.main()
