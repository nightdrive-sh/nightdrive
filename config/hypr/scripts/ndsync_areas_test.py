#!/usr/bin/env python3
"""The region, the clock, the launcher's settings and the startup apps in the settings sync (#6184): their files from
before move into the shared folder losing nothing, the scripts read and write them there, and a machine that joins gets
them from the first one, locale.conf written, its wallpaper as it was. Two throwaway machines and a Hub in memory
(ndsync_test.py's); what the region tells the session (hyprctl, systemctl …) goes to fakes on PATH.

    .github/ci/check.py --test config/hypr/scripts/ndsync_areas_test.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../../.."))
sys.path.insert(0, HERE)
import ndsync_show  # noqa: E402
import ndsync_test as base  # noqa: E402

PASSWORDS = "com.onepassword.OnePassword.desktop"
ND = ".local/state/nightdrive/"
CONF = ".config/locale.conf"


class Machine(base.Machine):
    """A machine with the desktop's scripts, whose region is applied for real."""
    def __init__(self, name):
        super().__init__(name)
        del self.env["NIGHTDRIVE_SYNC_APPLY_LOG"]
        fakes = os.path.join(self.home, "fakes")
        os.makedirs(fakes)
        for tool in ("hyprctl", "systemctl", "dbus-update-activation-environment", "qs"):
            with open(os.path.join(fakes, tool), "w") as f:
                f.write('#!/bin/sh\necho "${0##*/} $*" >> "$HOME/told"\n')
            os.chmod(os.path.join(fakes, tool), 0o755)
        self.env["PATH"] = fakes + ":" + self.env["PATH"]
        self.env["XDG_DATA_DIRS"] = os.path.join(self.home, "share")
        os.makedirs(os.path.join(self.home, ".config"), exist_ok=True)
        for d in ("hypr", "topbar"):
            os.symlink(os.path.join(ROOT, "config", d), os.path.join(self.home, ".config", d))

    def write(self, rel, text):
        p = os.path.join(self.home, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)

    def read(self, rel):
        try:
            with open(os.path.join(self.home, rel)) as f:
                return f.read()
        except FileNotFoundError:
            return None

    def sh(self, script, *args):
        r = subprocess.run([os.path.join(self.home, ".config", script), *args], env=self.env, capture_output=True,
                           text=True, timeout=60, stdin=subprocess.DEVNULL)
        if r.returncode:
            raise AssertionError("%s: %s %s: %s" % (self.name, script, " ".join(args), r.stderr))
        return r.stdout.strip()

    def nds(self, *args):
        return self.sh("hypr/scripts/ndsettings.py", *args)

    def region(self, *args):
        return self.sh("hypr/scripts/region", *args)

    def autostart(self, *args):
        return self.sh("hypr/scripts/autostart", *args).split()

    def shared(self, area):
        return json.loads(self.nds("get", "--shared", area))

    def before(self):
        """The files as they were before the areas moved."""
        self.write(CONF, "LANG=en_US.UTF-8\nLC_TIME=fi_FI.UTF-8\n")
        self.write(ND + "clock-mode", "2\n")
        self.write(ND + "date-style", "iso\n")
        self.write(ND + "launcher.json", '{"fuzzy":false,"comma":true,"maps":true}\n')
        self.write(ND + "autostart", "slack.desktop\nwebapp-mail.desktop\n")


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class Areas(unittest.TestCase):
    def machine(self, name):
        m = Machine(name)
        self.addCleanup(m.close)
        return m


class Moving(Areas):
    def test_the_old_files_move_in_and_nothing_is_lost(self):
        a = self.machine("a")
        a.before()
        out = a.nds("migrate")
        self.assertIn("read ~/.config/locale.conf", out)
        self.assertIn("moved ~/.local/state/nightdrive/autostart", out)
        self.assertEqual(a.shared("region"), {"region": "fi"})
        self.assertEqual(a.shared("clock"), {"mode": 2, "style": "iso"})
        self.assertEqual(a.shared("launcher"), {"fuzzy": False, "comma": True, "maps": True})
        self.assertEqual(a.autostart("list"), ["slack.desktop", "webapp-mail.desktop"])
        self.assertEqual(a.read(CONF), "LANG=en_US.UTF-8\nLC_TIME=fi_FI.UTF-8\n")      # other programs read it
        for name in ("clock-mode", "date-style", "launcher.json", "autostart"):
            self.assertIsNone(a.read(ND + name), name)
        self.assertEqual(a.nds("migrate"), "")

    def test_the_scripts_move_their_own(self):
        a = self.machine("a")
        a.before()
        self.assertEqual(a.sh("topbar/scripts/clock", "style"), "iso")
        self.assertRegex(a.sh("topbar/scripts/clock"), r"^\d\d-\d\d \d{1,2}:\d\d$")      # format 2, the ISO day
        a.sh("topbar/scripts/clock", "next")
        a.sh("topbar/scripts/clock", "style", "auto")
        self.assertEqual(a.shared("clock"), {"mode": 3, "style": "auto"})
        self.assertRegex(a.sh("topbar/scripts/clock"), r"^\d{1,2}:\d\d$")
        a.sh("topbar/scripts/clock", "next")
        self.assertEqual(a.shared("clock")["mode"], 0)

    def test_a_locale_that_is_no_region_stays(self):
        a = self.machine("a")
        a.write(CONF, "LC_TIME=de_AT.UTF-8\n")
        a.nds("migrate")
        self.assertEqual(a.shared("region"), {})
        a.region("apply")
        self.assertEqual(a.read(CONF), "LC_TIME=de_AT.UTF-8\n")

    def test_a_region_chosen_in_the_file_since_is_taken(self):
        a = self.machine("a")
        a.region("set", "fi")
        self.assertEqual((a.shared("region"), a.read(CONF)), ({"region": "fi"}, "LC_TIME=fi_FI.UTF-8\n"))
        a.write(CONF, "LC_TIME=sv_SE.UTF-8\n")          # the stable channel's code, or an editor
        a.nds("migrate")
        self.assertEqual(a.shared("region"), {"region": "se"})

    def test_a_region_synced_before_the_code_knew_it(self):
        a = self.machine("a")
        a.put("region", {"region": "fi"})
        for conf in ("LANG=C.UTF-8\nLC_TIME=en_US.UTF-8\n", "LANG=C.UTF-8\n"):
            a.write(CONF, conf)
            os.utime(os.path.join(a.home, CONF), (1, 1))
            if a.read(ND + "region-seen"):
                os.remove(os.path.join(a.home, ND + "region-seen"))
            a.nds("migrate")
            self.assertEqual((a.shared("region"), a.region()), ({"region": "fi"}, "fi"))
            self.assertEqual(a.read(CONF), "LANG=C.UTF-8\nLC_TIME=fi_FI.UTF-8\n")

    def test_a_region_chosen_after_the_one_synced(self):
        a = self.machine("a")
        a.put("region", {"region": "fi"})
        os.utime(os.path.join(a.settings, "region.json"), (1, 1))
        a.write(CONF, "LC_TIME=sv_SE.UTF-8\n")
        a.nds("migrate")
        self.assertEqual((a.shared("region"), a.region()), ({"region": "se"}, "se"))

    def test_an_update_leaves_a_locale_written_by_hand(self):
        a = self.machine("a")
        a.region("set", "fi")
        for conf in ("LC_TIME=de_AT.UTF-8\n", "LANG=en_US.UTF-8\n"):
            a.write(CONF, conf)
            a.nds("migrate")
            self.assertEqual((a.read(CONF), a.shared("region")), (conf, {"region": "fi"}))

    def test_this_machines_own_region(self):
        a = self.machine("a")
        a.region("set", "fi")
        a.nds("override", "region", "region=us")
        self.assertEqual((a.region(), a.shared("region")), ("us", {"region": "fi"}))
        a.region("set", "uk")                           # stays its own
        self.assertEqual((a.region(), a.shared("region")), ("uk", {"region": "fi"}))
        a.nds("share", "region", "region")
        self.assertEqual((a.region(), a.shared("region")), ("fi", {"region": "fi"}))


class Startup(Areas):
    def test_first_run_and_changes(self):
        a = self.machine("a")
        a.write("share/applications/" + PASSWORDS, "[Desktop Entry]\nName=1Password\nExec=true\n")
        self.assertEqual(a.autostart("list"), [PASSWORDS])      # on by default where it is installed
        a.autostart("toggle", PASSWORDS)
        self.assertEqual(a.autostart("list"), [])               # and not again once turned off
        a.autostart("add", "slack.desktop")
        a.autostart("add", "slack.desktop")
        a.autostart("toggle", "b.desktop")
        a.autostart("remove", "missing.desktop")
        self.assertEqual(a.shared("autostart"), {"b.desktop": "on", "slack.desktop": "on"})
        a.nds("override", "autostart", "b.desktop=off")         # not on this machine
        self.assertEqual(a.autostart("list"), ["slack.desktop"])
        a.autostart("remove", "slack.desktop")
        self.assertEqual(a.autostart("list"), [])

    def test_an_empty_list_from_before_stays_empty(self):
        a = self.machine("a")
        a.write("share/applications/" + PASSWORDS, "[Desktop Entry]\nName=1Password\nExec=true\n")
        a.write(ND + "autostart", "")
        self.assertEqual(a.autostart("list"), [])
        self.assertEqual(a.shared("autostart"), {})

    def test_the_older_codes_default_isnt_a_choice(self):
        a = self.machine("a")
        a.autostart("add", "slack.desktop")
        a.write(ND + "autostart", PASSWORDS + "\n")             # the stable channel's first run, its list gone
        self.assertEqual(a.autostart("list"), ["slack.desktop"])
        self.assertIsNone(a.read(ND + "autostart"))

    def test_login_starts_the_installed_ones(self):
        a = self.machine("a")
        a.write("share/applications/foo.desktop", '[Desktop Entry]\nName=Foo\nExec=touch "%s/started" %%U\n' % a.home)
        a.write(ND + "autostart", "foo.desktop\nnot-installed.desktop\n")
        subprocess.run(["bash", "-c", '"$HOME/.config/hypr/scripts/autostart"; for i in $(seq 50); do '
                        '[ -e "$HOME/started" ] && exit; sleep 0.1; done; exit 1'], env=a.env, check=True, timeout=60)


class Sync(Areas):
    def setUp(self):
        hub = base.testhub.TestHub()
        self.addCleanup(hub.stop)
        self.a, self.b = self.machine("a"), self.machine("b")
        for m in (self.a, self.b):
            m.run("join", hub.url)
            m.write(".local/share/wallpapers/%s.jpg" % m.name, m.name)
            os.makedirs(os.path.join(m.home, ".local/state/wallpaper"))
            os.symlink(os.path.join(m.home, ".local/share/wallpapers/%s.jpg" % m.name), self.wallpaper(m))

    def wallpaper(self, m):
        return os.path.join(m.home, ".local/state/wallpaper/current")

    def test_a_join_brings_them(self):
        a, b = self.a, self.b
        a.before()
        b.write(CONF, "LANG=en_US.UTF-8\n")
        a.nsync("join", "--name", "a")
        out = b.nsync("join", "--name", "b").stdout
        self.assertIn('region.json › region: (not set) → "fi"', out)
        self.assertEqual(b.region(), "fi")
        self.assertEqual(b.read(CONF), "LANG=en_US.UTF-8\nLC_TIME=fi_FI.UTF-8\n")
        self.assertIn('hl.env("LC_TIME", "fi_FI.UTF-8")', b.read("told"))
        self.assertEqual(b.sh("topbar/scripts/clock", "style"), "iso")
        self.assertEqual(b.shared("launcher"), {"fuzzy": False, "comma": True, "maps": True})
        self.assertEqual(b.autostart("list"), ["slack.desktop", "webapp-mail.desktop"])
        self.assertTrue(os.readlink(self.wallpaper(b)).endswith("/b.jpg"))      # each machine's own
        # What it didn't bring, last
        said = " ".join(out[out.index("Not synced yet"):].split())
        for name in ndsync_show.NOT_YET:
            self.assertIn(name, said)
        self.assertNotIn("Region", said)
        # A change after it travels too, and applies
        b.region("set", "se")
        b.nsync()
        self.assertNotIn("Not synced yet", a.nsync().stdout)
        self.assertEqual(a.region(), "se")
        self.assertIn("Up to date", b.nsync().stdout)

    def test_a_join_over_values_of_its_own(self):
        a, b = self.a, self.b
        a.before()
        b.write(CONF, "LC_TIME=en_US.UTF-8\n")
        b.write(ND + "launcher.json", '{"fuzzy":true}\n')
        b.write(ND + "autostart", "steam.desktop\n")
        a.nsync("join", "--name", "a")
        st = json.loads(b.nsync("join", "--name", "b", "--json").stdout)
        self.assertEqual(st["not_synced"], list(ndsync_show.NOT_YET))
        self.assertEqual((b.region(), b.shared("launcher")["fuzzy"]), ("fi", False))
        self.assertEqual(b.autostart("list"), ["slack.desktop", "webapp-mail.desktop"])

    def test_a_join_to_machines_that_dont_have_them_yet(self):
        a, b = self.a, self.b
        a.put("theme", base.THEME)
        a.nsync("join", "--name", "a")
        b.put("theme", dict(base.THEME, color="blue"))
        b.before()
        out = b.nsync("join", "--name", "b", "--no-programs").stdout
        self.assertIn('Sent from here:\n  autostart.json › slack.desktop: (not set) → "on"', out)
        self.assertNotIn("theme.json", out[out.index("Sent from here"):out.index("Changed here from")])
        self.assertEqual(b.get("theme"), base.THEME)
        self.assertEqual((b.region(), b.shared("region")), ("fi", {"region": "fi"}))
        self.assertEqual(b.shared("clock"), {"mode": 2, "style": "iso"})
        self.assertFalse(b.shared("launcher")["fuzzy"])
        self.assertEqual(b.autostart("list"), ["slack.desktop", "webapp-mail.desktop"])

    def test_two_that_sync_already_and_then_update(self):
        a, b = self.a, self.b
        a.nsync("join", "--name", "a")
        b.nsync("join", "--name", "b")
        a.write(CONF, "LC_TIME=fi_FI.UTF-8\n")
        b.write(CONF, "LC_TIME=fi_FI.UTF-8\n")
        a.write(ND + "autostart", "slack.desktop\n")
        b.write(ND + "autostart", "steam.desktop\n")
        a.nsync()
        b.nsync()
        a.nsync()
        for m in (a, b):                                # both lists' apps, nothing lost
            self.assertEqual(m.autostart("list"), ["slack.desktop", "steam.desktop"])
            self.assertEqual(m.region(), "fi")


class Docs(unittest.TestCase):
    def test_the_areas_left_are_the_tables(self):
        """docs/sync.md's table (What syncs): an area with nothing in settings/ yet is one a join says it didn't bring."""
        with open(os.path.join(ROOT, "docs/sync.md")) as f:
            table = f.read().split("\n## What syncs\n")[1].split("\n## ")[0]
        rows = [[c.strip() for c in re.split(r"(?<!\\)\|", x)[1:-1]] for x in table.splitlines() if x.startswith("| ")]
        self.assertEqual(sorted(r[0] for r in rows[1:] if "in `settings/`" not in r[1] or r[0] == "Claude writes"),
                         sorted(ndsync_show.NOT_YET))


if __name__ == "__main__":
    unittest.main()
