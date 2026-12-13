#!/usr/bin/env python3
"""link.sh, bootstrap.sh and firefox-prefs on another computer than ours (#4728): Firefox's profile in the old
~/.mozilla root, Claude Code's settings keeping their mode and link, a clone cut off, and the links of a checkout that
was moved. link.sh's parts are run on their own (its functions cut out of it), as the whole of it acts on the session.
Run through .github/ci/check.py --test install.d/link_test.py."""
import os, re, shutil, stat, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def function(path, name):
    """A shell function's definition, from `name() {` to the `}` that ends it at the line's start."""
    with open(path) as f: src = f.read()
    m = re.search(rf"^{name}\(\) {{\n.*?^}}\n", src, re.M | re.S)
    assert m, f"{name} not in {path}"
    return m.group(0)


class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.home = os.path.realpath(tmp.name)
        self.env = {**os.environ, "HOME": self.home}

    def sh(self, script, **env):
        return subprocess.run(["bash", "-c", "set -euo pipefail\n" + script], env={**self.env, **env},
                              capture_output=True, text=True, start_new_session=True)

    def test_firefox_profile_in_the_old_root_gets_user_js(self):
        p = f"{self.home}/.mozilla/firefox/x.default-release"
        os.makedirs(p)
        r = subprocess.run([REPO + "/config/hypr/scripts/firefox-prefs", "apply"], env=self.env, capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(p + "/user.js") as f: self.assertIn("written by hypr/scripts/firefox-prefs", f.read())
        r = subprocess.run([REPO + "/config/hypr/scripts/firefox-prefs", "status"], env=self.env, capture_output=True,
                           text=True)
        self.assertNotEqual(r.stdout.strip(), "none")

    def test_firefox_without_a_profile_is_none(self):
        r = subprocess.run([REPO + "/config/hypr/scripts/firefox-prefs", "status"], env=self.env, capture_output=True,
                           text=True)
        self.assertEqual(r.stdout.strip(), "none", r.stderr)

    @unittest.skipUnless(shutil.which("jq"), "needs jq")
    def test_claude_settings_keep_their_mode_and_link(self):
        real = f"{self.home}/real.json"
        with open(real, "w") as f: f.write('{"mcpServers": {"x": {"env": {"TOKEN": "t"}}}}')
        os.chmod(real, 0o600)
        cg = f"{self.home}/.claude.json"
        os.symlink(real, cg)
        r = self.sh(function(REPO + "/link.sh", "jq_edit") + f'jq_edit "{cg}" \'.preferredNotifChannel = "x"\'')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.islink(cg))
        self.assertEqual(stat.S_IMODE(os.stat(real).st_mode), 0o600)
        with open(real) as f: self.assertIn('"preferredNotifChannel": "x"', f.read())
        self.assertEqual(sorted(os.listdir(self.home)), [".claude.json", "real.json"])   # no temporary file left
        # Bad JSON: the file stays as it was, with nothing left beside it
        with open(real, "w") as f: f.write("not json")
        r = self.sh(function(REPO + "/link.sh", "jq_edit") + f'jq_edit "{cg}" . || echo failed')
        self.assertIn("failed", r.stdout)
        with open(real) as f: self.assertEqual(f.read(), "not json")
        self.assertEqual(sorted(os.listdir(self.home)), [".claude.json", "real.json"])

    @unittest.skipUnless(shutil.which("jq"), "needs jq")
    def test_claude_notifications_go_to_claude_config_dirs_account(self):
        # #4920: in another account's terminal Claude Code keeps .claude.json in CLAUDE_CONFIG_DIR, not ~
        with open(REPO + "/link.sh") as f: src = f.read()
        m = re.search(r'^cn=.*?^cg=.*?^fi\n', src, re.M | re.S)
        self.assertIsNotNone(m)
        acct = f"{self.home}/acct"
        os.makedirs(acct)
        with open(f"{acct}/.claude.json", "w") as f: f.write("{}")
        r = self.sh(m.group(0), CLAUDE_CONFIG_DIR=acct)   # from the hooks to the channel, jq_edit with them
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(f"{acct}/.claude.json") as f: self.assertIn('"notifications_disabled"', f.read())
        # and the hooks that take its place go to the same account (review)
        with open(f"{acct}/settings.json") as f: self.assertIn("claude-notify", f.read())
        self.assertFalse(os.path.exists(f"{self.home}/.claude.json"))
        self.assertFalse(os.path.exists(f"{self.home}/.claude"))

    def test_links_of_a_moved_checkout_go(self):
        old = f"{self.home}/old-dotfiles"
        bin_, share = f"{self.home}/.local/bin", f"{self.home}/.local/share"
        os.makedirs(bin_); os.makedirs(share)
        os.symlink(f"{old}/bin/nightdrive", f"{bin_}/nightdrive")           # the moved checkout's: replaced
        os.symlink("/mnt/nas/tools/tasks", f"{bin_}/tasks")                 # the user's own, dead: kept as a .bak
        os.symlink("/run/media/u/USB/wallpapers", f"{share}/wallpapers")    # a drive not mounted: kept as a .bak
        fn = f'repo={REPO}\n' + function(REPO + "/link.sh", "link")
        r = self.sh(fn + f'link "$repo/bin/nightdrive" "{bin_}/nightdrive"; link "$repo/bin/tasks" "{bin_}/tasks"\n'
                    f'link "$repo/wallpapers" "{share}/wallpapers"')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(os.readlink(f"{bin_}/nightdrive"), REPO + "/bin/nightdrive")
        self.assertEqual([f for f in os.listdir(bin_) if f.startswith("nightdrive.bak")], [])
        self.assertEqual(len([f for f in os.listdir(bin_) if f.startswith("tasks.bak")]), 1)
        self.assertEqual(len([f for f in os.listdir(share) if f.startswith("wallpapers.bak")]), 1)

    @unittest.skipUnless(shutil.which("git"), "needs git")
    @unittest.skipIf(os.geteuid() == 0, "running as root: bootstrap.sh refuses before it looks at the clone")
    def test_a_clone_cut_off_says_so(self):
        d = f"{self.home}/dotfiles"
        subprocess.run(["git", "init", "-q", d], check=True)
        subprocess.run(["git", "-C", d, "remote", "add", "origin", "https://github.com/nightdrive-sh/nightdrive.git"],
                       check=True)
        stubs = f"{self.home}/stubs"
        os.makedirs(stubs)
        with open(f"{stubs}/dnf", "w") as f: f.write("#!/bin/sh\nexit 0\n")   # bootstrap.sh wants Fedora
        os.chmod(f"{stubs}/dnf", 0o755)
        r = subprocess.run(["bash", REPO + "/bootstrap.sh"], env={**self.env, "PATH": stubs + ":" + os.environ["PATH"]},
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, start_new_session=True)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("unfinished Nightdrive clone", r.stderr)
        self.assertNotIn("No such file", r.stderr)
        # Cut off during the checkout: HEAD and install.sh are there, another file of the commit isn't
        for name in ("install.sh", "link.sh"):
            with open(f"{d}/{name}", "w") as f: f.write("exit 0\n")
        git = ["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(git + ["add", "."], check=True)
        subprocess.run(git + ["commit", "-qm", "t"], check=True)
        subprocess.run(git + ["branch", "-qM", "main"], check=True)
        os.remove(f"{d}/link.sh")
        r = subprocess.run(["bash", REPO + "/bootstrap.sh"], env={**self.env, "PATH": stubs + ":" + os.environ["PATH"]},
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, start_new_session=True)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("unfinished Nightdrive clone", r.stderr)


if __name__ == "__main__":
    unittest.main()
