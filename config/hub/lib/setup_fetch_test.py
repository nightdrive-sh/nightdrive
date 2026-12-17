"""setup.fetch() takes the pinned commit HUB_REF, never the Hub repo's newest (#4349): a local repo stands for GitHub's,
with commits after the pinned one.

    .github/ci/check.py --test config/hub/lib/setup_fetch_test.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import setup  # noqa: E402

GIT_ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def git(path, *args):
    return subprocess.run(["git", "-C", path] + list(args), check=True, capture_output=True, text=True,
                          env=GIT_ENV).stdout.strip()


@unittest.skipUnless(shutil.which("git"), "needs git")
class FetchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = os.path.join(self.tmp, "nightdrive-hub")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q")
        self.pinned = self.commit("pinned")
        self.newer = self.commit("newer, not pinned")
        env = {k: v for k, v in os.environ.items() if k != "HUB_FROM"}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", XDG_DATA_HOME=os.path.join(self.tmp, "data"))
        for p in (mock.patch.dict(os.environ, env, clear=True),
                  mock.patch.object(setup, "REPO", "file://" + self.repo),
                  mock.patch.object(setup, "HUB_REF", self.pinned),
                  mock.patch.object(setup, "HUB_TAG", "v0.1.0")):
            p.start()
            self.addCleanup(p.stop)

    def commit(self, text):
        with open(os.path.join(self.repo, "install-server.sh"), "w") as f:
            f.write("echo %s\n" % text)
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", text)
        return git(self.repo, "rev-parse", "HEAD")

    def code(self, src):
        with open(os.path.join(src, "install-server.sh")) as f:
            return f.read()

    def test_the_pinned_commit_not_the_newest(self):
        src, what = setup.fetch()
        self.assertEqual(self.code(src), "echo pinned\n")
        self.assertEqual(git(str(src), "rev-parse", "HEAD"), self.pinned)
        self.assertEqual(what, "Nightdrive Hub v0.1.0 (%s)" % self.pinned[:12])

    def test_again_puts_back_what_changed_there(self):
        src, _ = setup.fetch()
        # An older setup's clone of the default branch, an edit and a stray file: the pinned commit, and nothing else
        git(str(src), "fetch", "-q", setup.REPO, self.newer)
        git(str(src), "checkout", "-q", "--detach", "FETCH_HEAD")
        with open(os.path.join(src, "stray.sh"), "w") as f:
            f.write("echo stray\n")
        src, _ = setup.fetch()
        self.assertEqual(self.code(src), "echo pinned\n")
        self.assertEqual(sorted(os.listdir(src)), [".git", "install-server.sh"])

    def test_a_commit_the_repo_lacks_stops(self):
        with mock.patch.object(setup, "HUB_REF", "0" * 40):
            with self.assertRaisesRegex(RuntimeError, "Couldn't get the Hub's code \\(000000000000\\)"):
                setup.fetch()

    def test_no_tag_names_the_commit(self):
        with mock.patch.object(setup, "HUB_TAG", ""):
            self.assertEqual(setup.label(), "Nightdrive Hub (%s)" % self.pinned[:12])

    def test_the_pin_is_a_whole_commit(self):
        # As written in setup.py (release-pins reads it so too), not the value patched here
        with open(setup.__file__) as f:
            self.assertRegex(f.read(), '(?m)^HUB_REF = "[0-9a-f]{40}"$')


if __name__ == "__main__":
    unittest.main()
