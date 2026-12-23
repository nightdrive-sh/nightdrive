#!/usr/bin/env python3
"""What `nightdrive sandbox down --all` and `prune` remove (#5849): run with `.github/ci/check.py --test
config/sandbox/sandbox_test.py`. Podman is a fake with a few containers and images, which writes down what it was
told to remove: never another checkout's container, an image in use or the newest one."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# containers: name -> the checkout it mounts; images: (id, tag), the newest first, as `images --sort created` has them
PODMAN = """#!{python}
import sys
a = sys.argv[1:]
containers, images, used = {containers!r}, {images!r}, {used!r}
if a[:2] == ["container", "inspect"]:
    if a[-1] not in containers:
        sys.exit(1)
    print(containers[a[-1]])
elif a[0] == "ps":
    print("\\n".join(used if "ImageID" in a[-1] else containers))
elif a[0] == "images":
    print("\\n".join(i if a[-1] == "{{{{.ID}}}}" else f"{{i}} localhost/nightdrive-sandbox:{{t}}" for i, t in images))
elif a[0] in ("rm", "rmi"):
    open({log!r}, "a").write(a[0] + " " + a[-1] + "\\n")
"""


@unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "needs bash and git")
class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.log = self.home / "removed"
        # A checkout of its own: not a git repo, so its container is the main one's, nightdrive-sandbox
        self.repo = self.home / "dotfiles"
        shutil.copytree(HERE, self.repo / "config/sandbox")
        for f in ("packages.txt", "packages-hyprland.txt", "setup-hyprland-repo.sh"):
            (self.repo / f).write_text("")
        (self.home / "bin").mkdir()
        self.env = {"HOME": str(self.home), "PATH": f"{self.home / 'bin'}:{os.environ['PATH']}",
                    "GIT_CEILING_DIRECTORIES": str(self.home)}

    def run_(self, *argv, containers=None, images=(), used=()):
        f = self.home / "bin/podman"
        f.write_text(PODMAN.format(python=sys.executable, containers=containers or {}, images=list(images),
                                   used=list(used), log=str(self.log)))
        f.chmod(0o755)
        p = subprocess.run([str(self.repo / "config/sandbox/sandbox"), *argv], env=self.env, capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_down_all_takes_this_checkouts_named_ones_too(self):
        there = {"nightdrive-sandbox": str(self.repo), "nightdrive-sandbox-k1": str(self.repo),
                 "nightdrive-sandbox-photos": str(self.home / "dotfiles-photos")}
        self.assertEqual(self.run_("down", containers=there), ["rm nightdrive-sandbox"])
        self.log.unlink()
        self.assertEqual(self.run_("down", "--all", containers=there),
                         ["rm nightdrive-sandbox-k1", "rm nightdrive-sandbox"])

    def test_prune_keeps_the_newest_and_those_in_use(self):
        images = [("aaa", "newest"), ("bbb", "used"), ("ccc", "old"), ("ddd", "older")]
        self.assertEqual(self.run_("prune", images=images, used=["bbb"]),
                         ["rmi localhost/nightdrive-sandbox:old", "rmi localhost/nightdrive-sandbox:older"])


if __name__ == "__main__":
    unittest.main()
