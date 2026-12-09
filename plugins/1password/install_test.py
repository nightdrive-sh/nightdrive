#!/usr/bin/env python3
"""install.sh's key and signature checks and --update (#4812), with throwaway keys and stand-ins for curl, sudo, dnf and
pgrep: `.github/ci/check.py --test plugins/1password/install_test.py`.

The pinned key can't sign here, so a copy of install.sh pins a throwaway key and installs into a folder of the test's."""
import os
import shutil
import subprocess
import tarfile
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "install.sh")

# The download, by the URL's last part, from $FAKE/web; -D writes headers with the ETag in $FAKE/etag
CURL = r"""#!/bin/bash
out=/dev/stdout; head=; hdr=
while (($#)); do
  case $1 in
    -o) out=$2; shift ;;
    -D) hdr=$2; shift ;;
    -I) head=1 ;;
    https://*) url=$1 ;;
  esac
  shift
done
echo "${head:+HEAD }$url" >> "$FAKE/curl.log"
[[ -n $hdr ]] && printf 'HTTP/2 200\r\netag: %s\r\n\r\n' "$(cat "$FAKE/etag")" > "$hdr"
[[ -n $head ]] && exit 0
f=$FAKE/web/${url##*/}
[[ -f $f ]] || exit 22
cat "$f" > "$out"
"""
# The system's parts are only logged; the app's folder (the test's) is written for real
SUDO = r"""#!/bin/bash
echo "$*" >> "$FAKE/sudo.log"
case $1 in
  chown|dnf|install) ;;
  tee) [[ $2 == /etc/* ]] && cat > /dev/null || tee "${@:2}" ;;
  *) "$@" ;;
esac
"""
PGREP = '#!/bin/sh\n[ -e "$FAKE/running" ]\n'
OK = "#!/bin/sh\nexit 0\n"


def gpg(home, *args, data=None):
    return subprocess.run(["gpg", "--homedir", home, "--batch", "--quiet", *args], input=data,
                          capture_output=True, check=True).stdout


@unittest.skipUnless(shutil.which("gpg"), "needs gpg")
class Install(unittest.TestCase):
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
        self.app = self.path("opt/1Password")
        for d in ("bin", "web", "opt", "home/.config/hypr/scripts", "home/.config/fuzzel"):
            os.makedirs(self.path(d))
        for name, text in (("bin/curl", CURL), ("bin/sudo", SUDO), ("bin/pgrep", PGREP),
                           ("home/.config/hypr/scripts/autostart", OK), ("home/.config/fuzzel/sync-apps", OK)):
            self.write(name, text, 0o755)
        with open(SCRIPT) as f:
            text = f.read()
        pinned = f"FINGERPRINT={self.fpr['pinned']}"
        text = text.replace("FINGERPRINT=3FEF9748469ADBE15DA7CA80AC2D62742012EA22", pinned)
        text = text.replace("DIR=/opt/1Password", f"DIR={self.app}")
        self.assertIn(pinned, text)
        self.script = self.write("install.sh", text, 0o755)
        self.publish("v1")
        self.env = {"HOME": self.path("home"), "FAKE": self.dir, "PATH": self.path("bin") + ":" + os.environ["PATH"]}

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, text, mode=0o644):
        with open(self.path(name), "wb" if isinstance(text, bytes) else "w") as f:
            f.write(text)
        os.chmod(self.path(name), mode)
        return self.path(name)

    def publish(self, version, signer="pinned", keys=("pinned",)):
        """1Password's download: a tarball whose app prints VERSION, its signature by SIGNER, and a key file of KEYS."""
        src = self.path("src/1password-" + version)
        os.makedirs(src, exist_ok=True)
        with open(os.path.join(src, "1password"), "w") as f:
            f.write(f"#!/bin/sh\necho {version}\n")
        os.chmod(os.path.join(src, "1password"), 0o755)
        with open(os.path.join(src, "after-install.sh"), "w") as f:
            f.write("true\n")
        tarball = self.path("web/1password-latest.tar.gz")
        with tarfile.open(tarball, "w:gz") as t:
            t.add(src, arcname="1password-" + version)
        sig = gpg(self.home, "--local-user", self.fpr[signer], "--detach-sign", "--output", "-", tarball)
        self.write("web/1password-latest.tar.gz.sig", sig)
        self.write("web/1password.asc", b"".join(self.pub[k] for k in keys))
        self.write("etag", f'"{version}"')

    def run_script(self, *args):
        for log in ("curl.log", "sudo.log"):
            if os.path.exists(self.path(log)):
                os.remove(self.path(log))
        return subprocess.run([self.script, *args], env=self.env, capture_output=True, text=True, timeout=60)

    def log(self, name):
        try:
            with open(self.path(name)) as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def installed(self):
        app = os.path.join(self.app, "1password")
        return subprocess.run([app], capture_output=True, text=True).stdout.strip() if os.path.exists(app) else None

    def test_installs_what_the_pinned_key_signed(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.installed(), "v1")
        with open(os.path.join(self.app, ".nightdrive-etag")) as f:
            self.assertEqual(f.read().strip(), '"v1"')
        # The repo's key is the checked file, not a URL dnf would import from
        self.assertIn("install -m644", self.log("sudo.log"))

    def test_a_second_key_beside_the_pinned_one_stops_it(self):
        # The review's case: the pinned key is in the file, and the other one's signature verifies with it
        self.publish("v1", signer="other", keys=("pinned", "other"))
        r = self.run_script()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("alone", r.stderr)
        self.assertIsNone(self.installed())
        self.assertEqual(self.log("sudo.log"), "")

    def test_a_signature_by_another_key_stops_it(self):
        self.publish("v1", signer="other")
        r = self.run_script()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("isn't signed", r.stderr)
        self.assertIsNone(self.installed())
        self.assertEqual(self.log("sudo.log"), "")

    def test_update_only_when_the_download_changed(self):
        self.assertEqual(self.run_script().returncode, 0)
        r = self.run_script("--update")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("up to date", r.stdout)
        self.assertNotIn("\nhttps://", "\n" + self.log("curl.log"))   # only a HEAD request
        self.publish("v2")
        r = self.run_script("--update")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.installed(), "v2")
        self.assertNotIn("dnf", self.log("sudo.log"))

    def test_update_waits_for_a_running_app(self):
        self.assertEqual(self.run_script().returncode, 0)
        self.publish("v2")
        self.write("running", "")
        r = self.run_script("--update")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("quit 1Password", r.stderr)
        self.assertEqual(self.installed(), "v1")

    def test_update_keeps_the_signature_check(self):
        self.assertEqual(self.run_script().returncode, 0)
        self.publish("v2", signer="other")
        r = self.run_script("--update")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.installed(), "v1")


if __name__ == "__main__":
    unittest.main()
