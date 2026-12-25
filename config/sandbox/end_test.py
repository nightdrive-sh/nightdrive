#!/usr/bin/env python3
"""How a sandbox's desktop ends before its container goes (#5986, `end`): run with `.github/ci/check.py --test
config/sandbox/end_test.py`. The processes are the test's own, and a fake ps tells the script their names: it sees and
ends nothing else. On a machine itself it must do nothing."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

END = Path(__file__).resolve().parent / "end"
BOX, SYSTEMD = "/run/.containerenv", "/run/systemd/system"

# Writes its name down once it is asked to end, and goes SLOW s later (never, when that is negative)
PROCESS = """
import signal, sys, time
name, slow, log = sys.argv[1], float(sys.argv[2]), sys.argv[3]
def term(*_):
    if slow < 0:
        return
    time.sleep(slow)
    open(log, "a").write(name + "\\n")
    sys.exit(0)
signal.signal(signal.SIGTERM, term)
print("ready", flush=True)
while True:
    time.sleep(0.05)
"""

PS = """#!{python}
import os
for line in open({table!r}):
    pid, name = line.split()
    try:
        stat = open(f"/proc/{{pid}}/stat").read().rsplit(")", 1)[1].split()[0]
    except OSError:
        continue
    print(pid, 1, stat, name)
"""


@unittest.skipUnless(shutil.which("bash") and os.path.isdir("/proc/self"), "needs bash and /proc")
class End(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.log = self.dir / "log"
        self.log.write_text("")
        (self.dir / "bin").mkdir()
        self.fake("ps", PS.format(python=sys.executable, table=str(self.dir / "table")))
        self.fake("systemctl", f"#!/bin/sh\necho \"systemctl $*\" >> {self.log}\n")

    def fake(self, name, text):
        f = self.dir / "bin" / name
        f.write_text(text)
        f.chmod(0o755)

    def end(self, *processes, systemd=False):
        """The script over `processes` (name, slow), in the order they are listed; how long it took"""
        started = []
        for name, slow in processes:
            p = subprocess.Popen([sys.executable, "-I", "-c", PROCESS, name, str(slow), str(self.log)],
                                 stdout=subprocess.PIPE, text=True)
            self.addCleanup(p.stdout.close)
            self.addCleanup(p.wait)
            self.addCleanup(p.kill)
            p.stdout.readline()
            started.append(p)
        (self.dir / "table").write_text("".join(f"{p.pid} {n}\n" for p, (n, _) in zip(started, processes)))
        script = END.read_text()
        for path, there in ((BOX, True), (SYSTEMD, systemd)):
            self.assertIn(path, script)
            script = script.replace(path, str(self.dir if there else self.dir / "none"))
        t = time.monotonic()
        r = subprocess.run(["bash", "-s"], input=script, capture_output=True, text=True, timeout=30,
                           env={"PATH": f"{self.dir / 'bin'}:{os.environ['PATH']}"})
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.left = [n for p, (n, _) in zip(started, processes) if p.poll() is None]
        return time.monotonic() - t

    def test_each_waits_for_the_one_before_it(self):
        # Slow enough that one that isn't waited for would come after the next
        self.end(("kwin_wayland", 0), ("Hyprland", 0.4), ("qs", 0.5), ("foot", 0))
        self.assertEqual(self.log.read_text().split(), ["foot", "qs", "Hyprland", "kwin_wayland"])

    def test_what_the_container_lives_by_is_left(self):
        keep = ("podman-init", "sleep", "dbus-daemon", "start-hyprland")
        self.end(*((n, 0) for n in keep), ("Hyprland", 0))
        self.assertEqual(self.left, list(keep))

    def test_one_that_doesnt_go_isnt_waited_for_long(self):
        self.assertLess(self.end(("qs", -1), ("Hyprland", 0), ("kwin_wayland", 0)), 8)
        self.assertEqual(self.log.read_text().split(), ["Hyprland", "kwin_wayland"])

    def test_crashs_services_are_ended_by_their_systemd(self):
        self.end(("Hyprland", 0), systemd=True)
        self.assertEqual(self.log.read_text().splitlines(), ["systemctl stop user@1000.service", "Hyprland"])

    @unittest.skipIf(os.path.exists(BOX), "in a container")
    def test_nothing_outside_a_container(self):
        (self.dir / "table").write_text("")
        r = subprocess.run(["bash", "-s"], input=END.read_text(), capture_output=True, text=True, timeout=30,
                           env={"PATH": f"{self.dir / 'bin'}:{os.environ['PATH']}"})
        self.assertEqual((r.returncode, self.log.read_text()), (2, ""))


if __name__ == "__main__":
    unittest.main()
