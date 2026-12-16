#!/usr/bin/env python3
"""nightdrive update's Ferry step asks for no password of its own when it needn't (#5254): Ferry's installer comes from
Ferry's repo and gets the sudo timestamp dropped, so Tailscale's operator setting it asks sudo for is set first, with
sudo still cached, while tailscaled answers and Ferry is due an update, and its packages come
with New packages. In a throwaway HOME, with sudo, tailscale and Ferry's installer as stubs
that log. Run through .github/ci/check.py --test bin/nightdrive.d/ferry_update_test.py."""
import os, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))

LOG = 'printf "%s" "${0##*/}" >> "$LOG"; printf " %s" "$@" >> "$LOG"; echo >> "$LOG"\n'
# tailscale debug prefs: $PREFS, or fails as with no tailscaled when it's unset
TAILSCALE = '#!/bin/bash\n' + LOG + '[[ -n ${PREFS:-} ]] || exit 1; [[ $1 == debug ]] && printf "%s\\n" "$PREFS"; exit 0\n'


class FerryUpdate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        t = tmp.name
        self.home = os.path.join(t, "home"); os.makedirs(self.home)
        self.log = os.path.join(t, "log")
        stubs = os.path.join(t, "stubs"); os.makedirs(stubs)
        for n, body in (("sudo", "#!/bin/bash\n" + LOG), ("tailscale", TAILSCALE)):
            with open(os.path.join(stubs, n), "w") as f: f.write(body)
            os.chmod(os.path.join(stubs, n), 0o755)
        # A repo whose Ferry installer only logs: the real one would download Ferry
        self.fake = os.path.join(t, "repo"); os.makedirs(os.path.join(self.fake, "plugins/ferry"))
        inst = os.path.join(self.fake, "plugins/ferry/install.sh")
        # --current answers $CURRENT (not the pinned release unless set), unlogged
        with open(inst, "w") as f:
            f.write('#!/bin/bash\n[[ $1 == --current ]] && exit "${CURRENT:-1}"\n'
                    + LOG.replace('"${0##*/}"', '"ferry-install"'))
        os.chmod(inst, 0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "HYPRLAND_", "WAYLAND_", "DBUS_"))}
        self.env = {**env, "HOME": self.home, "LOG": self.log, "USER": "tester", "NIGHTDRIVE_SIGNALS": "true",
                    "PATH": f"{stubs}:/usr/bin:/bin"}

    def step(self, can_sudo=1, prefs=None, current=False):
        env = dict(self.env, CURRENT="0" if current else "1")
        if prefs is not None: env["PREFS"] = prefs
        script = (f'set -uo pipefail; repo={REPO}; scripts=$repo/config/hypr/scripts\n'
                  'for f in "$repo"/bin/nightdrive.d/*.sh; do source "$f"; done\n'
                  f'repo={self.fake}; can_sudo={can_sudo}; missed=()\n'
                  'update_ferry; printf "missed: %s\\n" "${missed[@]}"\n')
        r = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        try:
            with open(self.log) as f: calls = [c for c in f.read().splitlines() if not c.startswith("tailscale")]
        except FileNotFoundError: calls = []
        return calls, r.stdout + r.stderr

    def test_operator_set_before_sudo_is_dropped(self):
        calls, out = self.step(prefs='{\n  "OperatorUser": "",\n  "WantRunning": false\n}')
        self.assertEqual(calls, ["sudo tailscale set --operator=tester", "sudo -k", "ferry-install --update"])
        self.assertIn("publish Ferry on the tailnet", out)

    def test_operator_already_set(self):
        calls, _ = self.step(prefs='{\n  "OperatorUser": "tester"\n}')
        self.assertEqual(calls, ["sudo -k", "ferry-install --update"])

    def test_up_to_date_leaves_the_operator_alone(self):
        # Ferry's installer touches it only when it updates: no skipped step on every update without a terminal
        calls, out = self.step(can_sudo=0, prefs='{\n  "OperatorUser": ""\n}', current=True)
        self.assertEqual(calls, ["sudo -k", "ferry-install --update"])
        self.assertNotIn("missed: Ferry", out)

    def test_tailscaled_not_answering(self):
        calls, _ = self.step()
        self.assertEqual(calls, ["sudo -k", "ferry-install --update"])

    def test_no_terminal_lists_it(self):
        calls, out = self.step(can_sudo=0, prefs='{\n  "OperatorUser": ""\n}')
        self.assertEqual(calls, ["sudo -k", "ferry-install --update"])
        self.assertIn("missed: Ferry: sudo tailscale set --operator=tester", out)

    def test_new_packages_take_ferrys(self):
        # Ferry's install.sh --packages go to New packages' dnf install when the Ferry step runs (openssl on Fedora
        # Minimal), and not to plugin.conf's packages=, which marks them as the user's (glib2, gtk4 in System › Remove)
        with open(os.path.join(HERE, "update.sh")) as f: body = f.read()
        self.assertIn('ferry_here && ferry_pk=$("$repo/plugins/ferry/install.sh" --packages', body)
        self.assertRegex(body, r'for p in \$want \$ferry_pk( \$\w+)*; do rpm')   # others may follow (OCR's, #5267)
        r = subprocess.run([os.path.join(REPO, "plugins/ferry/install.sh"), "--packages"], env=self.env,
                           capture_output=True, text=True, check=True)
        self.assertIn("openssl", r.stdout.split())
        with open(os.path.join(REPO, "plugins/ferry/plugin.conf")) as f:
            self.assertNotIn("glib2", f.read())

if __name__ == "__main__":
    unittest.main()
