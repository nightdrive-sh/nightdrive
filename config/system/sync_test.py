#!/usr/bin/env python3
"""sshd's rules on a computer whose sshd has never started, so it has no host keys (#6147): sync took sshd -t's "no
hostkeys available" for a refused config, removed the link and never tried again. Run in a throwaway root
(NIGHTDRIVE_SYNC_ROOT) with stand-ins for sudo, sshd and what the other files' readers are told with."""
import os, shutil, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SYNC = os.path.join(HERE, "sync")
CONF = "/etc/nightdrive/sshd.conf"
LINK = "/etc/ssh/sshd_config.d/10-nightdrive.conf"

STUBS = {
    "sudo": 'exec "$@"',
    # As the real one: a key is needed (the host's or -h's), and then the config is read
    "sshd": '''echo "sshd $*" >> "$LOG"
[[ $1 == -t ]] || exit 9
[[ ( ${2:-} == -h && -s ${3:-} ) || -e $NIGHTDRIVE_SYNC_ROOT/etc/ssh/ssh_host_ecdsa_key ]] ||
  { echo "sshd: no hostkeys available -- exiting." >&2; exit 1; }
[[ ! -e $REFUSE ]] || { echo "Bad configuration option" >&2; exit 255; }''',
    "systemctl": 'echo "systemctl $*" >> "$LOG"',
    "udevadm": "", "nmcli": "",
    "sysctl": "echo 1024",
}


@unittest.skipUnless(shutil.which("ssh-keygen"), "needs ssh-keygen")
class SyncSshdTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.root, bin_, home, self.tmp = (os.path.join(self.dir, d) for d in ("root", "bin", "home", "tmp"))
        for d in (self.root + "/etc/ssh/sshd_config.d", bin_, home, self.tmp):
            os.makedirs(d)
        for name, body in STUBS.items():
            path = os.path.join(bin_, name)
            with open(path, "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(path, 0o755)
        self.log, self.refuse = os.path.join(self.dir, "log"), os.path.join(self.dir, "refuse")
        self.env = dict(os.environ, PATH=bin_ + ":" + os.environ["PATH"], HOME=home, TMPDIR=self.tmp, LOG=self.log,
                        REFUSE=self.refuse, NIGHTDRIVE_SYNC_ROOT=self.root,
                        NIGHTDRIVE_KEYD_CONF=os.path.join(self.dir, "no-keyd"))

    def sync(self, *args):
        return subprocess.run([SYNC, *args], env=self.env, capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def logged(self):
        with open(self.log) as f:
            return f.read()

    def assertLinked(self):
        self.assertEqual(os.readlink(self.root + LINK), CONF)
        self.assertTrue(os.path.exists(self.root + CONF))

    def test_no_host_keys(self):
        r = self.sync()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLinked()
        self.assertEqual(self.sync("--check").returncode, 0)
        self.assertEqual(self.sync("--linked").returncode, 0)
        # No host keys made, the throwaway one gone, and sshd neither enabled nor started
        self.assertEqual(os.listdir(self.root + "/etc/ssh"), ["sshd_config.d"])
        self.assertEqual(os.listdir(self.tmp), [])
        told = [l for l in self.logged().splitlines() if "sshd.service" in l]
        self.assertEqual(told, ["systemctl try-reload-or-restart sshd.service"])

    def test_missing_link_with_the_file_up_to_date(self):
        self.sync()
        os.remove(self.root + LINK)
        self.assertEqual(self.sync("--linked").returncode, 1)
        r = self.sync()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("up to date", r.stdout)
        self.assertLinked()
        self.assertIn("up to date", self.sync().stdout)

    def test_left_without_the_link_by_the_old_sync(self):
        # As on a machine installed before the fix: the file as it was then, no link. --check, all an update without
        # root sees, must list it
        self.sync()
        os.remove(self.root + LINK)
        with open(self.root + CONF) as f:
            old = [l for l in f if "#6147" not in l]
        with open(self.root + CONF, "w") as f:
            f.writelines(old)
        self.assertEqual(self.sync("--check").stdout.split(), [CONF])
        self.assertEqual(self.sync().returncode, 0)
        self.assertLinked()

    def test_refused_is_tried_again(self):
        open(self.refuse, "w").close()
        self.assertEqual(self.sync().returncode, 1)
        self.assertFalse(os.path.lexists(self.root + LINK))
        self.assertNotIn("sshd.service", self.logged())
        self.assertEqual(self.sync("--check").stdout.split(), [CONF])
        os.remove(self.refuse)
        self.assertEqual(self.sync().returncode, 0)
        self.assertLinked()

    def test_no_room_for_the_throwaway_key(self):
        # Not a refusal: a computer with host keys of its own keeps its rules
        open(self.root + "/etc/ssh/ssh_host_ecdsa_key", "w").close()
        self.env["TMPDIR"] = os.path.join(self.dir, "missing")
        self.assertEqual(self.sync().returncode, 0)
        self.assertLinked()

    def test_update_looks_at_the_link(self):
        # update's own line, after dnf's sudo: a missing link is made though --check has nothing to say
        with open(os.path.join(HERE, "../../bin/nightdrive.d/update.sh")) as f:
            text = f.read()
        line = next(l for l in text.splitlines() if "--linked" in l)
        self.assertLess(text.index("sudo dnf upgrade"), text.index(line))
        with open(os.path.join(self.dir, "bin/sudo"), "w") as f:
            f.write('#!/bin/bash\n[[ $1 != -n ]] || shift\nexec "$@"\n')
        self.sync()
        os.remove(self.root + LINK)
        self.assertEqual(self.sync("--check").returncode, 0)
        script = 'repo=$1; as_root() { shift; "$@"; }\n' + line
        subprocess.run(["bash", "-c", script, "-", os.path.join(HERE, "../..")], env=self.env, check=True,
                       capture_output=True, stdin=subprocess.DEVNULL)
        self.assertLinked()

    def test_no_sshd(self):
        shutil.rmtree(self.root + "/etc/ssh")
        self.assertEqual(self.sync().returncode, 0)
        self.assertFalse(os.path.exists(self.root + CONF))


if __name__ == "__main__":
    unittest.main()
