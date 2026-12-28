#!/usr/bin/env python3
"""localsend and airplay-receiver enable|disable (#6202): disable turns the plugin off on this machine and leaves it
installed (its unit enabled), so sync's list of programs keeps it and doesn't call it missing; enable turns it on again.
In a throwaway HOME, with systemctl as a stub that keeps the enabled and running units as files.
Run through .github/ci/check.py --test bin/nightdrive.d/receiver_switch_test.py."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ND = os.path.join(ROOT, "bin/nightdrive")
PROGRAMS = os.path.join(ROOT, "config/hypr/scripts/ndsync_programs.py")
SETTINGS = os.path.join(ROOT, "config/hypr/scripts/ndsettings.py")
SYSTEMCTL = """#!/bin/bash
[[ ! -v NO_SYSTEMD ]] || { echo "Failed to connect to user scope bus" >&2; exit 1; }
now="" quiet="" args=()
for a; do case $a in --now) now=1 ;; -q) quiet=1 ;; -*) ;; *) args+=("$a") ;; esac; done
u=${args[-1]:-}; u=${u##*/}      # show -p A -p B UNIT
case ${args[0]:-} in
  enable) touch "$STATE/enabled-$u"; [[ -z $now ]] || touch "$STATE/active-$u" ;;
  disable) rm -f "$STATE/enabled-$u"; [[ -z $now ]] || rm -f "$STATE/active-$u" ;;
  start) touch "$STATE/active-$u" ;;
  stop) for u in "${args[@]:1}"; do [[ -e $STATE/enabled-$u ]] || exit 5; rm -f "$STATE/active-$u"; done ;;
  is-enabled) [[ -e $STATE/enabled-$u ]] || exit 1; [[ -n $quiet ]] || echo enabled ;;
  is-active) [[ -e $STATE/active-$u ]] || exit 3 ;;
  show) if [[ -e $STATE/enabled-$u ]]; then printf 'LoadState=loaded\\nActiveState=active\\n'
        else printf 'LoadState=not-found\\nActiveState=inactive\\n'; fi ;;
esac
"""
PLUGINS = {"localsend": "nightdrive-localsend.service", "airplay-receiver": "nightdrive-airplay.service"}


@unittest.skipUnless(shutil.which("openssl"), "needs openssl")
class ReceiverSwitch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home, self.state = os.path.join(tmp.name, "home"), os.path.join(tmp.name, "state")
        stubs = os.path.join(tmp.name, "stubs")
        for d in (self.home, self.state, stubs):
            os.makedirs(d)
        for n, text in (("systemctl", SYSTEMCTL), ("qs", "#!/bin/sh\n"), ("hyprctl", "#!/bin/sh\n"),
                        ("uxplay", "#!/bin/sh\n")):
            p = os.path.join(stubs, n)
            with open(p, "w") as f:
                f.write(text)
            os.chmod(p, 0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "HYPRLAND_", "WAYLAND_", "DBUS_"))}
        self.env = {**env, "HOME": self.home, "STATE": self.state, "NIGHTDRIVE_SIGNALS": "true", "NIGHTDRIVE_HOST": "desk",
                    "PATH": f"{stubs}:/usr/bin:/bin"}

    def run_(self, *cmd):
        r = subprocess.run(cmd, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def command(self, plugin, *args):
        return self.run_(os.path.join(ROOT, "plugins", plugin, "bin", plugin), *args)

    def unit(self, what, plugin):
        return os.path.exists(os.path.join(self.state, f"{what}-{PLUGINS[plugin]}"))

    def row(self, plugin):
        """(installed, off) as `nightdrive plugins` says them: sync goes by the first."""
        for line in self.run_(ND, "plugins").splitlines():
            f = line.split("\t")
            if f[0] == plugin:
                return f[6], f[9]
        self.fail("no " + plugin)

    def setting(self, *args):
        return json.loads(self.run_(SETTINGS, "get", *args) or "{}")

    def test_off_and_on_again(self):
        for p in PLUGINS:
            with self.subTest(p):
                self.command(p, "enable")
                self.assertEqual((self.row(p), self.command(p, "status").strip()), (("1", "0"), "on"))
                self.run_("python3", "-I", PROGRAMS, "add", "plugin", p)
                self.command(p, "disable")
                self.assertFalse(self.unit("active", p))
                self.assertEqual(self.row(p), ("1", "1"))
                self.assertIn("off (turned off", self.command(p, "status"))
                self.assertIn("plugin:" + p, self.setting("programs"))
                self.assertNotIn(p, self.setting("--shared", "plugins"))     # the other machines' stays on
                self.command(p, "enable")
                self.assertTrue(self.unit("active", p))
                self.assertEqual((self.row(p), self.command(p, "status").strip()), (("1", "0"), "on"))
                self.assertNotIn(p, self.setting("plugins"))

    def test_not_installed_is_not_marked_off(self):
        for p in PLUGINS:
            with self.subTest(p):
                self.command(p, "disable")
                self.assertEqual(self.row(p), ("0", "0"))

    def test_no_systemd_to_ask_is_said(self):
        for p in PLUGINS:
            with self.subTest(p):
                self.command(p, "enable")
                r = subprocess.run([os.path.join(ROOT, "plugins", p, "bin", p), "disable"], capture_output=True, text=True,
                                   env={**self.env, "NO_SYSTEMD": "1"}, stdin=subprocess.DEVNULL)
                self.assertEqual(r.returncode, 1)
                self.assertIn("Failed to connect", r.stderr)


if __name__ == "__main__":
    unittest.main()
