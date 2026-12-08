"""Whose process a pid file names (#4801): an old file's number may be another process's by now, which must neither pass
for the VM nor be killed for it."""
import os
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I leaves the script's folder out
from ctl_testcase import PLUGIN, QEMU, SLEEPER, Ctl  # noqa: E402


class Pid(Ctl):
    def setUp(self):
        super().setUp()
        self.make("a")

    def qemu(self, name, pidfile):
        """A qemu that says PIDFILE is its own, its pid in NAME's file."""
        p = self.popen([QEMU, "-c", SLEEPER, "-pidfile", pidfile, "-serial", "none"], executable=sys.executable)
        with open(self.vm(name, "pid"), "w") as f:
            f.write(f"{p.pid}\n")
        time.sleep(0.2)     # its own command line, not yet this one's
        return p

    def test_a_stranger_is_not_the_vm(self):
        p = self.stranger("a")
        self.assertFalse(self.list()["a"]["running"])
        self.assertEqual(self.ok("states"), "a stopped\n")
        self.ok("kill", "a")
        self.ok("stop", "a")
        self.ok("snapshot", "a", "s1")
        time.sleep(0.2)
        self.assertIsNone(p.poll(), "the user's own process lives")

    def test_start_after_a_crash(self):
        p = self.stranger("a")
        self.ok("start", "a")
        self.assertTrue(self.list()["a"]["running"])
        # The VM that runs doesn't hold its lock
        self.ok("set", "a", "user", "jo")
        self.assertIn("is running", self.fails("delete", "a"))
        # No QMP behind it, so it is its process that is killed
        self.ok("kill", "a")
        self.until(lambda: not self.list()["a"]["running"])
        self.assertIsNone(p.poll())

    def test_another_vms_qemu(self):
        self.make("b")
        p = self.qemu("a", self.vm("b", "pid"))
        self.ok("kill", "a")
        self.assertFalse(self.list()["a"]["running"])
        self.assertIsNone(p.poll())

    def test_its_own_qemu_through_a_symlink(self):
        os.symlink(self.root, self.path("link"))
        self.qemu("a", self.path("link/a/pid"))
        self.assertTrue(self.list()["a"]["running"])

    def test_broken_pid_files(self):
        for text in ("", "0\n", "-1\n", "x\n", "999999999\n"):
            with open(self.vm("a", "pid"), "w") as f:
                f.write(text)
            self.assertEqual(self.ok("states"), "a stopped\n", text)

    def test_the_helpers(self):
        self.stranger("a")
        code = "import sys; sys.path.insert(0, sys.argv[1]); import vmpid; print(vmpid.vm_pid(sys.argv[2]))"

        def pid():
            return int(subprocess.run([sys.executable, "-I", "-c", code, os.path.join(PLUGIN, "lib"), self.vm("a")],
                                      capture_output=True, text=True, check=True).stdout)
        self.assertEqual(pid(), 0)
        p = self.qemu("a", self.vm("a", "pid"))
        self.assertEqual(pid(), p.pid)

    def test_the_bars_icon(self):
        self.write(".config/topbar/scripts/emit", 'emit() { echo "$3"; }\n')

        def icon():
            return subprocess.run([os.path.join(PLUGIN, "status")], cwd=PLUGIN, env=self.env, capture_output=True,
                                  text=True).stdout.strip()
        self.stranger("a")
        self.assertEqual(icon(), "off")
        self.qemu("a", self.vm("a", "pid"))
        self.assertEqual(icon(), "active")

    def test_a_download(self):
        self.write("plugin/share/images.json", '{"x86_64": [{"id": "i", "name": "I", "url": "https://h/i.qcow2"}]}')
        os.mkdir(self.vm("images"))

        def state(*argv):
            p = self.popen(argv, executable=sys.executable)
            with open(self.vm("images", "i.qcow2.pid"), "w") as f:
                f.write(f"{p.pid}\n")
            time.sleep(0.2)
            return '"state":"downloading"' in self.ok("images")
        self.assertFalse(state("sleep", "-c", SLEEPER))
        self.assertFalse(state("bash", "-c", SLEEPER, "garage-ctl", "fetch-run", "other"))
        self.assertTrue(state("bash", "-c", SLEEPER, "garage-ctl", "fetch-run", "i"))


if __name__ == "__main__":
    unittest.main()
