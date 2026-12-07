#!/usr/bin/env python3
"""Ferry's install.sh and pin take only a release signed with the pinned key: a missing, broken or another key's
signature stops them in one line, before anything of the release runs. GitHub is a folder here (a fake curl), and the
key one made for the test, put in a copy of the plugin. Run through .github/ci/check.py --test."""
import hashlib, os, re, shutil, subprocess, tempfile, unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAG = "v9.9.9"
CURL = """#!/bin/bash
while (( $# )); do case $1 in -o) out=$2; shift ;; https://*) url=$1 ;; esac; shift; done
[[ $url == */releases/download/%s/* && -f $ASSETS/${url##*/} ]] || { echo "curl: (22) error: 404" >&2; exit 22; }
cp "$ASSETS/${url##*/}" "$out"
""" % TAG


@unittest.skipUnless(shutil.which("openssl"), "needs openssl")
class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.home, self.assets, self.plugin, bin_ = (os.path.join(self.tmp, d) for d in ("home", "assets", "plugin", "bin"))
        for d in (self.home, self.assets, self.plugin + "/lib", bin_):
            os.makedirs(d)
        # Nothing here may reach the real service, bar or sudo
        for name, text in {"curl": CURL, **dict.fromkeys(("systemctl", "qs", "sudo"), "#!/bin/bash\nexit 1\n")}.items():
            self.write(f"{bin_}/{name}", text); os.chmod(f"{bin_}/{name}", 0o755)
        self.env = {**os.environ, "HOME": self.home, "ASSETS": self.assets, "PATH": bin_ + ":" + os.environ["PATH"]}
        self.env.pop("FERRY_FROM", None); self.env.pop("XDG_CONFIG_HOME", None)
        self.key, self.other = self.make_key("key"), self.make_key("other")
        for f in ("install.sh", "pin", "lib/release.sh"):
            shutil.copy(f"{PLUGIN}/{f}", f"{self.plugin}/{f}")
        pub = subprocess.run(["openssl", "pkey", "-in", self.key, "-pubout"], capture_output=True, text=True, check=True).stdout
        with open(self.plugin + "/lib/release.sh") as f:
            text, n = re.subn(r"(?m)^RELEASE_KEY=.*$", "RELEASE_KEY=" + pub.splitlines()[1], f.read())
        self.assertEqual(n, 1)
        self.write(self.plugin + "/lib/release.sh", text)
        self.write(self.assets + "/install.sh", 'echo "$@" >"$HOME/ran"\n')
        self.write(self.assets + "/ferry-linux.tar.gz", "a tarball")
        self.sign(self.key)
        self.conf()

    def write(self, path, text):
        with open(path, "w") as f:
            f.write(text)

    def make_key(self, name):
        path = f"{self.tmp}/{name}.pem"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", path], check=True, capture_output=True)
        return path

    def sha(self, name):
        with open(f"{self.assets}/{name}", "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    def sign(self, key):
        sums = self.assets + "/SHA256SUMS"
        self.write(sums, "".join(f"{self.sha(f)}  {f}\n" for f in ("ferry-linux.tar.gz", "install.sh")))
        subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", key, "-in", sums, "-out", sums + ".sig"], check=True)

    def conf(self):
        self.write(self.plugin + "/release.conf", f"tag={TAG}\ninstall_sha256={self.sha('install.sh')}\n"
                                                  f"tarball_sha256={self.sha('ferry-linux.tar.gz')}\n")

    def run_(self, *cmd, **env):
        return subprocess.run(["bash", f"{self.plugin}/{cmd[0]}", *cmd[1:]], env={**self.env, **env},
                              capture_output=True, text=True)

    def refused(self, why):
        """Both say why in one line, and neither runs nor writes anything."""
        self.write(self.home + "/before", "")
        with open(self.plugin + "/release.conf") as f:
            conf = f.read()
        for cmd, outcome in ((("install.sh",), "not installed"), (("install.sh", "--update"), "not installed"),
                             (("pin", TAG), "not pinned")):
            r = self.run_(*cmd)
            self.assertEqual(r.returncode, 1, cmd)
            self.assertEqual(r.stdout + r.stderr, r.stderr.splitlines()[0] + "\n")
            self.assertIn(why, r.stderr); self.assertIn(outcome, r.stderr)
        self.assertEqual(os.listdir(self.home), ["before"])
        with open(self.plugin + "/release.conf") as f:
            self.assertEqual(f.read(), conf)

    def test_a_signed_release_is_installed_and_pinned(self):
        r = self.run_("install.sh")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertTrue(os.path.exists(self.home + "/ran"))
        os.remove(self.plugin + "/release.conf")
        r = self.run_("pin", TAG)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        with open(self.plugin + "/release.conf") as f:
            self.assertIn(f"tag={TAG}\ninstall_sha256={self.sha('install.sh')}\n", f.read())

    def test_no_signature(self):
        os.remove(self.assets + "/SHA256SUMS.sig")
        self.refused("SHA256SUMS.sig")

    def test_a_broken_signature(self):
        self.write(self.assets + "/SHA256SUMS.sig", "x" * 64)
        self.refused("isn't made with Ferry's release key")

    def test_another_keys_signature(self):
        self.sign(self.other)
        self.refused("isn't made with Ferry's release key")

    def test_a_file_changed_after_signing(self):
        # Pinned as it is now, so only the signed sums can tell
        self.write(self.assets + "/install.sh", 'touch "$HOME/evil"\n')
        self.conf()
        self.refused("install.sh of Ferry v9.9.9 isn't the file")

    def test_a_signed_release_other_than_the_pinned(self):
        self.write(self.assets + "/ferry-linux.tar.gz", "another tarball")
        self.sign(self.key)
        r = self.run_("install.sh")
        self.assertEqual((r.returncode, len(r.stderr.splitlines())), (1, 1))
        self.assertIn("doesn't match the sha256", r.stderr)
        self.assertFalse(os.path.exists(self.home + "/ran"))

    def test_ferry_from_needs_no_signature(self):
        os.remove(self.assets + "/SHA256SUMS.sig"); os.remove(self.assets + "/SHA256SUMS")
        r = self.run_("install.sh", FERRY_FROM=self.assets)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(self.home + "/ran"))


if __name__ == "__main__":
    unittest.main()
