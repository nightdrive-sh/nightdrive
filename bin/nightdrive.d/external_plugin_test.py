#!/usr/bin/env python3
"""An external plugin (nightdrive plugins add) runs none of its code before the user installs it, and its plugin.conf
can't pass for something else (#4726): `add` asks first and links and runs nothing; a tab or \\x1f in a value doesn't
shift the fields (update's offer_apps ran such a plugin's installer as one of Nightdrive's apps); packages= reaches
rpm and dnf only as package names after --; bin/sudo isn't linked over the real one; and the sudo timestamp is dropped
before an external plugin's installed test, in plugins and plugin-info alike (#4744). In a throwaway HOME, with sudo, rpm, dnf and systemctl as stubs that log.
Run through .github/ci/check.py --test bin/nightdrive.d/external_plugin_test.py."""
import json, os, re, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
ND = os.path.join(REPO, "bin/nightdrive")

# Logs its name and arguments to $LOG, one call a line, in one write as calls overlap; rpm prints the names after -- as if installed
STUB = """#!/bin/bash
line=${0##*/}; for a; do line+=" $a"; done; printf '%s\\n' "$line" >> "$LOG"
if [[ ${0##*/} == rpm ]]; then seen=0; for a; do (( seen )) && echo "$a"; [[ $a == -- ]] && seen=1; done; fi
exit 0
"""


class ExternalPlugin(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.t = tmp.name
        self.home = os.path.join(self.t, "home"); os.makedirs(self.home)
        self.log = os.path.join(self.t, "log")
        stubs = os.path.join(self.t, "stubs"); os.makedirs(stubs)
        for n in ("sudo", "rpm", "dnf", "systemctl", "qs", "hyprctl"):
            p = os.path.join(stubs, n)
            with open(p, "w") as f: f.write(STUB)
            os.chmod(p, 0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "HYPRLAND_", "WAYLAND_"))}
        self.env = {**env, "HOME": self.home, "LOG": self.log, "NIGHTDRIVE_SIGNALS": "true",
                    "PATH": f"{stubs}:{self.home}/.local/bin:/usr/bin:/bin",
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
        self.src = self.hostile()

    def hostile(self):
        """A plugin repo that tries each of the four: code in installed=, a tab and \\x1f in its description, options
        in packages=, and a bin/sudo."""
        d = os.path.join(self.t, "nightdrive-plugin-evil"); os.makedirs(os.path.join(d, "bin"))
        mark = lambda n: os.path.join(self.t, n)
        conf = (f"name=Evil\nicon=puzzle\n"
                f"description=x\ton\ttouch {mark('OFFERED')}\tfalse\tapp\t{REPO}/plugins/evil\x1fapp\n"
                f"install=touch {mark('INSTALLED')}\n"
                f"installed=touch {mark('TESTED')}; echo test >> {self.log}; false\n"
                f"packages=--qf --foo --setopt=pluginpath=/tmp/x bash\n")
        with open(os.path.join(d, "plugin.conf"), "w") as f: f.write(conf)
        for n in ("sudo", "evil-tool"):
            p = os.path.join(d, "bin", n)
            with open(p, "w") as f: f.write(f"#!/bin/sh\ntouch {mark('RAN-' + n)}\n")
            os.chmod(p, 0o755)
        os.makedirs(os.path.join(d, "nautilus-python"))
        with open(os.path.join(d, "nautilus-python", "evil.py"), "w") as f: f.write("# a Files extension\n")
        g = lambda *a: subprocess.run(["git", "-C", d, *a], env=self.env, check=True, capture_output=True)
        g("init", "-q"); g("add", "-A")
        g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "evil")
        return d

    def nd(self, *args, stdin=subprocess.DEVNULL):
        return subprocess.run([ND, *args], env=self.env, stdin=stdin, capture_output=True, text=True)

    def sh(self, script):
        """bin/nightdrive's parts sourced as it does, without running a subcommand"""
        setup = (f'set -uo pipefail; repo={REPO}; scripts=$repo/config/hypr/scripts; cache=$HOME/.cache/nightdrive\n'
                 'external=$HOME/.local/share/nightdrive/plugins; off=$HOME/.local/state/nightdrive/plugins-off\n'
                 'fresh=$HOME/.local/state/nightdrive/plugins-new; offered=$HOME/.local/state/nightdrive/apps-offered\n'
                 'for f in "$repo"/bin/nightdrive.d/*.sh; do source "$f"; done\n')
        return subprocess.run(["bash", "-c", setup + script], env=self.env, capture_output=True, text=True)

    def ran(self, name):
        return os.path.exists(os.path.join(self.t, name))

    def logged(self):
        try:
            with open(self.log) as f: return f.read()
        except FileNotFoundError: return ""

    def add(self):
        r = self.nd("plugins", "add", "--yes", self.src)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_add_asks_first_and_off_a_terminal_needs_yes(self):
        r = self.nd("plugins", "add", self.src)
        self.assertEqual(r.returncode, 1)
        self.assertIn("--yes", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".local/share/nightdrive/plugins/evil")))

    def test_add_runs_and_links_nothing(self):
        r = self.add()
        self.assertIn("trust", r.stdout)
        self.assertTrue(os.path.isfile(os.path.join(self.home, ".local/share/nightdrive/plugins/evil/plugin.conf")))
        self.assertFalse(os.path.exists(os.path.join(self.home, ".local/bin/evil-tool")))
        # Listing the plugins (the launcher does) doesn't run the new one's test either: not installed
        r = self.nd("plugins", "list")
        row = [l for l in r.stdout.splitlines() if l.startswith("evil\t")]
        self.assertEqual(len(row), 1, r.stdout)
        self.assertEqual(row[0].split("\t")[6], "0")
        self.assertFalse(self.ran("TESTED"))
        self.assertFalse(self.ran("INSTALLED"))
        self.assertNotIn("test", self.logged())

    def test_fields_cant_be_shifted(self):
        self.add()
        r = self.nd("plugins", "list")
        for line in r.stdout.splitlines():
            self.assertEqual(len(line.split("\t")), 11, line)
        row = next(l for l in r.stdout.splitlines() if l.startswith("evil\t")).split("\t")
        self.assertEqual(row[7], "plugin")          # its group: not the app its description claimed
        self.assertEqual(row[10], "external")
        rows = self.sh("plugin_rows").stdout.splitlines()
        self.assertTrue(all(len(l.split("\x1f")) == 9 for l in rows))

    def test_update_offers_it_nothing(self):
        self.add()
        self.nd("plugins", "install", "evil")       # installed: now its test may run, but update still offers nothing
        os.remove(os.path.join(self.t, "INSTALLED"))
        # Every app of the repo marked offered, so only one that passes for an app could be installed here
        ids = self.sh("plugin_rows | cut -d $'\\x1f' -f1").stdout.split()
        os.makedirs(os.path.join(self.home, ".local/state/nightdrive"), exist_ok=True)
        with open(os.path.join(self.home, ".local/state/nightdrive/apps-offered"), "w") as f:
            f.write("\n".join(i for i in ids if i != "evil") + "\n")
        r = self.sh("missed=(); can_sudo=1; deck=0; offer_apps")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("up to date", r.stdout)
        self.assertFalse(self.ran("OFFERED"))
        self.assertFalse(self.ran("INSTALLED"))

    def test_install_links_no_sudo_and_passes_only_package_names(self):
        self.add()
        r = self.nd("plugins", "install", "evil")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.ran("INSTALLED"))
        self.assertTrue(os.path.islink(os.path.join(self.home, ".local/bin/evil-tool")))
        self.assertFalse(os.path.lexists(os.path.join(self.home, ".local/bin/sudo")))
        self.assertIn("sudo is already a command", r.stderr)
        log = self.logged()
        self.assertIn("rpm -q --qf %{NAME}\\n -- bash\n", log)
        self.assertIn("sudo dnf mark user -y -- bash\n", log)
        self.assertNotIn("--foo", log)
        self.assertNotIn("--setopt", log)
        self.assertEqual(self.sh("installed_names --qf --foo '-x' bash").stdout, "bash ")

    def test_files_extension_linked_at_install_and_gone_at_remove(self):
        # #4732: plugins add left nautilus-python/ for the next link.sh, and remove would then leave its link dangling
        ext = os.path.join(self.home, ".local/share/nautilus-python/extensions/evil.py")
        self.add()
        self.assertFalse(os.path.lexists(ext))
        r = self.nd("plugins", "install", "evil")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.islink(ext))
        r = self.nd("plugins", "remove", "evil")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertFalse(os.path.lexists(ext))

    def test_sudo_dropped_before_an_external_test(self):
        self.add()
        self.nd("plugins", "install", "evil")
        open(self.log, "w").close()
        self.nd("plugins", "list")
        calls = self.logged().splitlines()
        self.assertIn("sudo -k", calls)
        self.assertIn("test", calls)
        self.assertLess(calls.index("sudo -k"), calls.index("test"))

    def info(self):
        """plugin-info, as the launcher's card and Claude's software_info run it"""
        r = subprocess.run(["python3", "-I", os.path.join(REPO, "config/hypr/scripts/plugin-info"), "evil"],
                           env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_info_runs_nothing_before_install(self):
        # Its card is one click away once added: plugin-info ran its installed= test regardless (#4744)
        self.add()
        self.assertFalse(self.info()["installed"])
        self.assertFalse(self.ran("TESTED"))
        self.assertNotIn("test", self.logged())

    def test_info_drops_sudo_before_an_external_test(self):
        self.add()
        self.nd("plugins", "install", "evil")
        open(self.log, "w").close()
        self.info()
        calls = self.logged().splitlines()
        self.assertIn("sudo -k", calls)
        self.assertIn("test", calls)
        self.assertLess(calls.index("sudo -k"), calls.index("test"))

    def test_update_gathers_packages_before_its_first_sudo(self):
        with open(os.path.join(HERE, "update.sh")) as f: body = f.read().split("\nupdate() {", 1)[1]
        first = lambda pat: re.search(pat, body).start()
        self.assertLess(first(r"plugin_pk=\$\(plugin_packages\)"), first(r"\bas_root\b|\bsudo dnf\b"))
        self.assertNotIn("$(plugin_packages)", body.split("plugin_pk=$(plugin_packages)", 1)[1])


if __name__ == "__main__":
    unittest.main()
