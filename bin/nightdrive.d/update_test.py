#!/usr/bin/env python3
"""nightdrive update's pull of the repos (pull_repos, repos.sh) and its lock (#4727), on real git repos in a throwaway
HOME: a fetch from a server that never answers ends at its time limit; a branch with no upstream, or a detached HEAD, is
listed as not updated, not "up to date" (Deck's own pinned clone excepted); a skip says why (own commits, another git's
index.lock, untracked files in the way); a second update can't start while one runs, its re-exec keeps the lock, and
update check waits its turn; what a pull brings is listed briefly (#5255). And config/system/firewall: a firewalld `firewall on` installed but never started is none.
Run through .github/ci/check.py --test bin/nightdrive.d/update_test.py."""
import fcntl, os, socket, subprocess, tempfile, threading, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
FIREWALL = os.path.join(REPO, "config/system/firewall")

# The parts sourced as bin/nightdrive does, with the repos to pull from $REPOS; prints what update would list at its end
HARNESS = f"""set -uo pipefail
repo=/nonexistent cache=$HOME/.cache/nightdrive external=$HOME/.local/share/nightdrive/plugins
for f in {HERE}/*.sh; do source "$f"; done
repos() {{ tr ':' '\\n' <<<"$REPOS"; }}
"""
PULL = HARNESS + """missed=() deck=0
pull_repos
for m in "${missed[@]}"; do echo "MISSED $m"; done
echo "DECK $deck"
"""


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.t = tmp.name
        self.home = os.path.join(self.t, "home"); os.makedirs(self.home)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "HYPRLAND_", "WAYLAND_", "GIT_", "ND_"))}
        self.env = {**env, "HOME": self.home, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                    "GIT_COMMITTER_EMAIL": "t@t"}

    def git(self, d, *a):
        return subprocess.run(["git", "-C", d, *a], env=self.env, check=True, capture_output=True, text=True).stdout

    def bash(self, script, timeout=60, **env):
        return subprocess.run(["bash", "-c", script], env={**self.env, **env}, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=timeout)


class Pull(Base):
    def setUp(self):
        super().setUp()
        self.origin = os.path.join(self.t, "origin.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.origin], env=self.env, check=True)
        seed = os.path.join(self.t, "seed")
        self.git(self.t, "clone", "-q", self.origin, seed)
        self.commit(seed, "a"); self.git(seed, "push", "-q", "origin", "HEAD:main")
        self.seed = seed

    def commit(self, d, name, text="x"):
        with open(os.path.join(d, name), "w") as f: f.write(text)
        self.git(d, "add", name); self.git(d, "commit", "-qm", name)

    def clone(self, name):
        d = os.path.join(self.t, name)
        self.git(self.t, "clone", "-q", self.origin, d)
        return d

    def news(self, name="b"):
        """A new commit on origin's main, after the clones were made"""
        self.commit(self.seed, name); self.git(self.seed, "push", "-q", "origin", "HEAD:main")

    def pull(self, *repos, **env):
        r = self.bash(PULL, REPOS=":".join(repos), **env)
        missed = [l[7:] for l in r.stdout.splitlines() if l.startswith("MISSED ")]
        return r, missed

    def test_fast_forward(self):
        d = self.clone("plain"); self.news()
        r, missed = self.pull(d)
        self.assertEqual(missed, [], r.stdout + r.stderr)
        self.assertEqual(self.git(d, "rev-parse", "HEAD"), self.git(self.origin, "rev-parse", "main"))

    def test_news_brief(self):
        """Only the newest few commits, each to its first sentence and cut short, then how many more (#5255)"""
        d = self.clone("plain")
        # A merge is neither listed nor counted in "more"
        self.git(self.seed, "switch", "-qc", "side"); self.commit(self.seed, "s")
        self.git(self.seed, "switch", "-q", "main"); self.git(self.seed, "merge", "-q", "--no-ff", "-m", "Merge side", "side")
        for i in range(8): self.news(f"n{i}")
        self.commit(self.seed, "long", "y")
        self.git(self.seed, "commit", "-q", "--amend", "-m", "Ääni " + "x" * 200 + ". Second sentence.")
        self.git(self.seed, "push", "-q", "origin", "HEAD:main")
        r, _ = self.pull(d)
        lines = [l for l in r.stdout.splitlines() if l.startswith("    ")]
        self.assertEqual(len(lines), 6, r.stdout)
        self.assertTrue(lines[0].startswith("    Ääni xxx") and lines[0].endswith("…"), lines[0])
        self.assertEqual(len(lines[0]), 4 + 96)
        self.assertEqual(lines[1:5], ["    n7", "    n6", "    n5", "    n4"])
        self.assertEqual(lines[5], "    … and 5 more")

    def test_no_upstream(self):
        d = self.clone("plain"); self.git(d, "switch", "-qc", "mybranch"); self.news()
        r, missed = self.pull(d)
        self.assertNotIn("up to date", r.stdout)
        self.assertEqual(len(missed), 1, r.stdout); self.assertIn("no upstream (branch mybranch)", missed[0])

    def test_detached(self):
        d = self.clone("plain"); self.git(d, "switch", "-q", "--detach"); self.news()
        r, missed = self.pull(d)
        self.assertEqual(len(missed), 1, r.stdout); self.assertIn("not on a branch", missed[0])

    def test_deck_pinned_clone_is_quiet(self):
        src = os.path.join(self.home, ".local/src"); os.makedirs(src)
        d = os.path.join(src, "deck"); self.git(self.t, "clone", "-q", self.origin, d)
        self.git(d, "switch", "-q", "--detach"); self.news()
        r, missed = self.pull(d)
        self.assertEqual(missed, [], r.stdout); self.assertIn("pinned", r.stdout)

    def test_own_commits(self):
        d = self.clone("plain"); self.commit(d, "mine"); self.news()
        r, missed = self.pull(d)
        self.assertEqual(len(missed), 1, r.stdout); self.assertIn("has its own commits", missed[0])

    def test_untracked_in_the_way(self):
        d = self.clone("plain"); self.news("b")
        with open(os.path.join(d, "b"), "w") as f: f.write("mine")
        r, missed = self.pull(d)
        self.assertEqual(len(missed), 1, r.stdout)
        self.assertIn("untracked files would be overwritten (b)", missed[0])
        self.assertNotIn("pull --rebase", missed[0])

    def test_index_lock(self):
        d = self.clone("plain"); self.news()
        open(os.path.join(d, ".git/index.lock"), "w").close()
        r, missed = self.pull(d)
        self.assertEqual(len(missed), 1, r.stdout)
        self.assertIn("another git command", missed[0]); self.assertNotIn("pull --rebase", missed[0])

    def test_fetch_time_limit(self):
        # Accepts and never answers: without a limit git waits for good
        s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(4); self.addCleanup(s.close)
        held = []
        def serve():
            while True:
                try: c, _ = s.accept()
                except OSError: return
                held.append(c)
        threading.Thread(target=serve, daemon=True).start()
        d = self.clone("plain")
        self.git(d, "remote", "set-url", "origin", f"http://127.0.0.1:{s.getsockname()[1]}/x.git")
        start = time.monotonic()
        r, missed = self.pull(d, ND_FETCH_TIMEOUT="2")
        self.assertLess(time.monotonic() - start, 20)
        self.assertEqual(missed, ["plain: couldn't fetch, not updated"], r.stdout)
        for c in held: c.close()


class Lock(Base):
    def hold(self):
        cache = os.path.join(self.home, ".cache/nightdrive"); os.makedirs(cache, exist_ok=True)
        f = open(os.path.join(cache, "update.lock"), "a"); self.addCleanup(f.close)
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with open(os.path.join(cache, "update.pid"), "w") as p: p.write("4242\n")
        return f

    def test_second_update_refused(self):
        self.hold()
        r = self.bash(HARNESS + "update_lock; echo rc=$?")
        self.assertIn("rc=1", r.stdout); self.assertIn("Another nightdrive update is running (pid 4242)", r.stderr)

    def test_reexec_keeps_it_and_others_wait(self):
        # The first takes it; its re-exec (fd inherited) takes it again; one started beside them is refused
        script = HARNESS + f"""update_lock || exit 9
ND_UPDATE_LOCK_FD=$update_lockfd bash -c '{HARNESS.replace("'", "'\\''")} update_lock && echo again=ok'
bash -c '{HARNESS.replace("'", "'\\''")} update_lock || echo other=refused' 2>/dev/null
"""
        r = self.bash(script)
        self.assertIn("again=ok", r.stdout, r.stderr); self.assertIn("other=refused", r.stdout)

    def test_check_waits_its_turn(self):
        self.hold()
        r = self.bash(HARNESS + "check; echo rc=$?")
        self.assertIn("rc=0", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".cache/nightdrive/updates")))


class Firewall(Base):
    """firewalld installed (list-unit-files has it), neither active nor enabled"""
    def status(self):
        stubs = os.path.join(self.t, "stubs"); os.makedirs(stubs, exist_ok=True)
        p = os.path.join(stubs, "systemctl")
        with open(p, "w") as f:
            f.write('#!/bin/sh\n[ "$1" = list-unit-files ] && { echo "firewalld.service disabled"; exit 0; }\nexit 1\n')
        os.chmod(p, 0o755)
        return subprocess.run([FIREWALL, "status"], env={**self.env, "PATH": f"{stubs}:/usr/bin:/bin"},
                              capture_output=True, text=True).stdout.strip()

    def test_off_by_the_user(self):
        self.assertEqual(self.status(), "off")

    def test_cut_short_is_none(self):
        pending = os.path.join(self.home, ".local/state/nightdrive/firewall-pending")
        os.makedirs(os.path.dirname(pending)); open(pending, "w").close()
        self.assertEqual(self.status(), "none")


if __name__ == "__main__":
    unittest.main()
