#!/usr/bin/env python3
"""`files picker` (picker-setup): on unless turned off, where Files is among the apps. apply puts the user's portal folder
(the system's .portal files linked, Files' own, the desktop's choice of backends with FileChooser=nightdrive;gtk over it,
the other desktops' choices as they were), the portal's drop-in and the backend's D-Bus service in place without a
restart; login does it before the portal starts, and guard puts back a portal that doesn't work with them. on by hand
starts the portal again, listing its open sessions first and going ahead only with --yes; off and on are only a flag
once it runs; remove takes it all away and counts as off. The choice is the shared settings' files.json, with the state
from before it read in once. Runs in a throwaway home with stand-ins for systemctl, gdbus and the portal's process, so
the desktop's portal is never touched."""
import json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path

SETUP = Path(__file__).resolve().parent / "picker-setup"


class PickerSetup(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.data, self.config, self.bin = self.tmp / "data", self.tmp / "config", self.tmp / "bin"
        system = self.tmp / "system"
        (system / "portals").mkdir(parents=True)
        for name in ("gtk", "hyprland"):
            (system / "portals" / f"{name}.portal").write_text(f"[portal]\nDBusName=x.{name}\n")
        (system / "hyprland-portals.conf").write_text("[preferred]\ndefault=hyprland;gtk\n")
        self.bin.mkdir()
        self.log = self.tmp / "systemctl.log"
        self.pidfile = self.tmp / "portal.pid"
        # `show … MainPID` only reads: not in the log, which is what was done
        self.fake("systemctl", f'[ "$5" = MainPID ] && {{ cat {self.pidfile} 2>/dev/null; exit 0; }}; [ "$3" = is-failed ] && exit 1; echo "$*" >> {self.log}')
        self.fake("logger", "true")
        self.sessions = self.tmp / "sessions"
        self.portal = None
        self.hypr = self.tmp / "hyprctl.log"
        self.fake("hyprctl", f'echo "$*" >> {self.hypr}')
        self.chooser(True)
        self.system, self.portals = system, self.data / "nightdrive/portals"
        self.dropin = self.config / "systemd/user/xdg-desktop-portal.service.d/nightdrive-picker.conf"
        self.service = self.data / "dbus-1/services/org.freedesktop.impl.portal.desktop.nightdrive.service"
        self.flag = self.data / "nightdrive/picker-off"
        self.settings = self.tmp / ".config/nightdrive/settings"
        self.entry = self.data / "applications/nightdrive-files.desktop"
        self.entry.parent.mkdir(parents=True)
        self.entry.touch()
        self.env = dict(os.environ, HOME=str(self.tmp), XDG_DATA_HOME=str(self.data), XDG_CONFIG_HOME=str(self.config),
                        XDG_STATE_HOME=str(self.tmp / ".local/state"), NIGHTDRIVE_HOST="here", PICKER_GUARD_S="1", PICKER_WAIT_S="1",
                        PATH=f"{self.bin}:{os.environ['PATH']}", PICKER_SYSTEM_PORTALS=str(system),
                        HYPRLAND_INSTANCE_SIGNATURE="test")

    def tearDown(self):
        if self.portal:
            self.portal.kill()
            self.portal.wait()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake(self, name, body):
        f = self.bin / name
        f.write_text("#!/bin/bash\n" + body + "\n")
        f.chmod(0o755)

    def chooser(self, offered, backend=True):
        """gdbus as the portal would answer: with a FileChooser, or without one (a portal that came back broken); a
        shell test as `offered` decides at each call. And Files' backend behind it"""
        yes = offered if isinstance(offered, str) else "true" if offered else "false"
        chooser = f"{yes} && echo 'interface org.freedesktop.portal.FileChooser {{'"
        ours = "echo 'interface org.freedesktop.impl.portal.FileChooser {'" if backend else "exit 1"
        self.fake("gdbus", f"""case "$*" in
  *desktop/session*) [ -f {self.sessions} ] && echo '  node /org/freedesktop/portal/desktop/session/1_33/tok {{'; true ;;
  *GetConnectionUnixProcessID*nightdrive*) echo "(uint32 $(cat {self.tmp}/backend.pid 2>/dev/null || echo 0),)" ;;
  *GetConnectionUnixProcessID*) echo '(uint32 0,)' ;;
  *impl.portal.desktop.nightdrive*) {ours} ;;
  *) {chooser} ;;
esac""")

    def restarted(self):
        return self.log.exists() and "restart" in self.log.read_text()

    def portal_started(self):
        """The portal as the restart leaves it: a process with our folder in its environment, as systemd names it"""
        self.portal_runs(dict(self.env, XDG_DESKTOP_PORTAL_DIR=str(self.portals)))

    def portal_runs(self, env):
        self.portal = subprocess.Popen(["sleep", "60"], env=env)
        self.pidfile.write_text(f"{self.portal.pid}\n")

    def run_setup(self, *args, ok=True):
        p = subprocess.run([str(SETUP), *args], env=self.env, capture_output=True, text=True, timeout=30)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr)
        return p

    def test_on_off_and_remove(self):
        self.run_setup("on")
        portals = self.data / "nightdrive" / "portals"
        self.assertTrue((portals / "gtk.portal").is_symlink())
        self.assertIn("FileChooser", (portals / "nightdrive.portal").read_text())
        conf = (portals / "hyprland-portals.conf").read_text()
        self.assertEqual(conf, "[preferred]\norg.freedesktop.impl.portal.FileChooser=nightdrive;gtk\ndefault=hyprland;gtk\n")
        dropin = self.config / "systemd/user/xdg-desktop-portal.service.d/nightdrive-picker.conf"
        self.assertIn(f"XDG_DESKTOP_PORTAL_DIR={portals}", dropin.read_text())
        service = self.data / "dbus-1/services/org.freedesktop.impl.portal.desktop.nightdrive.service"
        self.assertIn(str(SETUP.parent / "portal.py"), service.read_text())
        self.assertIn("--user restart xdg-desktop-portal.service", self.log.read_text())
        self.portal_started()
        self.assertEqual(json.loads(self.run_setup("status", "--json").stdout)["running"], True)
        self.assertEqual(json.loads(self.run_setup("status", "--json").stdout)["picker"], "on")
        self.assertIn('hl.env("GDK_DEBUG", "portals") hl.env("GTK_USE_PORTAL", "1")', self.hypr.read_text())

        # off and on again: the flag portal.py reads, the portal left running with its sessions
        self.log.unlink()
        flag = self.data / "nightdrive" / "picker-off"
        self.run_setup("off")
        self.assertTrue(flag.exists() and dropin.exists() and service.exists())
        self.assertFalse(self.restarted())
        self.assertIn('hl.env("GDK_DEBUG", "")', self.hypr.read_text().splitlines()[-1])
        self.assertIn("Off", self.run_setup("status").stdout)
        self.run_setup("on")
        self.assertFalse(flag.exists())
        self.assertFalse(self.restarted())
        self.assertIn("On:", self.run_setup("status").stdout)

        self.run_setup("remove")
        self.assertFalse(portals.exists() or dropin.exists() or service.exists())
        self.assertIn("restart", self.log.read_text())
        self.assertIn("Off", self.run_setup("status").stdout)

    def test_open_sessions_stop_a_restart_without_yes(self):
        self.sessions.touch()
        p = self.run_setup("on", ok=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn(":1.33", p.stdout)
        self.assertIn("--yes", p.stderr)
        self.assertFalse(self.log.exists())
        self.assertFalse((self.data / "nightdrive/portals").exists())
        p = self.run_setup("on", "--yes")
        self.assertIn(":1.33", p.stdout)
        self.assertIn("restart", self.log.read_text())

    def test_off_and_remove_when_off_leave_the_portal_be(self):
        self.run_setup("off")
        self.run_setup("remove")
        self.assertFalse(self.log.exists())

    def test_the_users_own_choice_is_kept(self):
        own = self.config / "xdg-desktop-portal"
        own.mkdir(parents=True)
        (own / "hyprland-portals.conf").write_text(
            "[preferred]\ndefault=gtk\norg.freedesktop.impl.portal.FileChooser=kde\n")
        self.run_setup("on")
        conf = (self.data / "nightdrive/portals/hyprland-portals.conf").read_text()
        self.assertEqual(conf, "[preferred]\norg.freedesktop.impl.portal.FileChooser=nightdrive;gtk\ndefault=gtk\n")

    def test_a_portal_that_doesnt_come_back_is_put_back(self):
        self.chooser(False)
        p = self.run_setup("on", ok=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("put back", p.stderr)
        self.assertFalse((self.data / "nightdrive/portals").exists())
        self.assertFalse((self.config / "systemd/user/xdg-desktop-portal.service.d/nightdrive-picker.conf").exists())
        self.assertEqual(self.log.read_text().count("restart"), 2)

    def status(self):
        return json.loads(self.run_setup("status", "--json").stdout)

    def chosen(self, where="files.json"):
        f = self.settings / where
        return json.loads(f.read_text()).get("picker") if f.exists() else None

    def choose(self, value, where="files.json"):
        """As a sync leaves it, before anything here has read it"""
        f = self.settings / where
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"picker": value}, indent=2) + "\n")

    def test_the_default_is_on_from_the_next_login_with_no_restart(self):
        self.portal_runs(self.env)
        self.run_setup("apply")
        self.assertTrue(self.portals.is_dir() and self.dropin.exists() and self.service.exists())
        self.assertEqual(self.log.read_text(), "--user daemon-reload\n")
        self.assertIsNone(self.chosen())        # nobody chose: another machine's off isn't held up by this one
        s = self.status()
        self.assertEqual((s["picker"], s["chosen"], s["running"], s["waits"]), ("on", "", False, True))
        self.assertIn("next login", self.run_setup("status").stdout)
        self.run_setup("apply")                 # again: nothing to write, nothing told to systemd
        self.assertEqual(self.log.read_text(), "--user daemon-reload\n")

    def test_not_without_files(self):
        self.entry.unlink()
        self.run_setup("apply")
        self.assertFalse(self.portals.exists() or self.dropin.exists() or self.log.exists())
        self.assertEqual(self.status()["picker"], "off")
        self.assertEqual(self.run_setup("on", ok=False).returncode, 1)

    def test_files_taken_away_hands_to_gtk_and_keeps_the_choice(self):
        self.run_setup("apply")
        self.entry.unlink()
        self.run_setup("apply")
        self.assertTrue(self.flag.exists() and self.service.exists())
        self.entry.touch()
        self.run_setup("apply")
        self.assertFalse(self.flag.exists())

    def test_off_and_remove_hold_through_updates_and_logins(self):
        for how in ("off", "remove"):
            with self.subTest(how):
                self.run_setup("apply")
                self.run_setup(how)
                self.assertEqual(self.chosen(), "off")
                self.run_setup("apply")
                self.run_setup("login")
                self.assertEqual(self.status()["picker"], "off")
                self.assertEqual(self.portals.exists(), how == "off")
                self.assertEqual(self.flag.exists(), how == "off")
                self.run_setup("on", "--no-restart")

    def test_the_choice_of_another_machine(self):
        self.choose("off")
        self.run_setup("apply")
        self.assertFalse(self.portals.exists())
        self.choose("on")
        self.run_setup("apply")
        self.assertTrue(self.portals.exists())
        self.portal_started()
        self.choose("off")
        self.run_setup("apply")
        self.assertTrue(self.flag.exists() and self.service.exists())       # the running portal keeps its backend
        self.assertFalse(self.restarted())

    def from_before(self, off=False):
        """What `files picker on` left before the choice was a setting"""
        for f in (self.dropin, self.portals / "nightdrive.portal") + ((self.flag,) if off else ()):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.touch()

    def test_the_state_from_before_is_read_in_once(self):
        self.from_before(off=True)
        self.run_setup("apply")
        self.assertEqual((self.chosen(), self.chosen("machines/here/files.json")), (None, "off"))
        self.assertTrue(self.flag.exists())
        self.choose("on")                       # as joining a sync brings it: off was this machine's own
        self.run_setup("apply")
        self.assertTrue(self.flag.exists())
        self.run_setup("on", "--no-restart")    # the flag from before isn't read again
        self.run_setup("apply")
        self.assertFalse(self.flag.exists())

    def test_on_from_before(self):
        self.from_before()
        self.run_setup("apply")
        self.assertEqual(self.chosen(), "on")

    def test_off_from_before_stays_off_here_when_a_sync_brought_on_first(self):
        self.from_before(off=True)
        self.choose("on")
        self.run_setup("apply")
        self.assertEqual((self.chosen(), self.chosen("machines/here/files.json")), ("on", "off"))
        self.assertTrue(self.flag.exists())

    def test_an_off_while_files_is_off_holds_when_it_is_on_again(self):
        self.run_setup("apply")
        marker = self.tmp / ".local/state/nightdrive/plugins-off/files"
        marker.parent.mkdir(parents=True)
        marker.touch()
        self.choose("off")
        self.run_setup("apply")
        marker.unlink()                         # plugins on, which runs nothing of ours
        self.assertTrue(self.flag.exists())

    def test_the_default_leaves_the_users_own_backend(self):
        own = self.config / "xdg-desktop-portal/hyprland-portals.conf"
        own.parent.mkdir(parents=True)
        own.write_text("[preferred]\ndefault=gtk\norg.freedesktop.impl.portal.FileChooser=kde\n")
        self.run_setup("apply")
        self.assertFalse(self.portals.exists())
        self.assertEqual(self.status()["picker"], "off")
        self.assertIn(str(own), self.run_setup("status").stdout)
        self.run_setup("on", "--no-restart")
        self.assertTrue(self.portals.exists())

    def test_a_damaged_settings_file_isnt_an_on(self):
        self.run_setup("apply")
        self.run_setup("off")
        (self.settings / "files.json").write_text('{"picker": "of')
        self.assertEqual(self.run_setup("apply", ok=False).returncode, 1)
        self.assertTrue(self.flag.exists())

    def test_unreadable_settings_change_nothing(self):
        self.fake("python3", "exit 1")
        self.assertEqual(self.run_setup("apply", ok=False).returncode, 1)
        self.assertFalse(self.portals.exists())

    def test_a_portal_package_since_gets_its_link(self):
        self.run_setup("apply")
        (self.system / "portals/kde.portal").touch()
        (self.system / "portals/gtk.portal").unlink()
        self.run_setup("apply")
        self.assertEqual(sorted(p.name for p in self.portals.glob("*.portal")),
                         ["hyprland.portal", "kde.portal", "nightdrive.portal"])

    def test_another_desktop_keeps_its_own_choice(self):
        (self.system / "kde-portals.conf").write_text("[preferred]\ndefault=kde\n")
        self.run_setup("apply")
        self.assertEqual((self.portals / "kde-portals.conf").read_text(), "[preferred]\ndefault=kde\n")
        self.assertFalse((self.portals / "portals.conf").exists())
        self.assertEqual((self.system / "hyprland-portals.conf").read_text(), "[preferred]\ndefault=hyprland;gtk\n")
        own = self.config / "xdg-desktop-portal/portals.conf"       # the user's for all goes before the system's kde
        own.parent.mkdir(parents=True)
        own.write_text("[preferred]\ndefault=gtk\n")
        self.run_setup("apply")
        self.assertEqual((self.portals / "kde-portals.conf").read_text(), "[preferred]\ndefault=gtk\n")
        self.assertEqual((self.portals / "portals.conf").read_text(), "[preferred]\ndefault=gtk\n")
        self.assertIn("default=gtk", (self.portals / "hyprland-portals.conf").read_text())

    def test_login_stops_a_portal_of_an_earlier_session(self):
        self.portal_runs(self.env)
        self.run_setup("login")
        self.assertIn("--user stop xdg-desktop-portal.service", self.log.read_text())
        self.assertIn("GTK_USE_PORTAL", self.hypr.read_text())
        self.portal.kill(); self.portal.wait()
        self.pidfile.unlink()
        self.log.unlink()
        self.run_setup("login")
        self.assertFalse(self.log.exists())

    def test_login_ends_the_backend_of_an_earlier_session(self):
        """It would open Files' window on the display that was"""
        backend = subprocess.Popen(["sleep", "60"])
        self.addCleanup(backend.wait)
        self.addCleanup(backend.kill)
        (self.tmp / "backend.pid").write_text(str(backend.pid))
        self.run_setup("apply")
        self.assertIsNone(backend.poll())       # not in the middle of a session
        self.run_setup("login")
        self.assertEqual(backend.wait(timeout=30), -15)

    def test_guard_leaves_a_working_portal(self):
        self.run_setup("login")
        self.run_setup("guard")
        self.assertTrue(self.portals.exists())
        self.assertFalse(self.restarted())

    def test_guard_puts_back_a_portal_that_doesnt_work_with_it(self):
        for name, fake in (("no FileChooser", (f"[ ! -e {self.dropin} ]", True)), ("no backend", (True, False))):
            with self.subTest(name):
                self.chooser(*fake)
                self.run_setup("login")
                self.run_setup("guard")
                self.assertFalse(self.portals.exists() or self.dropin.exists() or self.service.exists())
                self.assertTrue(self.restarted())
                self.run_setup("login")         # not tried at each login
                self.assertFalse(self.portals.exists())
                self.assertTrue(self.status()["failed"])
                self.assertIn("didn't work", self.run_setup("status").stdout)
                (self.system / "portals/new.portal").touch()        # a package came: tried again
                self.run_setup("login")
                self.assertTrue(self.portals.exists())
                (self.system / "portals/new.portal").unlink()
                self.run_setup("remove")
                self.run_setup("on", "--no-restart")
                self.log.unlink()

    def test_a_portal_broken_without_it_too_isnt_remembered(self):
        self.chooser(False)
        self.run_setup("login")
        self.run_setup("guard")
        self.assertFalse(self.portals.exists())
        self.assertFalse(self.status()["failed"])



if __name__ == "__main__":
    unittest.main()
