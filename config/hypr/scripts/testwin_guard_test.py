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
        places += ["/var", "/var/mnt/nas", "/opt/games", "/var/tmp", "/tmp/sshfs"]
        cover, read = tg.disks(places, ("/home/me", "/home/me/code/repo"))
        self.assertEqual(cover, ["/home/me/Storage/Files", "/run/media/me/STICK", "/mnt", "/srv/films", "/home/me/a b", "/tmp/sshfs"])
        self.assertEqual(read, ["/usr", "/home", "/boot/efi", "/home/me/code", "/var", "/var/mnt/nas", "/opt/games"])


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

    def test_the_disk_the_checkout_is_on_can_only_be_read(self):
        """And one among the system's files. $1 is where the disks are: a made-up /opt and the checkout's own."""
        script = """mount -t tmpfs none /opt; mkdir /opt/nas; mount -t tmpfs none /opt/nas; mount -t tmpfs none /mnt
mkdir -p /mnt/code/repo; touch /opt/nas/kept /mnt/code/trash
"$1" -I "$0" /mnt/code/repo sh -c 'rm -f /opt/nas/kept /mnt/code/trash; touch /mnt/code/repo/new; ls /opt/nas' 2>/dev/null
ls /opt/nas /mnt/code /mnt/code/repo"""
        r = subprocess.run(["unshare", "--user", "--map-root-user", "--mount", "sh", "-c", script, GUARD, sys.executable],
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), ["kept", "/mnt/code:", "repo", "trash", "/mnt/code/repo:", "new", "/opt/nas:", "kept"], r.stderr)

    def test_it_ends_only_what_it_started(self):
        with tempfile.TemporaryDirectory() as repo, subprocess.Popen(["sleep", "60"]) as other:
            self.addCleanup(other.kill)
            out = self.guarded(f"kill {other.pid} 2>/dev/null || echo not; sleep 60 & kill $! && echo own", repo)
            alive = other.poll() is None
            other.kill()
        if out[0] != "not" and tg.LIBC.syscall(tg.LANDLOCK_CREATE, None, 0, 1) < 6:
            self.skipTest("the kernel's Landlock has no scope for signals (Linux 6.12)")
        self.assertEqual((out, alive), (["not", "own"], True))

    def test_the_program_keeps_its_pid(self):
        """testwin and `qs ipc --pid` know the window by it."""
        with tempfile.TemporaryDirectory() as repo, \
                subprocess.Popen([sys.executable, "-I", GUARD, repo, "sh", "-c", "echo $$"], stdout=subprocess.PIPE, text=True) as p:
            self.assertEqual(int(p.stdout.read()), p.pid)


if __name__ == "__main__":
    unittest.main()
