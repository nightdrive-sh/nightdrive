#!/usr/bin/env python3
"""What `nightdrive sandbox down --all` and `prune` remove (#5849): run with `.github/ci/check.py --test
config/sandbox/sandbox_test.py`. Podman is a fake with a few containers and images, which writes down what it was
told to remove: never another checkout's container, an image in use or the newest one."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

# containers: name -> the checkout it mounts; images: (id, tag), the newest first, as `images --sort created` has them
PODMAN = """#!{python}
import sys
a = sys.argv[1:]
containers, images, used = {containers!r}, {images!r}, {used!r}
if a[0] == "ps" and "index .Labels" in a[-1]:      # as 6.2 (#6359)
    sys.exit("cannot index slice/array with type string")
if a[0] == "ps" and "StartedAt" in a[-1]:
    if "status=paused" not in a:      # a soak's is frozen between its cycles, and counts (#5927)
        sys.exit("ps without the frozen ones")
    print("\\n".join(f"{{n}}\\t{{1000 + i}}\\t{{r}}\\t{{n[19:] or 'main'}}\\t{{'1' if '-ci-' in n else ''}}\\t{{n[19:]}}"
                    for i, (n, r) in enumerate(containers.items())))
elif a[0] == "ps" and "label=nightdrive.tests=1" in a:
    print("\\n".join(f"{{n}}\\t{{r}}" for n, r in containers.items() if "-ci-" in n))
elif "ExecIDs" in " ".join(a):
    print(1 if a[-1].endswith("-shell") else 0)
elif a[:2] == ["container", "inspect"]:
    if a[-1] not in containers:
        sys.exit(1)
    print("true" if "State.Running" in " ".join(a) else containers[a[-1]])
elif a[0] == "ps":
    print("\\n".join(used if "ImageID" in a[-1] else containers))
elif a[0] == "images":
    print("\\n".join(i if a[-1] == "{{{{.ID}}}}" else f"{{i}} localhost/nightdrive-sandbox:{{t}}" for i, t in images))
elif a[0] == "exec" and a[-2:] == ["bash", "-s"]:
    open({log!r}, "a").write(("end " if "end apps" in sys.stdin.read() else "? ") + a[-3] + "\\n")
elif a[0] == "info":
    print("arm64")
elif a[0] == "build":
    open({log!r}, "a").write("".join(a[i + 1] + "\\n" for i, x in enumerate(a) if x in ("--build-arg", "-t")))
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

    def run_(self, *argv, containers=None, images=(), used=(), code=0):
        f = self.home / "bin/podman"
        f.write_text(PODMAN.format(python=sys.executable, containers=containers or {}, images=list(images),
                                   used=list(used), log=str(self.log)))
        f.chmod(0o755)
        p = subprocess.run([str(self.repo / "config/sandbox/sandbox"), *argv], env=self.env, capture_output=True,
                           text=True, timeout=60)
        self.assertEqual(p.returncode, code, p.stderr)
        self.said = p.stderr
        return self.log.read_text().splitlines() if self.log.exists() else []

    def test_down_all_takes_this_checkouts_named_ones_too(self):
        there = {"nightdrive-sandbox": str(self.repo), "nightdrive-sandbox-k1": str(self.repo),
                 "nightdrive-sandbox-photos": str(self.home / "dotfiles-photos")}
        # Each one's desktop is asked to end before it is removed (#5986)
        self.assertEqual(self.run_("down", containers=there), ["end nightdrive-sandbox", "rm nightdrive-sandbox"])
        self.log.unlink()
        self.assertEqual(self.run_("down", "--all", containers=there),
                         ["end nightdrive-sandbox-k1", "rm nightdrive-sandbox-k1",
                          "end nightdrive-sandbox", "rm nightdrive-sandbox"])

    def test_build_takes_the_coprs_newest_packages_past_the_cache(self):
        self.assertRegex(self.run_("build")[0], r"^FRESH=\d+$")
        # Its layer is run again only when it uses the argument, declared before it
        text = (HERE / "Containerfile").read_text()
        self.assertRegex(text, r"(?m)^ARG FRESH=\nRUN .*\$\{FRESH.*dnf -y --refresh upgrade")

    def test_another_fedora_has_an_image_of_its_own(self):
        usual = self.run_("build")
        self.log.unlink()
        other = self.run_("--name", "x", "--fedora", "45", "build")
        self.assertEqual((usual[1], other[1]), ("FEDORA=44", "FEDORA=45"))
        self.assertNotEqual(usual[3], other[3])
        self.assertRegex((HERE / "Containerfile").read_text(), r"(?m)^ARG FEDORA=44\nFROM \S+/fedora:\$\{FEDORA\}$")
        self.log.unlink()
        self.env["NIGHTDRIVE_SANDBOX_FEDORA"] = "44"
        self.assertEqual(self.run_("build")[3], usual[3])      # asked for by its number, it is the same image
        self.run_("--fedora", "rawhide", "up", code=2)

    def test_a_sandbox_stays_on_the_fedora_its_up_had(self):
        # check, crash … after a down start it again by themselves, and took 44 without a word (#6125)
        rpms = self.home / "rpms"
        (rpms / "repodata").mkdir(parents=True)
        (rpms / "repodata/repomd.xml").write_text("one")
        state = self.home / ".cache/nightdrive/sandbox-x"
        state.mkdir(parents=True)
        (state / "base").write_text(f"45\n{rpms}\n")
        kept = self.run_("--name", "x", "build")
        self.assertEqual(kept[1], "FEDORA=45")
        self.assertRegex(kept[2], r"^RPMS=[0-9a-f]{16}$")
        self.log.unlink()
        self.assertEqual(self.run_("--name", "y", "build")[1:3], ["FEDORA=44", "RPMS="])
        self.log.unlink()
        self.assertEqual(self.run_("--name", "x", "--fedora", "44", "build")[1:3], ["FEDORA=44", "RPMS="])
        self.log.unlink()
        shutil.rmtree(rpms)
        self.assertEqual(self.run_("--name", "x", "build")[1:3], ["FEDORA=45", "RPMS="])
        self.assertIn("is gone", self.said)

    def test_other_local_packages_arent_taken_from_the_cache(self):
        rpms = self.home / "rpms"
        (rpms / "repodata").mkdir(parents=True)
        self.env["NIGHTDRIVE_SANDBOX_RPMS"] = str(rpms)
        seen = set()
        for text in ("one", "two"):
            (rpms / "repodata/repomd.xml").write_text(text)
            seen.add(self.run_("build")[2])
            self.log.unlink()
        self.assertEqual(len(seen), 2)
        # The layer that sets the repos up runs again only when it uses the argument, declared before it
        self.assertRegex((HERE / "Containerfile").read_text(), r"(?m)^ARG RPMS=\nRUN .*\$\{RPMS")

    def test_prune_keeps_the_newest_and_those_in_use(self):
        images = [("aaa", "newest"), ("bbb", "used"), ("ccc", "old"), ("ddd", "older")]
        self.assertEqual(self.run_("prune", images=images, used=["bbb"]),
                         ["rmi localhost/nightdrive-sandbox:old", "rmi localhost/nightdrive-sandbox:older"])

    def mac(self):
        """As on an Apple Silicon Mac, with a load and a kernel log of its own (gpu_turn.py), and its scripts there."""
        scripts = self.repo / "config/hypr/scripts"
        scripts.mkdir(parents=True)
        for f in ("gpu_turn.py", "gpu_log.py", "gpu_history.py", "gpu_queues.py", "gpu_stuck.py", "gpu_who.py", "signal_from.py"):
            shutil.copy(HERE.parent / "hypr/scripts" / f, scripts)
        gpu = self.home / "gpu"
        gpu.mkdir()
        (gpu / "cores").write_text("12")
        self.env["NIGHTDRIVE_GPU_TEST"] = str(gpu)
        return gpu

    def test_a_fourth_isnt_started_and_the_oldest_idle_one_is_named(self):
        self.mac()
        there = {f"nightdrive-sandbox-{n}": f"/w/{n}" for n in ("a", "b", "c")}
        cache = self.home / ".cache/nightdrive"
        for n, age in (("a", 0), ("b", 7200), ("c", 3600)):     # a, started first, is in use
            (cache / f"sandbox-{n}").mkdir(parents=True)
            (cache / f"sandbox-{n}/used").write_text("")
            t = time.time() - age
            os.utime(cache / f"sandbox-{n}/used", (t, t))
        for cmd in (("up",), ("shot", "x")):
            self.assertEqual(self.run_(*cmd, containers=there, code=2), [])
            self.assertIn("Idle the longest: nightdrive-sandbox-b, last used 2 h ago, of /w/b", self.said)
            self.assertIn("nightdrive sandbox --name b down", self.said)
        # One with a shell open in it is in use, however long ago that began
        self.run_("up", containers={**there, "nightdrive-sandbox-shell": "/w/shell"}, code=2)
        self.assertIn("Idle the longest: nightdrive-sandbox-b", self.said)
        (cache / "sandbox-b/used").write_text("")
        (cache / "sandbox-c/used").write_text("")
        self.run_("up", containers=there, code=2)
        self.assertIn("None is idle", self.said)

    def test_cis_containers_have_a_limit_of_their_own(self):
        """They have no GPU, so sandboxes and they don't count in each other's (#6359)"""
        self.mac()
        boxes = {f"nightdrive-sandbox-{n}": f"/w/{n}" for n in ("a", "b", "c")}
        ci = {f"nightdrive-sandbox-ci-{n}": "/w/a" for n in (1, 2)}

        def room(who, there):
            self.run_("help", containers=there)     # writes the fake Podman
            p = subprocess.run([sys.executable, "-I", str(self.repo / "config/sandbox/room.py"), who], env=self.env,
                               capture_output=True, text=True, timeout=60)
            return p.returncode, p.stderr
        self.assertEqual(room("--tests", {**boxes, "nightdrive-sandbox-ci-1": "/w/a"}), (0, ""))
        code, said = room("--tests", ci)
        self.assertEqual(code, 2)
        self.assertIn("nightdrive-sandbox-ci-1 of a, nightdrive-sandbox-ci-2 of a", said)
        two = dict(list(boxes.items())[:2])
        self.assertEqual(room("nightdrive-sandbox-new", {**two, **ci}), (0, ""))
        code, said = room("nightdrive-sandbox-new", {**boxes, **ci})
        self.assertEqual(code, 2)
        self.assertIn("3 sandboxes are up", said)

    def test_the_desktop_keeps_queues_of_its_own(self):
        """An M5's GPU has 32, and a window that gets none stays empty (#6360)"""
        mac = self.mac()

        def up(queues, *names, name="nightdrive-sandbox-new"):
            (mac / "queues").write_text(queues)
            self.run_("help", containers={f"nightdrive-sandbox-{n}": f"/w/{n}" for n in names})
            p = subprocess.run([sys.executable, "-I", str(self.repo / "config/sandbox/room.py"), name], env=self.env,
                               capture_output=True, text=True, timeout=60)
            return p.returncode, p.stderr
        self.assertEqual(up("15"), (0, ""))
        self.assertIn("No other sandbox is up", up("18")[1])
        code, said = up("20 a=5", "a")      # its own 7 and a turn's 2 would leave the desktop 1
        self.assertEqual(code, 2)
        self.assertIn("20 of the GPU's 32 queues are taken (5 by sandboxes), 2 more are kept for the sandboxes' own apps, "
                      "this needs 9, and 6 stay free", said)
        self.assertEqual(up("10 a=5", "a"), (0, ""))
        # One just started has none yet, but will; another's many don't stand for it
        self.assertEqual(up("12 a=10", "a"), (0, ""))
        self.assertIn("7 more are kept", up("12 a=10", "a", "b")[1])
        # Started again, all of its own go first
        self.assertEqual(up("28 a=14", "a", name="nightdrive-sandbox-a"), (0, ""))

    def test_one_started_again_waits_for_no_more_queues(self):
        """Its own are what it waits for otherwise (#6368)"""
        self.mac()
        turn = self.repo / "config/hypr/scripts/gpu_turn.py"
        turn.write_text(turn.read_text().replace('if __name__ == "__main__":', 'if __name__ == "__main__" and sys.argv[1:2] == ["run"]:\n'
                                                 '    print(*sys.argv[1:], file=sys.stderr)\nelif __name__ == "__main__":'))
        self.run_("up", containers={"nightdrive-sandbox": str(self.repo)})
        self.assertIn("run --light --in-sandbox -- ", self.said)
        self.run_("up")
        self.assertIn("run --light -- ", self.said)

    def test_none_starts_when_podman_cant_say_what_is_up(self):
        self.mac()
        f = self.home / "bin/podman"
        f.write_text("#!/bin/sh\necho 'database is locked' >&2; exit 125\n")
        f.chmod(0o755)
        for who in "--tests", "nightdrive-sandbox-new":
            p = subprocess.run([sys.executable, "-I", str(self.repo / "config/sandbox/room.py"), who], env=self.env,
                               capture_output=True, text=True, timeout=60)
            self.assertEqual((p.returncode, p.stdout), (1, ""))
            self.assertIn("can't tell what is up: podman ps: database is locked", p.stderr)

    def test_none_starts_after_a_failed_gpu(self):
        log = self.mac() / "kernel.log"
        for line in ("asahi 1.gpu: ** GPU timeout **",
                     "drm_aurora 2302600000.gpu: watchdog gave up on a render command of asid 44 (QID 79): at the head 2006 ms"):
            log.write_text(line)
            for cmd in ("up", "crash"):
                self.assertEqual(self.run_(cmd, code=5), [])
                self.assertIn("restart the Mac first", self.said)


if __name__ == "__main__":
    unittest.main()
