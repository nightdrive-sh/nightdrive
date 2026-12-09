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

    def test_links_of_a_moved_checkout_go(self):
        fn = f'repo={REPO}\n' + function(REPO + "/link.sh", "moved_repo")
        old = f"{self.home}/old-dotfiles"
        for target, gone in ((f"{old}/bin/nightdrive", True), (f"{old}/config/hypr", True), (f"{old}/wallpapers", True),
                             (f"{old}/bin/no-such-command", False), ("/mnt/nas/music", False),
                             (f"{old}/notbin/nightdrive", False)):
            r = self.sh(fn + f'moved_repo "{target}"')
            self.assertEqual(r.returncode == 0, gone, target)

    @unittest.skipUnless(shutil.which("git"), "needs git")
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


if __name__ == "__main__":
    unittest.main()
