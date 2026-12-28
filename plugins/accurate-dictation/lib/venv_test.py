#!/usr/bin/env python3
"""venv.sh: the server's venv gets a Python its packages support, installed when there is none, and is made again when
its Python or packages aren't the wanted ones; and `nightdrive update` does that (#6187). In a throwaway home with
made-up Pythons, dnf and sudo that log. Run through .github/ci/check.py --test."""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "venv.sh"
REPO = SCRIPT.parents[2]
WANTED = re.search(r"^PIP_PACKAGES=\((.*)\)$", SCRIPT.read_text(), re.M)[1]

# A Python of version V, as venv.sh calls one: its version, `-m venv` (a copy of itself), pip there and the packages
# installed (the file packages beside bin/)
PYTHON = r"""#!/bin/bash
V=@V@
venv=$(dirname "$(dirname "$0")")
case "$*" in
  -V) echo "Python $V.1" ;;
  "-I -S "*sys.version_info*) echo "$V" ;;
  *"-m venv --clear "*)
    d=${*: -1}; echo "venv $V" >>"$HOME/log"
    rm -rf "$d"; mkdir -p "$d/bin"; cp "$0" "$d/bin/python"; touch "$d/pip" ;;
  *"import pip"*) [[ -e $venv/pip ]] ;;
  *"-m pip install"*"--only-binary :all:"*) echo "pip $V" >>"$HOME/log"; echo "${@: -3}" >"$venv/packages" ;;
  *importlib.metadata*) [[ $(cat "$venv/packages" 2>/dev/null) == "${*: -3}" ]] ;;
  *) echo "unexpected: $*" >&2; exit 9 ;;
esac
"""
# dnf has the packages named in $HOME/repo; installing one puts its Python in place
DNF = r"""#!/bin/bash
case "$*" in
  "-q repoquery "*) [[ ! -e $HOME/offline ]] || { echo "Failed to download metadata" >&2; exit 1; }; grep -xF "$3" "$HOME/repo" || true ;;
  "install -y "*) echo "dnf $3" >>"$HOME/log"; mv "$HOME/later/$3" "$HOME/bin/$3" ;;
  *) exit 9 ;;
esac
"""


class Venv(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.venv = self.home / ".local/share/nightdrive/dictation/venv"
        self.script("bin/dnf", DNF)
        self.script("bin/sudo", '#!/bin/bash\n[[ $1 == -k ]] && { echo "sudo -k" >>"$HOME/log"; exit; }\nexec "$@"\n')
        # The test machine's own Pythons out of sight
        for v in ("3.14", "3.13", "3.12"):
            self.script(f"bin/python{v}", "#!/bin/bash\nexit 127\n")
        (self.home / "repo").write_text("")
        self.env = {"HOME": str(self.home), "PATH": f"{self.home}/bin:/usr/bin:/bin"}

    def script(self, path, text):
        f = self.home / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
        f.chmod(0o755)

    def python(self, name, version, where="bin"):
        self.script(f"{where}/{name}", PYTHON.replace("@V@", version))

    def old_venv(self, version, pip=True, packages=""):
        self.python("python", version, self.venv.relative_to(self.home) / "bin")
        if pip:
            (self.venv / "pip").touch()
        (self.venv / "packages").write_text(packages)

    def run_it(self, *args):
        (self.home / "log").write_text("")
        r = subprocess.run([str(SCRIPT), *args], env=self.env, capture_output=True, text=True, timeout=60)
        return r, (self.home / "log").read_text().splitlines()

    def check(self):
        r, log = self.run_it("--check")
        self.assertEqual(log, [])
        return r.returncode == 0

    def assert_made(self, *steps):
        self.assertFalse(self.check())
        r, log = self.run_it()
        self.assertEqual((r.returncode, log), (0, list(steps)), r.stderr)
        self.assertTrue(self.check())
        self.assertEqual(self.run_it()[1], [], "made again with nothing to do")

    def test_the_systems_python_when_it_fits(self):
        self.python("python3", "3.13")
        self.python("python3.14", "3.14")
        self.assert_made("venv 3.13", "pip 3.13")

    def test_the_newest_installed_that_fits(self):
        self.python("python3", "3.15")
        self.python("python3.13", "3.13")
        self.python("python3.12", "3.12")
        self.assert_made("venv 3.13", "pip 3.13")

    def test_installs_the_newest_dnf_has(self):
        self.python("python3", "3.15")
        self.python("python3.13", "3.13", "later")
        (self.home / "repo").write_text("python3.12\npython3.13\n")
        self.assert_made("dnf python3.13", "venv 3.13", "pip 3.13")

    def test_none_to_be_had_leaves_the_venv(self):
        self.python("python3", "3.15")
        self.old_venv("3.15")
        r, log = self.run_it()
        self.assertEqual((r.returncode, log), (1, []))
        self.assertIn("No Python", r.stderr)
        self.assertTrue((self.venv / "pip").exists())

    def test_a_failed_dnf_query_is_said_as_such(self):
        self.python("python3", "3.15")
        (self.home / "offline").touch()
        r, log = self.run_it()
        self.assertEqual((r.returncode, log), (1, []))
        self.assertIn("Failed to download metadata", r.stderr)
        self.assertNotIn("No Python", r.stderr)

    def test_a_venv_of_an_unsupported_python_is_made_again(self):
        # The one a failed install left on Fedora 45: its pip works, but finds no onnxruntime
        self.python("python3", "3.15")
        self.python("python3.14", "3.14")
        self.old_venv("3.15")
        self.assert_made("venv 3.14", "pip 3.14")

    def test_a_venv_without_pip_is_made_again(self):
        self.python("python3", "3.14")
        self.old_venv("3.14", pip=False)
        self.assert_made("venv 3.14", "pip 3.14")

    def test_other_versions_only_reinstall_the_packages(self):
        self.python("python3", "3.15")
        self.old_venv("3.14", packages="onnx-asr==0.1 onnxruntime==1.0 numpy==2.0")
        self.assert_made("pip 3.14")

    def test_as_wanted(self):
        self.old_venv("3.14", packages=WANTED)
        self.assertTrue(self.check())

    def update(self, part="", enabled=True, can_sudo=1):
        self.script("bin/systemctl", f"#!/bin/bash\nexit {0 if enabled else 1}\n")
        (self.home / "log").write_text("")
        r = subprocess.run(["bash", "-c", f"""set -uo pipefail
for f in {REPO}/bin/nightdrive.d/*.sh; do source "$f"; done
repo={REPO} can_sudo={can_sudo} missed=()
update_dictation {part}; echo "missed: ${{missed[*]}}" """], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return (self.home / "log").read_text().splitlines(), r.stdout

    def test_update_installs_the_python_first_and_drops_sudo_before_the_venv(self):
        self.python("python3", "3.15")
        self.python("python3.14", "3.14", "later")
        (self.home / "repo").write_text("python3.14\n")
        self.old_venv("3.15")
        for part in ("python", ""):
            self.assertEqual(self.update(part, enabled=False), ([], "missed: \n"))
        # No way to ask for the password: listed, and the second part doesn't try dnf again
        log, out = self.update("python", can_sudo=0)
        self.assertEqual(log, [])
        self.assertIn(f"missed: Accurate Dictation's Python: {SCRIPT} --python", out)
        log, out = self.update()
        self.assertEqual(log, ["sudo -k"])
        self.assertIn(f"missed: Accurate Dictation: {SCRIPT}", out)
        # Both parts as an update runs them, then nothing left to do
        self.assertEqual(self.update("python"), (["dnf python3.14"], "missed: \n"))
        self.assertEqual(self.update()[0], ["sudo -k", "venv 3.14", "pip 3.14"])
        self.assertEqual(self.update("python"), ([], "missed: \n"))
        self.assertEqual(self.update(), (["sudo -k"], "missed: \n"))


if __name__ == "__main__":
    unittest.main()
