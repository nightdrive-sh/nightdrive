"""Making, listing and deleting VMs (lib/newvm.sh, lib/list.sh, #4801): one whose making failed or was cut short leaves
nothing that takes its name, closing the window doesn't stop it, and one broken VM doesn't hide the others."""
import json
import os
import shutil
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # -I leaves the script's folder out
from ctl_testcase import Ctl  # noqa: E402


class Base(Ctl):
    def hidden(self):
        return [f for f in os.listdir(self.root) if f.startswith((".new-", ".gone-"))]

    def ssh_hosts(self):
        with open(self.path("ssh/config.d/garage")) as f:
            return [line.split()[1] for line in f if line.startswith("Host ")]


class Making(Base):
    def image(self):
        self.write("plugin/share/images.json",
                   json.dumps({"x86_64": [{"id": "i", "name": "I", "url": "https://h/i.qcow2", "minDisk": 1}]}))
        os.makedirs(self.vm("images"))
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", self.vm("images/i.qcow2"), "1M"], check=True)
        return ["create-image", "a", "i", "1", "1", "1", "jo"]

    def test_create(self):
        self.make("a")
        v = self.list()["a"]
        self.assertEqual([v["error"], v["mem"], v["cpus"], v["disk"], v["state"], v["iso"]],
                         ["", 1024, 1, 1, "stopped", self.path("test.iso")])
        self.assertEqual(sorted(os.listdir(self.vm("a"))), ["disk.qcow2", "snapsizes.json", "vars.raw", "vm.conf"])
        self.assertEqual(self.ssh_hosts(), ["a"])
        self.assertIn("exists already", self.fails("create", "a", self.path("test.iso"), "1", "1", "1"))
        self.assertEqual(self.hidden(), [])

    def test_a_failed_one_leaves_nothing(self):
        err = self.fails("create", "a", self.path("test.iso"), "1", "99999999999", "1")
        self.assertRegex(err, r"^a couldn't be made: .+\n$")
        self.assertNotIn(".new-", err)
        self.assertEqual((self.list(), self.hidden()), ({}, []))
        self.make("a")

    @unittest.skipUnless(shutil.which("openssl"), "needs openssl")
    def test_from_an_image(self):
        args = self.image()
        self.assertIn("A password", self.fails(*args))
        self.assertEqual(self.hidden(), [])
        self.ok(*args, input="secret\n")
        v = self.list()["a"]
        self.assertEqual([v["error"], v["user"], v["disk"]], ["", "jo", 1])
        self.assertIn("nightdrive-vm.user", os.listdir(self.vm("a/firstboot")))

    @unittest.skipUnless(shutil.which("openssl"), "needs openssl")
    def test_cut_short(self):
        args = self.image()
        self.fails(*args, input="secret\n", KILL_AT="convert")
        self.assertEqual(self.hidden(), [".new-a"])
        self.assertEqual(self.list(), {})
        time.sleep(0.2)     # qemu-img, which held its lock too
        self.make("b")
        self.assertEqual(self.hidden(), [], "the next one cleans up")
        self.ok(*args, input="secret\n")
        self.assertEqual(sorted(self.list()), ["a", "b"])

    @unittest.skipUnless(shutil.which("openssl"), "needs openssl")
    def test_the_window_closing(self):
        args = self.image()
        p = self.popen([self.ctl, *args], env={**self.env, "SLOW_AT": "convert"}, stdin=subprocess.PIPE,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        p.stdin.write(b"secret\n")
        p.stdin.close()
        self.until(lambda: self.hidden() if os.path.isdir(self.root) else False)
        p.kill()
        p.stdout.close()
        p.stderr.close()
        self.assertIn("busy", self.fails("create", "a", self.path("test.iso"), "1", "1", "1"))
        self.make("b")
        self.until(lambda: "a" in self.list())
        self.assertEqual(self.list()["a"]["error"], "")
        self.assertEqual(self.hidden(), [])

    def test_delete_and_rename(self):
        self.make("a")
        self.ok("rename-vm", "a", "b")
        self.assertEqual((list(self.list()), self.ssh_hosts()), (["b"], ["b"]))
        self.make("a")
        self.assertIn("exists already", self.fails("rename-vm", "a", "b"))
        self.ok("delete", "b")
        self.assertEqual((list(self.list()), self.ssh_hosts(), self.hidden()), (["a"], ["a"], []))
        self.assertIn("No VM called b", self.fails("delete", "b"))


class Broken(Base):
    def setUp(self):
        super().setUp()
        for name in "abc":
            self.make(name)

    def broken(self, error):
        """b has the error, the others are whole, and what goes through them all still works."""
        vms = self.list()
        self.assertEqual(list(vms), ["a", "b", "c"])
        self.assertIn(error, vms["b"]["error"])
        for name in "ac":
            self.assertEqual((vms[name]["error"], vms[name]["disk"]), ("", 1))
        self.assertEqual(set(vms["b"]), set(vms["a"]))
        self.ok("ssh-sync")
        self.make("d")
        ports = [v["ssh"] for v in self.list().values() if v["ssh"]]
        self.assertEqual(len(ports), len(set(ports)))
        self.assertLessEqual({"a", "c", "d"}, set(self.ssh_hosts()))
        self.ok("delete", "b")
        self.assertEqual(list(self.list()), ["a", "c", "d"])

    def put(self, name, text):
        with open(self.vm("b", name), "w") as f:
            f.write(text)

    def test_no_disk(self):
        os.remove(self.vm("b/disk.qcow2"))
        self.broken("disk.qcow2 is missing")

    def test_a_disk_that_isnt_one(self):
        self.put("disk.qcow2", "x" * 4096)
        self.broken("disk.qcow2 can't be read")

    def test_names(self):
        self.put("names.json", "[1")
        self.broken("names.json")

    def test_names_of_another_kind(self):
        self.put("names.json", "[]")
        self.broken("names.json")

    def test_conf(self):
        self.put("vm.conf", "MEM=lots\nCPUS=1\nSSH_PORT=2223\n")
        self.broken("vm.conf: MEM isn't a number")

    def test_conf_port(self):
        self.put("vm.conf", "MEM=1024\nCPUS=1\nSSH_PORT=08080\n")
        self.broken("vm.conf: SSH_PORT isn't a port")

    def test_no_conf(self):
        # What an older Garage's create left, cut short
        for f in os.listdir(self.vm("b")):
            os.remove(self.vm("b", f))
        self.put("disk.qcow2.raw", "")
        self.assertIn("can only be deleted", self.fails("start", "b"))
        self.broken("vm.conf is missing")

    def test_other_folders_are_no_vms(self):
        os.mkdir(self.vm("notes"))
        self.assertEqual(list(self.list()), ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
