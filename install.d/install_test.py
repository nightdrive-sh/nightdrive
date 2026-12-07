#!/usr/bin/env python3
"""install.sh's parts: no colours outside a terminal, what stops it says what to do, and the user's own files and the
way back are listed, also over two runs. Run through .github/ci/check.py --test install.d/install_test.py."""
import os, pty, re, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SETUP = f'set -euo pipefail; repo={REPO}; again="cd ~/dotfiles && ./install.sh --vm"; other_dm=0\n' \
        f'for f in say changes parts plan; do . "{HERE}/$f.sh"; done\n'
ESC = "\x1b["


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        self.env = {**os.environ, "HOME": self.home, "TERM": "xterm"}
        self.env.pop("NO_COLOR", None)

    def sh(self, script, **env):
        return subprocess.run(["bash", "-c", SETUP + script], env={**self.env, **env}, capture_output=True, text=True)

    def on_tty(self, script, **env):
        m, s = pty.openpty()
        p = subprocess.Popen(["bash", "-c", SETUP + script], env={**self.env, **env}, stdin=s, stdout=s, stderr=s)
        os.close(s); out = b""
        while True:
            try: d = os.read(m, 4096)
            except OSError: break
            if not d: break
            out += d
        os.close(m); p.wait()
        return out.decode()

    def test_colours_only_on_a_terminal(self):
        say = 'phase One; step Two; row A b; warn C'
        self.assertNotIn(ESC, self.sh(say).stdout)
        self.assertIn(ESC, self.on_tty(say))
        self.assertNotIn(ESC, self.on_tty(say, NO_COLOR="1"))
        self.assertNotIn(ESC, self.on_tty(say, TERM="dumb"))

    def test_a_failure_says_where_and_what_to_do(self):
        r = self.sh('started=1; watch_errors; phase Packages; step "Fedora\'s packages"; false; echo never')
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("never", r.stdout)
        self.assertIn("stopped at: Packages > Fedora's packages", r.stderr)
        self.assertIn("cd ~/dotfiles && ./install.sh --vm", r.stderr)
        self.assertIn("login screen and the boot splash are still as they were", r.stderr)

    def test_a_failure_in_a_pipe_stops_it_too(self):
        r = self.sh('started=1; watch_errors; phase A; step B; { echo "==> X"; exit 3; } | as_steps; echo never')
        self.assertEqual(r.returncode, 3)
        self.assertIn("  -> X", r.stdout)
        self.assertNotIn("never", r.stdout)

    def test_nothing_more_said_before_it_started(self):
        r = self.sh('watch_errors; die "No dnf" "Get Fedora"')
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr, "Error: No dnf\n       Get Fedora\n")

    def test_changes_are_kept_over_two_runs(self):
        bak = f"{self.home}/.config/kitty.bak-1"
        os.makedirs(bak)
        self.sh(f'changed SSH "turned off" "ssh back"; changed Boot old x; echo {bak} >> "$NIGHTDRIVE_KEPT"; '
                f'echo {self.home}/gone.bak-2 >> "$NIGHTDRIVE_KEPT"')
        r = self.sh(f'changed Boot "a splash" "splash off"; echo {bak} >> "$NIGHTDRIVE_KEPT"; save_report; show_changes')
        self.assertEqual(r.returncode, 0, r.stderr)
        for t in ("turned off", "ssh back", "a splash", "splash off"): self.assertIn(t, r.stdout)
        self.assertNotIn("old", r.stdout)
        self.assertEqual(r.stdout.count("~/.config/kitty.bak-1"), 1)
        self.assertNotIn("gone", r.stdout)            # put back or deleted since
        with open(f"{self.home}/.local/state/nightdrive/install.txt") as f: self.assertIn("ssh back", f.read())

    def test_gtk_before_is_put_back(self):
        ini = f"{self.home}/.config/gtk-3.0/settings.ini"
        os.makedirs(os.path.dirname(ini))
        with open(ini, "w") as f: f.write("[Settings]\ngtk-font-name=Cantarell 12\n")
        # A stand-in gsettings: no schemas, as in CI
        r = self.sh('gsettings() { return 1; }; save_gtk; cat "$CHANGES"')
        self.assertIn("GTK apps", r.stdout, r.stderr)
        with open(ini, "w") as f: f.write("Nightdrive's")
        back = f"{self.home}/.local/state/nightdrive/gtk-before-install.sh"
        subprocess.run(["bash", back], env=self.env, check=True)
        with open(ini) as f: self.assertEqual(f.read(), "[Settings]\ngtk-font-name=Cantarell 12\n")
        self.sh('gsettings() { return 1; }; save_gtk')   # a second run doesn't write Nightdrive's over it
        with open(back) as f: self.assertIn("base64 -d", f.read())

    def test_firefox_user_js_of_ones_own_is_kept(self):
        p = f"{self.home}/.config/mozilla/firefox/a.default-release"
        os.makedirs(p)
        with open(p + "/user.js", "w") as f: f.write("mine")
        kept = self.home + "/kept"
        for _ in range(2):
            subprocess.run([REPO + "/config/hypr/scripts/firefox-prefs", "apply"], check=True, stdout=subprocess.DEVNULL,
                           env={**self.env, "NIGHTDRIVE_KEPT": kept})
        baks = [f for f in os.listdir(p) if f.startswith("user.js.bak-")]
        self.assertEqual(len(baks), 1)                # the second run's is Nightdrive's own
        with open(f"{p}/{baks[0]}") as f: self.assertEqual(f.read(), "mine")
        with open(kept) as f: self.assertEqual(f.read(), f"{p}/{baks[0]}\n")

    def test_tuned_ppd_is_left_out_beside_tlp(self):
        """dnf refuses the whole list with it: TLP and power-profiles-daemon conflict with it (#4542)."""
        rpm = self.home + "/rpm"
        for have, left_out in (("none", False), ("tlp", True), ("power-profiles-daemon", True)):
            with open(rpm, "w") as f: f.write(f'#!/bin/bash\n[[ $2 == {have} ]]\n')
            os.chmod(rpm, 0o755)
            r = subprocess.run([REPO + "/config/system/packages", REPO + "/packages.txt", self.home + "/no-such-list"],
                               env={**self.env, "PATH": self.home + ":" + self.env["PATH"]}, capture_output=True, text=True)
            names = r.stdout.split("\n")
            self.assertEqual("tuned-ppd" not in names, left_out, have)
            self.assertIn("kitty", names)

    def test_the_default_run_removes_nothing(self):
        with open(REPO + "/install.sh") as f: src = f.read()
        self.assertTrue(re.search(r"^remove=0$", src, re.M))


if __name__ == "__main__":
    unittest.main()
