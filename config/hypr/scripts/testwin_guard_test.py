#!/usr/bin/env python3
"""A test window's program reaches none of the user's disks and can't write in their home (#6177). Only made-up disks and
homes here: a tmpfs in a mount namespace of the test's own."""
import os
import pwd
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import testwin_guard as tg  # noqa: E402

GUARD = os.path.join(HERE, "testwin_guard.py")
HOME = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
# $0: the guard, $1: the checkout. A stick's trash emptied by a program in the guard, then without it
DISK = """mount -t tmpfs none /mnt; mkdir -p /mnt/stick/.Trash; touch /mnt/stick/.Trash/kept
wipe='rm -rf /mnt/stick/.Trash; ls -A /mnt'
"$2" -I "$0" "$1" sh -c "$wipe"; ls /mnt/stick/.Trash; echo bare; sh -c "$wipe >&2"; ls -A /mnt/stick"""


def namespaces(*more):
    return subprocess.run(["unshare", "--user", "--map-root-user", "--mount", *(more or ["true"])], capture_output=True).returncode == 0


class Disks(unittest.TestCase):
    def test_all_but_the_systems(self):
        places = ["/", "/usr", "/home", "/boot/efi", "/proc", "/run/user/1000/gvfs", "/tmp", "/home/me/Storage/Files",
                  "/home/me/Storage/Files/sub", "/run/media/me/STICK", "/mnt", "/srv/films", "/home/me/code", "/home/me/a b"]
        self.assertEqual(tg.disks(places, ("/home/me", "/home/me/code/repo", "/tmp")),
                         ["/home/me/Storage/Files", "/run/media/me/STICK", "/mnt", "/srv/films", "/home/me/a b"])


@unittest.skipUnless(namespaces("mount", "-t", "tmpfs", "none", "/mnt"), "needs user namespaces (unshare -Urm)")
class Program(unittest.TestCase):
    def guarded(self, script, repo, **env):
        r = subprocess.run([sys.executable, "-I", GUARD, repo, "sh", "-c", script], capture_output=True, text=True,
                           env={**os.environ, **env})
        self.assertEqual(r.stderr, "")
        return r.stdout.split()

    def test_a_made_up_sticks_trash_stays(self):
        with tempfile.TemporaryDirectory() as repo:
            r = subprocess.run(["unshare", "--user", "--map-root-user", "--mount", "sh", "-c", DISK, GUARD, repo, sys.executable],
                               capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), ["kept", "bare"], r.stderr)      # and without the guard it goes

    def test_the_home_is_read_only_but_for_the_checkout(self):
        with (tempfile.TemporaryDirectory(dir=HOME) as repo, tempfile.TemporaryDirectory() as own):
            out = self.guarded(f'touch "{HOME}/x" 2>/dev/null || echo home; touch "{repo}/y" "{own}/z" && echo ours; id -u', repo)
            self.assertEqual(out, ["home", "ours", str(os.getuid())])
            self.assertEqual((os.listdir(repo), os.listdir(own)), (["y"], ["z"]))

    def test_the_program_keeps_its_pid(self):
        """testwin and `qs ipc --pid` know the window by it."""
        with tempfile.TemporaryDirectory() as repo, \
                subprocess.Popen([sys.executable, "-I", GUARD, repo, "sh", "-c", "echo $$"], stdout=subprocess.PIPE, text=True) as p:
            self.assertEqual(int(p.stdout.read()), p.pid)


if __name__ == "__main__":
    unittest.main()
