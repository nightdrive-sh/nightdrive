#!/usr/bin/env python3
"""nightdrive plugins off|on NAME (#5021): --here leaves a value of this machine's own only while it differs from the
shared one, as does a plain off|on of a plugin with such a value (#5032), so another machine's later change reaches this
one; and a unit systemd doesn't know here isn't stopped or complained about. In a throwaway HOME, with systemctl as a
stub that logs: UNITS is the loaded ones, and an unset UNITS a machine with no user systemd.
Run through .github/ci/check.py --test bin/nightdrive.d/plugin_switch_test.py."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ND = os.path.join(os.path.dirname(os.path.dirname(HERE)), "bin/nightdrive")
SETTINGS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "config/hypr/scripts/ndsettings.py")
sys.path.insert(0, os.path.dirname(SETTINGS))
import ndsync_test as sync  # noqa: E402  # its machines and Hub; as a module, so its own tests don't run here too

SYSTEMCTL = """#!/bin/bash
[[ -v UNITS ]] || exit 1
[[ $1 == --user ]] && shift
known() { [[ " $UNITS " == *" $1 "* ]]; }
case $1 in
  show) if known "${!#}"; then printf 'LoadState=loaded\\nActiveState=active\\n'
        else printf 'LoadState=not-found\\nActiveState=inactive\\n'; fi ;;
  stop) shift; echo "stop $*" >> "$LOG"; for u; do known "$u" || exit 5; done ;;
  is-active|is-enabled) exit 3 ;;
esac
"""
SERVICE, TIMER = "nightdrive-keep-awake.service", "nightdrive-keep-awake-end.timer"


class PluginSwitch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.home = os.path.join(tmp.name, "home"); os.makedirs(self.home)
        self.log = os.path.join(tmp.name, "log")
        stubs = os.path.join(tmp.name, "stubs"); os.makedirs(stubs)
        for n, text in (("systemctl", SYSTEMCTL), ("qs", "#!/bin/sh\n"), ("hyprctl", "#!/bin/sh\n")):
            p = os.path.join(stubs, n)
            with open(p, "w") as f: f.write(text)
            os.chmod(p, 0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "HYPRLAND_", "WAYLAND_", "DBUS_"))}
        self.env = {**env, "HOME": self.home, "LOG": self.log, "NIGHTDRIVE_SIGNALS": "true", "NIGHTDRIVE_HOST": "desk",
                    "PATH": f"{stubs}:/usr/bin:/bin"}

    def switch(self, *args, units=""):
        env = dict(self.env) if units is None else {**self.env, "UNITS": units}
        r = subprocess.run([ND, "plugins", *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def own(self):
        r = subprocess.run([SETTINGS, "overrides", "--json"], env=self.env, capture_output=True, text=True, check=True)
        return json.loads(r.stdout)["overrides"].get("plugins", {})

    def stops(self):
        try:
            with open(self.log) as f: return f.read()
        except FileNotFoundError: return ""

    def test_units_not_loaded_need_no_stopping(self):
        out = self.switch("off", "keep-awake", "--here")
        self.assertIn("is off: hidden from the desktop. Still", out)
        self.assertEqual(self.stops(), "")

    def test_the_loaded_ones_stop(self):
        out = self.switch("off", "keep-awake", "--here", units=SERVICE)
        self.assertIn(f", {SERVICE} stopped.", out)
        self.assertEqual(self.stops(), f"stop {SERVICE}\n")

    def test_no_user_systemd_is_said(self):
        out = self.switch("off", "keep-awake", "--here", units=None)
        self.assertIn("no user systemd?", out)
        self.assertIn(TIMER, out)

    def test_here_undoes_here(self):
        self.switch("off", "keep-awake", "--here")
        self.assertEqual(self.own(), {"keep-awake": "off"})
        self.assertIn("is on again", self.switch("on", "keep-awake", "--here"))
        self.assertEqual(self.own(), {})

    def test_here_undoes_here_when_off_everywhere(self):
        self.switch("off", "keep-awake")
        self.assertEqual(self.own(), {})
        self.switch("on", "keep-awake", "--here")
        self.assertEqual(self.own(), {"keep-awake": "on"})
        self.assertIn("is off", self.switch("off", "keep-awake", "--here"))
        self.assertEqual(self.own(), {})

    def test_another_plugins_value_stays(self):
        self.switch("off", "keep-awake", "--here"); self.switch("off", "disk-usage", "--here")
        self.switch("on", "keep-awake", "--here")
        self.assertEqual(self.own(), {"disk-usage": "off"})

    def test_plain_on_undoes_off_here(self):
        self.assertIn("plugins on keep-awake brings it back", self.switch("off", "keep-awake", "--here"))
        self.assertIn("is on again", self.switch("on", "keep-awake"))
        self.assertEqual(self.own(), {})
        self.switch("off", "keep-awake")         # nothing of its own left: off is the shared one's again
        self.assertEqual(self.own(), {})

    def test_plain_off_undoes_on_here(self):
        self.switch("off", "keep-awake"); self.switch("on", "keep-awake", "--here")
        self.assertIn("is off", self.switch("off", "keep-awake"))
        self.assertEqual(self.own(), {})

    def test_a_null_left_before_goes_with_the_next_on(self):
        subprocess.run([SETTINGS, "override", "--no-apply", "plugins", "keep-awake="], env=self.env, check=True,
                       capture_output=True)
        self.assertEqual(self.own(), {"keep-awake": None})
        self.switch("on", "keep-awake")
        self.assertEqual(self.own(), {})

    def test_an_own_value_that_differs_stays(self):
        own = os.path.join(self.home, ".config/nightdrive/settings/machines/desk/plugins.json")
        self.switch("off", "keep-awake", "--here")
        self.switch("off", "keep-awake")         # the shared one is on: this machine's own off holds
        self.assertEqual(self.own(), {"keep-awake": "off"})
        self.switch("on", "keep-awake")
        self.assertFalse(os.path.exists(own))

    def test_another_machines_later_off_comes_here(self):
        """Two machines and a Hub: off --here, plain on, then the other's shared off."""
        hub = sync.testhub.TestHub(); self.addCleanup(hub.stop)
        a, b = sync.Machine("a"), sync.Machine("b")
        for m in (a, b):
            self.addCleanup(m.close)
            m.env.update({k: self.env[k] for k in ("PATH", "LOG", "NIGHTDRIVE_SIGNALS")}, NIGHTDRIVE_HOST=m.name, UNITS="")
            m.put("bar", {"opacity": 100})
            m.run("join", hub.url)
            m.nsync("join", "--name", m.name)

        def nd(m, *args):
            r = subprocess.run([ND, "plugins", *args], env=m.env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        marker = os.path.join(a.home, ".local/state/nightdrive/plugins-off/keep-awake")
        nd(a, "off", "keep-awake", "--here"); a.nsync(); b.nsync()
        nd(a, "on", "keep-awake"); a.nsync(); b.nsync()
        self.assertFalse(os.path.exists(marker))
        a.applied()
        nd(b, "off", "keep-awake"); b.nsync(); a.nsync()
        self.assertEqual(a.applied(), ["plugins.json"])
        nd(a, "apply")                           # what the sync runs for it, only recorded in a test
        self.assertTrue(os.path.exists(marker))


if __name__ == "__main__":
    unittest.main()
