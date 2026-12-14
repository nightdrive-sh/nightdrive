#!/usr/bin/env python3
"""A VM's clipboard onto the host's (guesttake.py, #3442), against a fake guest agent and a wl-copy that is only a file:
the exec way and the file way (a file the guest fills late or is half through, none yet, one emptied once taken), what
is refused (a password, no text, too long), that what the two clipboards already share stays put, and the whole of
garage-ctl clip-back and clip-from with the VM's setting. And the guest's side of the file way: vm-clipboard publish."""
import importlib.util
import os
import shutil
import subprocess
import sys
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from clip_testcase import EXEC, FILE, FakeAgent  # noqa: E402
from ctl_testcase import Ctl  # noqa: E402

spec = importlib.util.spec_from_file_location("guesttake", HERE / "guesttake.py")
gt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gt)
gc = gt.gc
VM_CLIPBOARD = HERE.parents[2] / "config/hypr/scripts/vm-clipboard"


def back(text):
    return gc.CLIP_HEADER + b" %d\n" % len(text) + text


class Guest(Ctl):
    """A VM called vm that runs (Ctl's fake qemu), its agent the test's, and the host's clipboard in the file host"""
    def setUp(self):
        super().setUp()
        self.write("path/wl-copy", f"#!/bin/sh\ncat > {self.path('host')}\n", 0o755)
        self.write("path/wl-paste", f"#!/bin/sh\n[ \"$1\" = -l ] && exec echo text/plain\ncat {self.path('host')}\n", 0o755)
        self.write("host", "host's own")
        os.mkdir(self.path("run"), 0o700)
        self.env["XDG_RUNTIME_DIR"] = self.path("run")
        self.make("vm")
        self.ok("start", "vm")
        self.addCleanup(self.run_ctl, "kill", "vm")
        with open(self.vm("vm", "pid")) as f:
            self.pid = f.read().strip()

    def agent(self, allowed, **kw):
        # By a short path: a socket's is at most 108
        cwd = os.getcwd()
        os.chdir(self.vm("vm"))
        try:
            a = FakeAgent("qga.sock", allowed, **kw)
        finally:
            os.chdir(cwd)
        a.start()
        self.addCleanup(a.srv.close)
        return a

    def host(self):
        with open(self.path("host"), "rb") as f:
            return f.read()


class FileWay(Guest):
    def test_taken_once_and_emptied(self):
        a = self.agent(FILE)
        a.files[gc.BACK_FILE] = back("ääk\nkaksi\n".encode())
        self.ok("clip-back", self.pid)
        self.assertEqual(self.host(), "ääk\nkaksi\n".encode())
        self.assertEqual(a.files[gc.BACK_FILE], b"")
        # And it isn't sent back to where it came from
        self.ok("clip-auto", self.pid)
        self.assertNotIn(gc.CLIP_FILE, a.files)

    def test_hosts_own_text_stays_put(self):
        a = self.agent(FILE)
        self.ok("clip-auto", self.pid)
        a.files[gc.BACK_FILE] = back(b"host's own")     # the guest put it on its clipboard
        self.write("host", "copied here since")
        self.ok("clip-back", self.pid)
        self.assertEqual(self.host(), b"copied here since")

    def test_confined_exec_falls_back(self):
        self.agent(EXEC + FILE, exitcode=gc.CONFINED).files[gc.BACK_FILE] = back(b"fedora")
        self.ok("clip-back", self.pid)
        self.assertEqual(self.host(), b"fedora")

    def test_no_file_yet(self):
        # Made by the agent, then filled by the guest, which looks for it once a second
        a = self.agent(FILE)

        def fill(path, mode):
            if mode == "w":
                a.on_open = lambda path, mode: None
                threading.Timer(0.8, a.files.update, [{gc.BACK_FILE: back(b"late")}]).start()
        a.on_open = fill
        self.ok("clip-back", self.pid)
        self.assertEqual(self.host(), b"late")

    def test_half_written(self):
        a = self.agent(FILE)
        a.files[gc.BACK_FILE] = back(b"whole text")[:-4]
        threading.Timer(0.3, a.files.update, [{gc.BACK_FILE: back(b"whole text")}]).start()
        self.ok("clip-back", self.pid)
        self.assertEqual(self.host(), b"whole text")

    def test_nothing_or_nonsense(self):
        a = self.agent(FILE)
        for body in (b"", b"nonsense", back(b"\xff\xfe"), back(b"a\0b"), gc.CLIP_HEADER + b" 99\nshort"):
            a.files[gc.BACK_FILE] = body
            self.assertIn("no new text", self.fails("clip-from", "vm"), body)
        a.files[gc.BACK_FILE] = back(b"x" * (gc.MAX_BYTES + 1))
        self.assertNotEqual(self.fails("clip-from", "vm"), "")
        self.assertEqual(self.host(), b"host's own")


class ExecWay(Guest):
    def test_taken(self):
        a = self.agent(EXEC + FILE, output=b"from arch")
        self.ok("clip-back", self.pid)
        self.assertEqual(self.host(), b"from arch")
        self.assertNotIn("guest-file-open", a.calls)

    def test_refusals_are_said(self):
        a = self.agent(EXEC)
        for code, why in ((gt.SECRET, "password"), (gt.NO_TEXT, "no new text"), (gc.NO_DESKTOP, "logged in"),
                          (gc.CONFINED, "isn't allowed")):
            a.exitcode = code
            self.assertIn(why, self.fails("clip-from", "vm"))
        a.exitcode, a.output = 0, b"x" * (gc.MAX_BYTES + 1)
        self.assertIn("256 KB", self.fails("clip-from", "vm"))
        self.assertEqual(self.host(), b"host's own")

    def test_the_setting(self):
        a = self.agent(EXEC, output=b"guest's")
        self.ok("set", "vm", "clip", "off")
        self.ok("clip-back", self.pid)
        self.assertNotIn("guest-exec", a.calls)
        self.assertEqual(self.host(), b"host's own")
        # By hand it comes either way
        self.assertIn("is on yours", self.ok("clip-from", "vm"))
        self.assertEqual(self.host(), b"guest's")

    def test_script_is_shell(self):
        r = subprocess.run(["sh", "-n"], input=gt.TAKE_SCRIPT, text=True, capture_output=True)
        self.assertEqual((r.returncode, r.stderr), (0, ""))


@unittest.skipUnless(shutil.which("flock"), "needs flock")
class Publish(Ctl):
    """vm-clipboard publish, in the guest: the clipboard's text into BACK_FILE as guesttake.py reads it"""
    def setUp(self):
        super().setUp()
        os.mkdir(self.path("run"), 0o700)
        self.file = self.path("back")
        self.write("vm-clipboard", VM_CLIPBOARD.read_text().replace(gc.BACK_FILE, self.file), 0o755)

    def publish(self, types, text):
        self.write("text", text)
        self.write("path/wl-paste", f"#!/bin/sh\n[ \"$1\" = -l ] && {{ printf '%s\\n' {types}; exit; }}\ncat {self.path('text')}\n",
                   0o755)
        subprocess.run([self.path("vm-clipboard"), "publish"], input=b"as piped", timeout=20, check=True,
                       env={**self.env, "XDG_RUNTIME_DIR": self.path("run")})

    def test_publish(self):
        # No Garage that shares the clipboard, so no file: none is made
        self.publish("text/plain", "hei")
        self.assertFalse(os.path.exists(self.file))
        for types, text, want in (("text/plain", "ääk\nkaksi\n", "ääk\nkaksi\n"), ("image/png", "png", None),
                                  ("UTF8_STRING", "x" * gc.MAX_BYTES, "x" * gc.MAX_BYTES),
                                  ("text/plain", "x" * (gc.MAX_BYTES + 1), None),
                                  (f"text/plain {gc.SECRET_HINT}", "s3cret", None)):
            Path(self.file).write_bytes(back(b"older"))
            self.publish(types, text)
            got = Path(self.file).read_bytes()
            self.assertEqual(gt.parse_back(got) if got else None, want and want.encode(), types)
        self.assertEqual(os.listdir(self.path("run")), ["nightdrive-vm-clipboard.lock"])


if __name__ == "__main__":
    unittest.main()
