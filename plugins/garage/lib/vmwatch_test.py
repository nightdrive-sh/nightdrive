"""Garage's signals (#3772): vmwatch.py's garage.vm.stopped when qemu goes, bootwait.py's garage.vm.ready, and
garage-ctl snapshot's garage.snapshot.done, each sent to a fake `signals` command (NIGHTDRIVE_SIGNALS) that writes
down its arguments."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class Signals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.log = os.path.join(self.tmp, "sent")
        self.cmd = os.path.join(self.tmp, "signals")
        with open(self.cmd, "w") as f:
            f.write(f'#!/bin/sh\nprintf "%s\\n" "$*" >> {self.log}\n')
        os.chmod(self.cmd, 0o755)
        self.env = {**os.environ, "NIGHTDRIVE_SIGNALS": self.cmd}
        self.vmdir = os.path.join(self.tmp, "Fedora")
        os.mkdir(self.vmdir)
        pidfile = os.path.join(self.vmdir, "pid")
        # Stands in for qemu, by its name and arguments (vmpid.sh)
        self.qemu = subprocess.Popen(["qemu-system-test", "-c", "import time; time.sleep(60)", "-pidfile", pidfile],
                                     executable=sys.executable)
        with open(pidfile, "w") as f:
            f.write(str(self.qemu.pid))

    def tearDown(self):
        self.qemu.kill()
        self.qemu.wait()
        subprocess.run(["rm", "-rf", self.tmp])

    def sent(self):
        try:
            with open(self.log) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def data(self, line):
        """The --json argument of one recorded emit."""
        args = line.split(" --json ", 1)[1]
        return json.loads(args.rsplit(" --src ", 1)[0])

    def test_stopped_waits_for_qemu(self):
        w = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "vmwatch.py"), self.vmdir], env=self.env)
        time.sleep(0.3)
        self.assertEqual(self.sent(), [], "nothing while qemu runs")
        self.assertIsNone(w.poll())
        self.qemu.kill()
        w.wait(timeout=5)
        [line] = self.sent()
        self.assertTrue(line.startswith("emit garage.vm.stopped "))
        self.assertEqual(self.data(line), {"name": "Fedora"})
        self.assertIn("--src garage", line)

    def test_stopped_at_once_when_gone(self):
        self.qemu.kill()
        self.qemu.wait()
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "vmwatch.py"), self.vmdir], env=self.env, timeout=5)
        self.assertEqual(len(self.sent()), 1)

    def test_ready_when_sshd_greets(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen()
        port = srv.getsockname()[1]

        def greet():
            c, _ = srv.accept()
            c.sendall(b"SSH-2.0-test\r\n")
            c.close()
        threading.Thread(target=greet, daemon=True).start()
        with open(os.path.join(self.vmdir, "state"), "w") as f:
            f.write(f"booting {int(time.time())}\n")
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "bootwait.py"), self.vmdir, str(port), "10"],
                       env=self.env, timeout=15)
        srv.close()
        self.assertFalse(os.path.exists(os.path.join(self.vmdir, "state")))
        [line] = self.sent()
        self.assertTrue(line.startswith("emit garage.vm.ready "))
        self.assertEqual(self.data(line), {"name": "Fedora", "via": "ssh"})

    def test_ready_after_the_wait(self):
        with open(os.path.join(self.vmdir, "state"), "w") as f:
            f.write(f"booting {int(time.time())}\n")
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "bootwait.py"), self.vmdir, "0", "0.1"],
                       env=self.env, timeout=15)
        [line] = self.sent()
        self.assertEqual(self.data(line), {"name": "Fedora", "via": "wait"})

    def test_no_ready_once_paused(self):
        with open(os.path.join(self.vmdir, "state"), "w") as f:
            f.write(f"paused {int(time.time())} booting\n")
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "bootwait.py"), self.vmdir, "0", "5"],
                       env=self.env, timeout=15)
        self.assertEqual(self.sent(), [])

    @unittest.skipUnless(shutil.which("qemu-img"), "needs qemu-img")
    def test_snapshot_done(self):
        root = os.path.join(self.tmp, "root")
        self.qemu.kill()
        self.qemu.wait()
        ctl = os.path.join(HERE, "../bin/garage-ctl")
        env = {**self.env, "GARAGE_ROOT": root}
        os.makedirs(os.path.join(root, "Fedora"))
        open(os.path.join(root, "Fedora", "vm.conf"), "w").close()
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", os.path.join(root, "Fedora", "disk.qcow2"), "1M"],
                       check=True, capture_output=True)
        subprocess.run([ctl, "snapshot", "Fedora", "s1", "Before update"], env=env, check=True, capture_output=True)
        [line] = self.sent()
        self.assertEqual(line, "emit garage.snapshot.done name=Fedora snapshot=Before update tag=s1 --src garage -q")


if __name__ == "__main__":
    unittest.main()
