#!/usr/bin/env python3
"""install.sh's check of Microsoft's key (#4812): exactly one key, the pinned one, before rpm imports the file, with
throwaway keys and stand-ins for curl and sudo: `.github/ci/check.py --test plugins/vscode/install_test.py`."""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "install.sh")
PINNED = "FINGERPRINT=BC528686B50D79E339D3721CEB3E94ADBE1229CF"
CURL = '#!/bin/bash\nwhile (($#)); do [[ $1 == -o ]] && out=$2; shift; done\ncp "$FAKE/microsoft.asc" "$out"\n'
SUDO = '#!/bin/bash\necho "$*" >> "$FAKE/sudo.log"\n[[ $1 == tee ]] && cat > /dev/null\nexit 0\n'


def gpg(home, *args):
    return subprocess.run(["gpg", "--homedir", home, "--batch", "--quiet", *args], capture_output=True,
                          check=True).stdout


@unittest.skipUnless(shutil.which("gpg"), "needs gpg")
class Key(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = tempfile.mkdtemp()
        cls.home = os.path.join(cls.keys, "gnupg")
        os.mkdir(cls.home, 0o700)
        cls.fpr, cls.pub = {}, {}
        for name in ("pinned", "other"):
            gpg(cls.home, "--passphrase", "", "--quick-gen-key", f"{name} <{name}@example.invalid>",
                "ed25519", "sign", "never")
            line = [l for l in gpg(cls.home, "--with-colons", "--list-keys", name).decode().splitlines()
                    if l.startswith("fpr:")][0]
            cls.fpr[name] = line.split(":")[9]
            cls.pub[name] = gpg(cls.home, "--armor", "--export", name)

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["gpgconf", "--homedir", cls.home, "--kill", "all"], capture_output=True)
        shutil.rmtree(cls.keys, ignore_errors=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        os.makedirs(self.path("bin"))
        os.makedirs(self.path("home/.config/fuzzel"))
        for name, text in (("bin/curl", CURL), ("bin/sudo", SUDO), ("home/.config/fuzzel/sync-apps", "#!/bin/sh\n")):
            with open(self.path(name), "w") as f:
                f.write(text)
            os.chmod(self.path(name), 0o755)
        with open(SCRIPT) as f:
            text = f.read()
        self.assertIn(PINNED, text)
        # The copy beside the real one: install.sh links code-flags.conf from its own folder
        self.script = os.path.join(HERE, f".install_test_{os.getpid()}.sh")
        with open(self.script, "w") as f:
            f.write(text.replace(PINNED, f"FINGERPRINT={self.fpr['pinned']}"))
        os.chmod(self.script, 0o755)
        self.addCleanup(os.remove, self.script)
        self.env = {"HOME": self.path("home"), "FAKE": self.dir, "PATH": self.path("bin") + ":" + os.environ["PATH"]}

    def path(self, name):
        return os.path.join(self.dir, name)

    def run_with(self, *keys):
        with open(self.path("microsoft.asc"), "wb") as f:
            f.write(b"".join(self.pub[k] for k in keys))
        r = subprocess.run([self.script], env=self.env, capture_output=True, text=True, timeout=60)
        try:
            with open(self.path("sudo.log")) as f:
                return r, f.read()
        except FileNotFoundError:
            return r, ""

    def test_the_pinned_key_alone_is_imported_and_kept(self):
        r, sudo = self.run_with("pinned")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("rpm --import", sudo)
        self.assertIn("/etc/pki/rpm-gpg/RPM-GPG-KEY-microsoft", sudo)

    def test_a_second_key_beside_the_pinned_one_stops_it(self):
        r, sudo = self.run_with("pinned", "other")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("alone", r.stderr)
        self.assertEqual(sudo, "")

    def test_another_key_stops_it(self):
        r, sudo = self.run_with("other")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(sudo, "")


if __name__ == "__main__":
    unittest.main()
