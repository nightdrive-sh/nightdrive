"""A session bus of a test's own, for the window's player on it (mpris.py, #5869), asked as hypr/scripts/media asks: by
playerctl."""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
KEYS = ROOT / "config/hypr/scripts/media"
try:
    import gi  # noqa: F401
except ImportError:
    gi = None


@unittest.skipUnless(gi and shutil.which("dbus-daemon") and shutil.which("playerctl"), "needs PyGObject, dbus-daemon and playerctl")
class BusCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="podcasts-bus-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        # A configuration of its own: the session's starts services (playerctld) by their files
        conf = Path(self.dir, "bus.conf")
        conf.write_text('<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" '
                        '"http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd"><busconfig><type>session</type>'
                        '<listen>unix:path=%s/bus</listen><policy context="default"><allow send_destination="*" eavesdrop="true"/>'
                        '<allow eavesdrop="true"/><allow own="*"/></policy></busconfig>' % self.dir)
        daemon = subprocess.Popen(["dbus-daemon", "--config-file=%s" % conf, "--nofork", "--print-address=1"], stdout=subprocess.PIPE, text=True)
        self.addCleanup(daemon.stdout.close)
        self.addCleanup(daemon.wait)
        self.addCleanup(daemon.terminate)
        self.address = daemon.stdout.readline().strip()
        self.env = {**os.environ, "HOME": self.dir, "DBUS_SESSION_BUS_ADDRESS": self.address}

    def ctl(self, *args):
        r = subprocess.run(["playerctl", *args], env=self.env, capture_output=True, text=True, timeout=30)
        return r.stdout.strip()

    def key(self, name):
        subprocess.run(["bash", str(KEYS), name], env=self.env, check=False, timeout=30)

    def wait(self, test, seconds=30):
        end = time.monotonic() + seconds
        while not (got := test()) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertTrue(got)
        return got
