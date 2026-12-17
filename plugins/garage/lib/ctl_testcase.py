"""What garage-ctl's tests share: a copy of it in a throwaway folder, with a qemu and firmware that are only files, its
VMs, ssh folder and signals there too. qemu-img is the real one, behind a wrapper that can kill the garage-ctl that runs
it, or take its time, at a step the test names."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QEMU = "qemu-system-x86_64"
SLEEPER = "import time; time.sleep(60)"

# KILL_AT: the step ("snapshot -a s1") after which its garage-ctl dies as by kill -9; SLOW_AT: one that takes a second
WRAPPER = """#!/bin/bash
[[ -n ${SLOW_AT:-} && $* == "$SLOW_AT"* ]] && sleep 1
REAL "$@"; rc=$?
[[ -n ${KILL_AT:-} && $* == "$KILL_AT"* ]] && kill -9 $PPID
exit $rc
"""
# qemu's own name and arguments in /proc, as vmpid.sh reads them
FAKE_QEMU = f"""#!/bin/bash
[[ $1 == -audiodev ]] && exit 0
[[ $1 == -device && $2 == help ]] && {{ echo 'name "virtio-vga", bus PCI'; exit 0; }}
args=("$@")
while (($#)); do [[ $1 == -pidfile ]] && echo $$ > "$2"; shift; done
exec -a {QEMU} {sys.executable} -c '{SLEEPER}' "${{args[@]}}"
"""


@unittest.skipUnless(shutil.which("qemu-img") and shutil.which("jq"), "needs qemu-img and jq")
class Ctl(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.plugin = self.path("plugin")
        for part in ("bin", "lib", "share", "overlay"):
            shutil.copytree(os.path.join(PLUGIN, part), os.path.join(self.plugin, part))
        self.write("fw", "firmware")
        with open(os.path.join(self.plugin, "lib/arch.sh"), "a") as f:
            f.write(f"\nFW_CODE={self.path('fw')}; FW_VARS={self.path('fw')}\n")
        self.write("path/qemu-img", WRAPPER.replace("REAL", shutil.which("qemu-img")), 0o755)
        self.write("path/" + QEMU, FAKE_QEMU, 0o755)
        self.write("test.iso", "not really one")
        self.root = self.path("root")
        self.ctl = os.path.join(self.plugin, "bin/garage-ctl")
        self.env = {**os.environ, "GARAGE_ROOT": self.root, "GARAGE_SSH_DIR": self.path("ssh"), "GARAGE_ARCH": "x86_64",
                    "GARAGE_HEADLESS": "1", "NIGHTDRIVE_SIGNALS": "/bin/true", "HOME": self.tmp,
                    "PATH": self.path("path") + ":" + os.environ["PATH"]}
        # Never the user's systemd, whoever runs the test
        self.env.pop("XDG_RUNTIME_DIR", None)

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)

    def vm(self, *parts):
        return os.path.join(self.root, *parts)

    def write(self, name, text, mode=0o644):
        f = self.path(name)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w") as out:
            out.write(text)
        os.chmod(f, mode)

    def run_ctl(self, *args, input="", **env):
        return subprocess.run([self.ctl, *args], env={**self.env, **env}, input=input, capture_output=True, text=True,
                              timeout=60)

    def ok(self, *args, **kw):
        r = self.run_ctl(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def fails(self, *args, **kw):
        r = self.run_ctl(*args, **kw)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        return r.stderr

    def make(self, name):
        self.ok("create", name, self.path("test.iso"), "1", "1", "1")

    def list(self):
        return {v["name"]: v for v in json.loads(self.ok("list"))}

    def tags(self, name):
        return [s["tag"] for s in self.list()[name]["snapshots"]]

    # Which state a disk is in, by its size: each snapshot has its own, and going back to one brings it back
    def disk(self, name):
        return self.list()[name]["disk"]

    def popen(self, argv, **kw):
        p = subprocess.Popen(argv, **kw)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def stranger(self, name):
        """The user's other process, its pid in the VM's old pid file."""
        p = self.popen(["sleep", "60"])
        with open(self.vm(name, "pid"), "w") as f:
            f.write(f"{p.pid}\n")
        return p

    def kill_vm(self, name):
        with open(self.vm(name, "pid")) as f:
            os.kill(int(f.read()), signal.SIGKILL)

    def until(self, what, seconds=10):
        end = time.monotonic() + seconds
        while not what():
            self.assertLess(time.monotonic(), end, "it didn't happen")
            time.sleep(0.05)
