"""container.py: what CI's container here is given, and that nothing of it stays (#6213). Podman is a stand-in: the
container itself is tried by every verify of a change with tests."""
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import container  # noqa: E402
sys.path.insert(0, os.path.join(HERE, "../../config/hypr/scripts"))
import gpu_turn  # noqa: E402

# No take: a turn on the GPU isn't the container's to ask for (#6359)
TURN = types.SimpleNamespace(wait_load=lambda: False)
# Its calls go to $CALLS; `run` prints RESULT, or stays until rm when there is none
PODMAN = r"""#!/bin/bash
printf '%s\n' "$*" >> "$CALLS"
case "$1 $2" in
  "image inspect") echo "$MADE" ;;
  "container inspect") echo true ;;
  "info --format") echo arm64 ;;
  rm*) touch "$CALLS.gone" ;;
  run*) [[ -n $RESULT ]] && { echo "$RESULT"; exit; }; while [[ ! -e $CALLS.gone ]]; do sleep 0.05; done; exit 137 ;;
  build*) exit "${BUILD:-0}" ;;
esac
"""


def git(root, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *args], cwd=root, check=True,
                          capture_output=True, text=True).stdout


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="container-test-")
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.root = self.repo()

    def write(self, root, **texts):
        for name, text in texts.items():
            with open(os.path.join(root, name), "w") as fh:
                fh.write(text)

    def repo(self):
        root = os.path.join(self.tmp, "repo")
        os.makedirs(root)
        git(root, "init", "-q")
        self.write(root, kept="1", changed="1", deleted="1", **{".gitignore": "ignored\n"})
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "first")
        return root


class Commit(Base):
    def test_the_change_as_if_committed(self):
        os.unlink(os.path.join(self.root, "deleted"))
        self.write(self.root, changed="2", new="3", ignored="4")
        before = git(self.root, "status", "--porcelain"), git(self.root, "count-objects")
        folder = os.path.join(self.tmp, "change")
        os.mkdir(folder)
        sha, objects = container.commit(self.root, folder)
        self.assertEqual((git(self.root, "status", "--porcelain"), git(self.root, "count-objects")), before)
        # As inside.sh reads it
        copy = os.path.join(self.tmp, "copy")
        git(self.tmp, "init", "-q", copy)
        self.write(copy, **{".git/objects/info/alternates": f"{objects}\n{folder}/objects\n"})
        git(copy, "checkout", "-q", "--detach", sha)
        self.assertEqual(sorted(os.listdir(copy)), [".git", ".gitignore", "changed", "kept", "new"])
        with open(os.path.join(copy, "changed")) as fh:
            self.assertEqual(fh.read(), "2")
        self.assertEqual(git(copy, "rev-parse", "HEAD^"), git(self.root, "rev-parse", "HEAD"))


    def test_git_says_why_it_cant(self):
        git(self.root, "init", "-q", "nested")      # a repo with no commit, which git won't add
        self.write(os.path.join(self.root, "nested"), f="1")
        folder = os.path.join(self.tmp, "change")
        os.mkdir(folder)
        with self.assertRaisesRegex(container.NotRun, "git add: .*nested"):
            container.commit(self.root, folder)


class Started(Base):
    def setUp(self):
        super().setUp()
        self.calls = os.path.join(self.tmp, "calls")
        bin_ = os.path.join(self.tmp, "bin")
        os.mkdir(bin_)
        self.write(bin_, podman=PODMAN)
        os.chmod(os.path.join(bin_, "podman"), 0o755)
        os.makedirs(os.path.join(self.root, "config/sandbox"))
        self.write(self.root, **{"config/sandbox/room.py": ""})
        self.env(PATH=f"{bin_}:{os.environ['PATH']}", CALLS=self.calls, MADE=str(int(time.time())), RESULT="")
        for name, value in ("CACHE", self.tmp), ("inputs", lambda root: "hash"):
            p = mock.patch.object(container, name, value)
            p.start()
            self.addCleanup(p.stop)

    def env(self, **values):
        p = mock.patch.dict(os.environ, values)
        p.start()
        self.addCleanup(p.stop)

    def called(self, word):
        with open(self.calls) as fh:
            return [line for line in fh.read().splitlines() if line.startswith(word)]

    def start(self, **kw):
        return container.started(self.root, ["a_test.py"], TURN, say=lambda _: None, **kw)

    def test_the_result(self):
        found = {"a_test.py": {"ran": 5, "failed": 0, "seconds": 1, "output": ""}}
        self.env(RESULT=json.dumps(found))
        with self.start() as job:
            self.assertEqual(job.result()[0], found)
        run = self.called("run")[0]
        self.assertIn("--cpus 1 ", run)
        self.assertRegex(run, r":/opt/nd-objects:ro .*:/opt/nd-change:ro ")
        self.assertEqual(self.called("build"), [])

    def test_it_goes_with_the_block(self):
        with self.assertRaises(ZeroDivisionError), self.start():
            1 / 0
        self.assertEqual(len(self.called("rm -f -t 0 nightdrive-sandbox-ci-")), 1)

    def test_it_goes_with_a_signal(self):
        with self.assertRaises(SystemExit) as e, self.start():
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(10)
        self.assertEqual(e.exception.code, 128 + signal.SIGTERM)
        self.assertEqual(len(self.called("rm -f")), 1)
        self.assertEqual(signal.getsignal(signal.SIGTERM), signal.SIG_DFL)

    def test_an_ignored_hangup_stays_ignored(self):
        self.addCleanup(signal.signal, signal.SIGHUP, signal.signal(signal.SIGHUP, signal.SIG_IGN))
        with self.start():
            os.kill(os.getpid(), signal.SIGHUP)

    def test_removed_until_it_is_gone(self):
        """Podman hadn't made it yet at the first rm"""
        with open(os.path.join(self.tmp, "bin/podman"), "w") as fh:
            fh.write(PODMAN.replace("rm*)", 'rm*) [[ -e $CALLS.first ]] || { touch "$CALLS.first"; exit 1; };'))
        with self.start():
            pass
        self.assertEqual(len(self.called("rm -f")), 2)

    def test_no_gpu(self):
        """What it takes no turn for, it isn't given"""
        with self.start():
            pass
        self.assertNotRegex(self.called("run")[0], r"--device|--privileged|--gpus|/dev|--group-add")

    def test_it_waits_for_a_place(self):
        """The second look finds one, and the load is looked at after the wait, also when the caller had seen it"""
        room = f"import os, sys\nif not os.path.exists({self.calls + '.room'!r}):\n" \
               f"    open({self.calls + '.room'!r}, 'w').close(); print('two run already', file=sys.stderr); sys.exit(2)"
        self.write(self.root, **{"config/sandbox/room.py": room})
        loads, said = [], []
        turn = types.SimpleNamespace(wait_load=lambda: loads.append(os.path.exists(self.calls + ".room")))
        with mock.patch.object(container, "LOOK", 0), mock.patch.object(container, "say_now", said.append), \
                container.started(self.root, ["a_test.py"], turn, load_seen=True, say=lambda _: None):
            pass
        self.assertEqual(len(self.called("run")), 1)        # written down by now, as it has ended
        self.assertEqual((loads, said), ([True], ["Waiting for a place for CI's container: two run already"]))

    def test_it_gives_up_on_a_place(self):
        """Both on room and on the one before it, whom it names"""
        self.write(self.root, **{"config/sandbox/room.py": "import sys; print('two run', file=sys.stderr); sys.exit(2)"})
        with mock.patch.object(container, "PLACE_WAIT", 0), mock.patch.object(container, "say_now", lambda _: None):
            with self.assertRaisesRegex(container.NotRun, "no place .*: two run"), self.start():
                self.fail("started")
            with open(os.path.join(self.tmp, "ci-start.lock"), "w") as other:
                other.write("dotfiles-1")
                other.flush()
                fcntl.flock(other, fcntl.LOCK_EX)
                with self.assertRaisesRegex(container.NotRun, "no place .*: dotfiles-1 waits or starts"), \
                        container.started(self.root, ["a_test.py"], gpu_turn, load_seen=True, say=lambda _: None):
                    self.fail("started")
        self.assertEqual(self.called("run"), [])

    def test_the_load_is_looked_at_again_after_a_build(self):
        turn = mock.Mock(spec=["wait_load"])
        with mock.patch.object(container, "BUILT", 0), \
                container.started(self.root, ["a_test.py"], turn, load_seen=True, say=lambda _: None):
            pass
        turn.wait_load.assert_called_once()

    def test_the_load_is_waited_for_once(self):
        for seen, times in (True, 0), (False, 1):
            turn = mock.Mock(spec=["wait_load"])
            with container.started(self.root, ["a_test.py"], turn, load_seen=seen, say=lambda _: None):
                pass
            self.assertEqual(turn.wait_load.call_count, times)
            os.unlink(self.calls + ".gone")

    def test_not_run_when_the_places_cant_be_told(self):
        self.write(self.root, **{"config/sandbox/room.py": "import sys; sys.exit('Podman said nothing')"})
        with self.assertRaisesRegex(container.NotRun, "Podman said nothing"), self.start():
            self.fail("started")
        self.assertEqual(self.called("run"), [])

    def test_an_old_image_is_made_anew_and_does_when_that_fails(self):
        self.env(MADE="1", BUILD="1")
        self.assertEqual(container.image(self.root, lambda _: None), "nightdrive-ci:hash")
        self.assertEqual(len(self.called("build")), 1)
        self.env(MADE="0")
        with self.assertRaisesRegex(container.NotRun, "wasn't built"):
            container.image(self.root, lambda _: None)


class Told(unittest.TestCase):
    def test_a_failure_and_rounds_left_out(self):
        got = {"a_test.py": {"ran": 5, "failed": 1, "output": "  why"}, "b_test.py": {"ran": 2, "failed": 0, "output": ""}}
        problems, notes = container.told(got, 900, 5)
        self.assertEqual(problems, ["test FAIL in CI's container: a_test.py (1 of 5 rounds)", "  why"])
        self.assertIn("b_test.py 2 of 5", notes[1])

    def test_not_one_round_is_a_finding(self):
        problems, _ = container.told({"a_test.py": {"ran": 0, "failed": 0, "output": ""}}, 900, 5)
        self.assertIn("not one round", problems[0])

    def test_skipped_tests_are_a_note(self):
        good = {"ran": 5, "failed": 0, "output": "", "skipped": 0, "reasons": []}
        problems, notes = container.told({"a_test.py": {**good, "skipped": 3, "reasons": ["needs Chromium"]},
                                          "b_test.py": good}, 60, 5)
        self.assertEqual(problems, [])
        self.assertEqual(notes[1:], ["CI's container: a_test.py skipped 3 tests there, so not tried: needs Chromium"])
        self.assertEqual(len(container.told({"b_test.py": good}, 60, 5)[1]), 1)


class SameAsCI(unittest.TestCase):
    """ci.yml and the container here differ only in what container.py says"""
    def setUp(self):
        with open(os.path.join(container.ROOT, ".github/workflows/ci.yml"), encoding="utf-8") as fh:
            self.yml = fh.read()

    def test_fedora_and_the_options(self):
        self.assertEqual(re.search(r"image: .*\|\| '(\d+)' \}\}", self.yml)[1], container.FEDORA)
        options = re.search(r"^ +options: (--.*)$", self.yml, re.M)[1].replace("=", " ").split()
        here = " ".join(container.OPTIONS).replace("=", " ").split()
        # AppArmor is Ubuntu's: Fedora has SELinux (label)
        self.assertEqual([o for o in options if o not in here and o != "apparmor"], [])

    def test_packages_come_from_the_one_list(self):
        self.assertIn("sed 's/#.*//' .github/ci/packages.txt | xargs dnf", self.yml)
        # git-core is needed before the checkout that has the list
        self.assertEqual(re.findall(r"dnf .*install (.*)", self.yml), ["git-core"])


if __name__ == "__main__":
    unittest.main()
