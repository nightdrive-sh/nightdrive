#!/usr/bin/env python3
"""What updates wait, and Claude's card for running them (#5546): `.github/ci/check.py --test config/mcp/updates_test.py`.
dnf, flatpak, rpm and the nightdrive command are stand-ins: dnf's rows come one per name (not per architecture), a part
that can't be read is in errors and not "up to date", a core package installed after the boot asks for a restart, the
card names the packages (the rest as "and N more"), and nothing runs while another update holds its lock or with no
desktop to open the terminal on."""

import fcntl
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "hypr/scripts/updates"

DNF = "bash\t5.3-1.fc44\tupdates\nglibc\t2.43-2.fc44\tupdates\nglibc\t2.43-2.fc44\tupdates\nAlpha\t1-1\tfedora\n"
FLATPAK = ("org.gimp.GIMP\tGIMP\t3.2.8\norg.freedesktop.Platform.GL.default\tMesa\t26.2.7\n"
           "org.freedesktop.Platform.GL.default\tMesa\t26.2.7\n")


class Updates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        self.cache = self.dir / ".cache/nightdrive"
        self.cache.mkdir(parents=True)
        (self.cache / "updates").write_text("3\n")
        self.stub("dnf", f"printf '{DNF}'")
        self.stub("flatpak", f"printf '{FLATPAK}'")
        self.stub("rpm", "echo 'bash 1'")     # installed long before the boot: no restart
        self.calls = self.dir / "calls"
        self.fetch_head = self.dir / "FETCH_HEAD"
        # Its update check "fetches" (FETCH_HEAD) unless OFFLINE is there; its update exits with RC's number
        self.stub("nightdrive", f'echo "$*" >> {self.calls}; [[ $1 == version ]] && echo "Nightdrive 0.7.0 (dev channel)"\n'
                                f'[[ "$1 $2" == "update check" && ! -e {self.dir}/OFFLINE ]] && touch {self.fetch_head}\n'
                                f'[[ $1 == update && -z $2 ]] && {{ env > {self.dir}/update-env; exit $(cat {self.dir}/RC); }}\n'
                                'true')
        (self.dir / "RC").write_text("0")
        # The terminal runs what follows its -- here, without a window
        self.stub("terminal", 'while [[ $1 != -- ]]; do shift; done; shift; "$@"')
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.dir),
                    "ND_UPDATES_NIGHTDRIVE": str(self.bin / "nightdrive"),
                    "ND_UPDATES_TERMINAL": str(self.bin / "terminal"), "ND_UPDATES_FETCH_HEAD": str(self.fetch_head),
                    "XDG_RUNTIME_DIR": str(self.dir)}

    def tearDown(self):
        self.tmp.cleanup()

    def stub(self, name, body):
        path = self.bin / name
        path.write_text(f"#!/bin/bash\n{body}\n")
        path.chmod(0o755)

    def call(self, *args):
        return subprocess.run([str(SCRIPT), *args], capture_output=True, text=True, env=self.env, timeout=60,
                              stdin=subprocess.DEVNULL)

    def status(self, *extra):
        p = self.call("status", "--json", *extra)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def test_status_counts_each_name_once(self):
        s = self.status()
        self.assertEqual([r["name"] for r in s["packages"]], ["Alpha", "bash", "glibc"])
        self.assertEqual([r["id"] for r in s["flatpaks"]], ["org.freedesktop.Platform.GL.default", "org.gimp.GIMP"])
        self.assertEqual(s["nightdrive"]["changes"], 3)
        self.assertEqual(s["nightdrive"]["version"], "Nightdrive 0.7.0 (dev channel)")
        self.assertEqual(s["errors"], [])
        self.assertFalse(s["reboot"]["needed"])
        self.assertFalse(s["running"])
        self.assertIn("3 packages to upgrade", s["line"])
        # It looked for Nightdrive's changes first; --cached doesn't
        self.assertIn("update check", self.calls.read_text())
        self.calls.write_text("")
        self.status("--cached")
        self.assertNotIn("update check", self.calls.read_text())

    def test_unreadable_part_is_an_error_not_up_to_date(self):
        self.stub("dnf", "echo 'Failed to download metadata' >&2; exit 1")
        s = self.status("--cached")
        self.assertEqual(s["packages"], [])
        self.assertTrue(any("Failed to download metadata" in e for e in s["errors"]), s["errors"])
        self.assertIn("couldn't be read", s["line"])

    def test_offline_check_is_an_error_not_up_to_date(self):
        # update check writes its count without the repo it couldn't fetch: 0 isn't "up to date" then
        (self.dir / "OFFLINE").write_text("")
        (self.cache / "updates").write_text("0\n")
        s = self.status()
        self.assertTrue(any("couldn't be fetched" in e for e in s["errors"]), s["errors"])
        self.assertNotIn("Up to date", s["line"])

    def test_core_package_since_boot_asks_for_restart(self):
        self.stub("rpm", f"echo 'glibc {int(time.time())}'")
        s = self.status("--cached")
        self.assertTrue(s["reboot"]["needed"])
        self.assertEqual(s["reboot"]["packages"], ["glibc"])
        self.assertIn("restart", s["line"])

    def test_card_names_what_comes(self):
        rows = "".join(f"pkg{i:03}\\t1-{i}\\tupdates\\n" for i in range(65))
        self.stub("dnf", f"printf '{rows}'")
        p = self.call("card")
        self.assertEqual(p.returncode, 0, p.stderr)
        card = json.loads(p.stdout)
        self.assertTrue(all(isinstance(v, str) for v in card.values()))
        self.assertTrue(card["Nightdrive"].startswith("3 new changes ("))
        self.assertIn("pkg000 1-0", card["Packages (65)"])
        self.assertTrue(card["Packages (65)"].endswith("and 5 more"))
        self.assertEqual(card["Flatpak (2)"], "Mesa, GIMP")
        self.assertIn("password", card["Runs"])
        # The card doesn't fetch when updates_status just did; it does over a stale count (the 6 h timer's)
        self.assertNotIn("update check", self.calls.read_text())
        os.utime(self.cache / "updates", (time.time() - 3600, time.time() - 3600))
        self.assertEqual(self.call("card").returncode, 0)
        self.assertIn("update check", self.calls.read_text())

    def test_nothing_runs_while_an_update_does(self):
        with open(self.cache / "update.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertTrue(self.status("--cached")["running"])
            for args in (("card",), ("run", "--json")):
                p = self.call(*args)
                self.assertNotEqual(p.returncode, 0)
                self.assertIn("running already", p.stderr)
        self.assertNotIn(" update\n", "\n" + self.calls.read_text())

    def run_update(self):
        env = {**self.env, "WAYLAND_DISPLAY": "wayland-test", "CLAUDECODE": "1"}
        return subprocess.run([str(SCRIPT), "run", "--json"], capture_output=True, text=True, env=env, timeout=60,
                              stdin=subprocess.DEVNULL)

    def test_run_waits_for_the_update(self):
        p = self.run_update()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["state"], "updated")
        # Not as an agent's window: one opened with CLAUDECODE gets no keyboard, and the password would go elsewhere
        self.assertNotIn("CLAUDECODE=", (self.dir / "update-env").read_text())

    def test_run_says_steps_failed(self):
        (self.dir / "RC").write_text("1")
        p = self.run_update()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("skipped or failed (1)", p.stderr)

    def test_terminal_that_ends_early_is_no_running_update(self):
        self.stub("terminal", "exit 3")
        p = self.run_update()
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("exit 3", p.stderr)

    def test_no_desktop_no_run(self):
        p = self.call("run", "--json")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("no desktop", p.stderr)
        self.assertNotIn("update\n", self.calls.read_text() if self.calls.exists() else "")


if __name__ == "__main__":
    unittest.main()
