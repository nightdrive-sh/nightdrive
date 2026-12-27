#!/usr/bin/env python3
"""A Mac with Aurora is told from one with Fedora Asahi Remix, and what differs follows it (#6126): the packages asked
for, the notch, the kernel arguments, `nightdrive minimal`, Software's own repositories. Each also as it was on Asahi, on
a PC and in a VM. The device tree, os-release and rpm are stand-ins; nothing of the machine's is read or changed."""
import importlib.machinery
import importlib.util
import os
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.realpath(os.path.join(HERE, "../.."))
PLATFORM = REPO + "/config/hypr/scripts/platform"
MAC = b"apple,j716c\0apple,t6050\0apple,arm-platform\0"
AURORA = 'NAME="Aurora Fedora Remix"\nID=fedora\nVERSION_ID=45\nVARIANT="Aurora Remix"\nVARIANT_ID=aurora\n'
ASAHI = 'NAME="Fedora Linux Asahi Remix"\nID=fedora-asahi-remix\nVERSION_ID=44\nVARIANT_ID=minimal\n'
FEDORA = 'NAME="Fedora Linux"\nID=fedora\nVERSION_ID=45\nVARIANT_ID=kde\n'
REMOVABLE = {"mt7xxx-firmware", "realtek-firmware", "fprintd-pam"}


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


class Aurora(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        os.mkdir(self.dir + "/bin")

    def write(self, name, text, mode=0o644):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode())
        os.chmod(path, mode)
        return path

    def machine(self, release, compatible=MAC, installed=""):
        """The environment of a machine: its os-release, device tree and the one package rpm knows"""
        self.write("bin/rpm", f'#!/bin/bash\n[[ -n "{installed}" && $2 == "{installed}" ]]\n', 0o755)
        return {**os.environ, "HOME": self.dir, "PATH": self.dir + "/bin:" + os.environ["PATH"],
                "NIGHTDRIVE_OS_RELEASE": self.write("os-release", release),
                "NIGHTDRIVE_COMPATIBLE": self.write("compatible", compatible)}

    def out(self, *cmd, env, code=0):
        r = subprocess.run(cmd, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stderr)
        return r.stdout

    def machines(self):
        """(what it is, its environment, platform remix's word)"""
        yield "aurora", self.machine(AURORA), "aurora"
        yield "aurora's packages on Asahi", self.machine(ASAHI, installed="aurora-platform-core"), "aurora"
        yield "asahi", self.machine(ASAHI), "asahi"
        yield "pc", self.machine(FEDORA, compatible=b""), ""

    def test_told_apart(self):
        for what, env, remix in self.machines():
            with self.subTest(what):
                self.assertEqual(self.out(PLATFORM, "remix", env=env).strip(), remix)
                # The rest is as before: Aurora is the same machine
                self.assertEqual(self.out(PLATFORM, "name", env=env).strip(), "asahi" if remix else "generic")
                if remix:
                    self.assertEqual(self.out(PLATFORM, "machine", env=env).strip(), "asahi")

    def test_packages(self):
        lists = [REPO + "/packages-asahi.txt", REPO + "/packages-remove-asahi.txt"]
        for what, env, remix in self.machines():
            with self.subTest(what):
                got = set(self.out(HERE + "/packages", *lists, env=env).split())
                self.assertIn("realmd", got)
                (self.assertFalse if remix == "aurora" else self.assertTrue)(got & (REMOVABLE | {"asahi-battery"}))
                if remix != "aurora":
                    self.assertTrue(got >= REMOVABLE | {"asahi-battery"})
                self.assertIn("kitty", self.out(HERE + "/packages", REPO + "/packages.txt", env=env).split())

    def test_no_list_of_its_own_left_on_aurora(self):
        """install.sh runs dnf install with the list only when something is in it: an empty one is dnf's error"""
        self.assertEqual(self.out(HERE + "/packages", REPO + "/packages-asahi.txt", env=self.machine(AURORA)), "")
        with open(REPO + "/install.sh") as f:
            self.assertIn('-n $("$repo/config/system/packages" "$own_pkgs")', f.read())

    def test_kernel_arguments(self):
        for what, env, remix in self.machines():
            with self.subTest(what):
                got = self.out(HERE + "/kernel-args", "wanted", env=env).split()
                self.assertEqual("appledrm.show_notch=1" in got, remix == "asahi")

    def notch(self, *args, code=0, env=None):
        return self.out(HERE + "/aurora-notch", *args, code=code, env={
            **os.environ, "NIGHTDRIVE_NOTCH_SYSFS": self.dir, "NIGHTDRIVE_NOTCH_STATE": self.dir + "/state",
            "NIGHTDRIVE_NOTCH_HELPER": self.write("bin/helper", f'#!/bin/bash\necho "$@" > {self.dir}/asked\n'
                                                  f"echo shown > {self.dir}/state\n", 0o755)})

    def test_notch(self):
        asked = self.dir + "/asked"
        self.notch("check")                         # no notch at all (a Mac mini)
        self.notch("on")
        self.assertFalse(os.path.exists(asked))
        os.mkdir(self.dir + "/card1-eDP-1")
        self.write("card1-eDP-1/notch", "hidden\n")
        self.notch("check", code=1)
        self.notch("on")
        with open(asked) as f:
            self.assertEqual(f.read(), "notch on\n")
        self.notch("check")                         # kept by Aurora now
        os.unlink(asked)
        self.write("state", "hidden\n")             # the user's own choice
        self.notch("check")
        self.notch("on")
        self.assertFalse(os.path.exists(asked))

    def test_minimal_refuses(self):
        env = self.machine(AURORA)
        for args in ([], ["--dry-run"], ["--yes"]):
            r = subprocess.run([REPO + "/config/minimal/minimal", *args], env=env, capture_output=True, text=True,
                               stdin=subprocess.DEVNULL)
            self.assertEqual((r.returncode, r.stdout), (1, ""), r.stderr)
            self.assertIn("not on Aurora", r.stderr)

    def test_software_s_own_repositories(self):
        s = load("software_claude", REPO + "/config/hypr/scripts/software-claude")
        hotfix, mesa = "fedora-asahi-remix-hotfixes", "copr:copr.fedorainfracloud.org:group_asahi:mesa"
        for on, yes, no in (("aurora", ["aurora", "fedora"], [mesa, "rpmfusion-free"]),
                            ("asahi", [hotfix, mesa, "updates"], ["aurora", "rpmfusion-free"]),
                            ("", ["fedora"], ["aurora", hotfix, mesa])):
            for repo in yes:
                self.assertTrue(s.fedora_repo(repo, on), (on, repo))
            for repo in no:
                self.assertFalse(s.fedora_repo(repo, on), (on, repo))
        with mock.patch.dict(os.environ, self.machine(AURORA), clear=True):
            self.assertEqual(s.remix(), "aurora")

    def test_the_lid_is_left_to_aurora(self):
        """Its policy for deep sleep (01-aurora-m5-lid.conf) loses to any later drop-in that sets a lid key"""
        for f in os.listdir(HERE):
            if f.startswith("logind"):
                with open(os.path.join(HERE, f)) as fh:
                    self.assertNotIn("\nHandleLid", fh.read(), f)


if __name__ == "__main__":
    unittest.main()
