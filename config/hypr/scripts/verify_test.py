"""Tests for nightdrive verify's choice of tests (#3964): a change runs its own tests, not half the suite.

The script is loaded as a module (it has no .py). Only related_tests, area, the secret scan of a branch's
commits (#4572) and whether a change needs a review (#4823) are tested: the other checks it runs are check.py's and the sandbox's own, tested there.
"""
import importlib.machinery
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "verify")
_loader = importlib.machinery.SourceFileLoader("verify", SCRIPT)
verify = importlib.util.module_from_spec(importlib.util.spec_from_loader("verify", _loader))
_loader.exec_module(verify)
sys.path.insert(0, os.path.dirname(SCRIPT))   # python3 -I leaves the test's folder out
import gpu_software   # noqa: E402
import gpu_turn   # noqa: E402
import verify_review   # noqa: E402

TESTS = {
    "plugins/tasks/lib/cli_test.py": "import cli\n",
    "plugins/tasks/lib/pin_test.py": "from pin import x\n",
    "plugins/mail/lib/cli_test.py": "import cli\n",
    "config/hypr/scripts/arrange_layout_test.py": "SCRIPT = 'arrange-layout'\n",
    "config/hypr/scripts/other_test.py": "runs scripts/arrange-layout and says verify\n",
    "config/inbox/store_test.py": "nothing\n",
    "config/quickshell/kit/textformat_test.py": '"""doc"""\n# verify-scans: config/quickshell/kit/*.qml\nimport re\n',
    "config/quickshell/kit/rowstate_test.py": "# verify-scans: plugins/*/app/**/*.qml config/welcome/*.qml\n",
    "config/quickshell/kept_test.py": 'APP = REPO / "plugins/tasks/app"\nPARTS = ("Reads.qml", "Status.js")\n# .github/ci/check.py\n',
    "config/quickshell/joined_test.py": 'os.path.join(REPO, "plugins", "tasks", "app", "Reads.qml")\n',
    "config/quickshell/another_test.py": 'APP = REPO / "plugins/mail/app"\nPARTS = ("Reads.qml", "MyStatus.js")\n',
    ".github/ci/sockets_test.py": "# verify-scans-text: one.sock two.sock\n",
}


REAL_BOX_UP = verify.box_up     # patched away in a test's setUp


class OnGpuTest(unittest.TestCase):
    """What draws runs in a turn on the GPU, and without one it is a finding, not run (#5967)"""
    def setUp(self):
        self.ran = []
        self.args = types.SimpleNamespace(no_sandbox=False, name=None, shot=["a"])
        self.apps = mock.Mock(reach=lambda *_: (set(), set()), touched=lambda *_: ["plugins/deck/app"], deleted_files=lambda *_: [],
                              check=lambda *_: (self.ran.append("apps"), ([], ["plugins/deck/app"], []))[1])
        p = mock.patch.object(verify, "sandbox", lambda _root, _name, *what: self.ran.append(what[0]))
        p.start()
        self.addCleanup(p.stop)
        for name, back in (("sandbox_check", ["sandbox: x"]), ("shots", (["shot b"], ["a.png"])), ("box_up", False)):
            p = mock.patch.object(verify, name, lambda *_, n=name, b=back: (self.ran.append(n), b)[1])
            p.start()
            self.addCleanup(p.stop)

    def on_gpu(self, take, use_sandbox=True):
        turns = types.SimpleNamespace(NoTurn=gpu_turn.NoTurn, take=take, weight=gpu_turn.weight)
        return verify.on_gpu("/r", "base", [], self.args, use_sandbox, None, turns, self.apps,
                             mock.Mock(over=lambda *_, **__: "deck costs"))

    def test_all_in_one_turn(self):
        # The sandbox's image is built before it (#6359)
        out = self.on_gpu(lambda kind: (self.ran.append("turn"), gpu_turn.Turn())[1])
        self.assertEqual(self.ran, ["_image", "box_up", "turn", "sandbox_check", "apps", "shots"])
        self.assertEqual(out, (["sandbox: x", "budget: deck costs", "shot b"], ["a.png"], ["plugins/deck/app"], []))

    def test_no_turn_is_a_finding(self):
        def take(kind):
            raise gpu_turn.NoTurn("the GPU has failed")
        out = self.on_gpu(take)
        self.assertEqual((self.ran, len(out[0])), (["_image", "box_up"], 1))
        self.assertIn("the GPU has failed", out[0][0])
        turns = types.SimpleNamespace(NoTurn=gpu_turn.NoTurn, take=take, weight=gpu_turn.weight)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(verify, "SHOT_DIR", tmp):
            self.assertEqual(verify.windows("/r", ["w=qs -p x"], None, [], turns), (["win w: the GPU has failed"], []))

    def test_a_sandbox_that_is_up_has_its_queues(self):
        # Waiting for as many again, it would wait for its own (#6360)
        needs = []
        with mock.patch.object(verify, "box_up", lambda *_: True):
            self.on_gpu(lambda kind, need=None: (needs.append(need), gpu_turn.Turn())[1])
        self.assertEqual(needs, [0])

    def test_app_loads_alone_take_no_turn(self):
        # Offscreen they open no GPU (#6370)
        self.args.shot = []
        out = self.on_gpu(lambda kind: self.fail("took a turn"), use_sandbox=False)
        self.assertEqual((self.ran, out[2]), (["apps"], ["plugins/deck/app"]))

    def test_a_window_drawn_without_the_gpu_takes_no_turn(self):
        def take(kind):
            raise gpu_turn.NoTurn("asked for one")
        turns = types.SimpleNamespace(NoTurn=gpu_turn.NoTurn, take=take, weight=gpu_turn.weight)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(verify, "SHOT_DIR", tmp), \
                mock.patch.object(gpu_software, "fits", lambda cmd: "app" in cmd[0]), \
                mock.patch.object(verify.subprocess, "run", lambda *_, **__: mock.Mock(returncode=1, stdout="ran", stderr="")):
            self.assertEqual(verify.windows("/r", ["a=qs -p app", "b=kitty"], None, [], turns)[0], ["win a: ran", "win b: asked for one"])

    def test_whose_sandbox_is_up(self):
        for said, name, up in (("main\t\n", None, True), ("ci-7\t1\n", None, False), ("", None, False),
                               ("a\t\nci-7\t1\n", "a", True), ("a\t\n", "b", False)):
            with mock.patch.object(verify.subprocess, "run", lambda *_, **__: mock.Mock(stdout=said)):
                self.assertEqual(REAL_BOX_UP("/r", name), up, (said, name))

    def test_nothing_to_draw_takes_none(self):
        self.apps.touched = lambda *_: []
        self.args.shot = []
        self.assertEqual(self.on_gpu(lambda kind: self.fail("took a turn"), use_sandbox=False), ([], [], [], []))


class InCiTest(unittest.TestCase):
    """The new and changed tests in CI's container (#6213): not run is said, never silent"""
    def setUp(self):
        class NotRun(Exception):
            pass
        self.box = types.SimpleNamespace(NotRun=NotRun, started=mock.MagicMock(), told=lambda found, seconds, rounds: ([found], [rounds]))
        self.box.started.return_value.__enter__.return_value.result.return_value = ("found", 1)
        self.box.started.return_value.__exit__.return_value = None

    def told(self, files=("a_test.py",), rounds=5, podman="/usr/bin/podman"):
        with mock.patch.object(verify.shutil, "which", lambda _: podman), \
                verify.in_ci("/r", list(files), rounds, self.box, gpu_turn) as wait:
            return wait()

    def test_the_result(self):
        self.assertEqual(self.told(), (["found"], [5]))
        self.box.started.return_value.__exit__.assert_called_once()

    def test_none_changed_or_none_wanted(self):
        self.assertEqual((self.told(files=()), self.told(rounds=0)), (([], []), ([], [])))
        self.box.started.assert_not_called()

    def test_without_podman_a_note(self):
        problems, notes = self.told(podman=None)
        self.assertEqual((problems, len(notes)), ([], 1))

    def test_not_started_or_no_turn_is_a_finding(self):
        for e in self.box.NotRun("three are up"), gpu_turn.NoTurn("the GPU has failed"):
            self.box.started.return_value.__enter__.side_effect = e
            problems, _ = self.told()
            self.assertIn(str(e), problems[0])


class RelatedTestsTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        for path, text in TESTS.items():
            os.makedirs(os.path.join(self.root, os.path.dirname(path)), exist_ok=True)
            with open(os.path.join(self.root, path), "w") as f:
                f.write(text)

    def related(self, *files):
        return verify.related_tests(self.root, list(files), sorted(TESTS))

    def test_a_changed_test_runs(self):
        self.assertEqual(self.related("config/inbox/store_test.py"), ["config/inbox/store_test.py"])

    def test_a_common_name_only_in_its_own_area(self):
        # cli.py in Tasks is Tasks' cli: Mail's cli_test.py imports a cli of its own
        self.assertEqual(self.related("plugins/tasks/lib/cli.py"), ["plugins/tasks/lib/cli_test.py"])

    def test_from_another_area_a_test_names_the_folder_too(self):
        """sessions_kept_test copied Tasks' Reads.qml, and #6050's verify didn't run it (#6055)"""
        kept, joined = "config/quickshell/kept_test.py", "config/quickshell/joined_test.py"
        self.assertEqual([t for t in self.related("plugins/tasks/app/Reads.qml") if "rowstate" not in t], [joined, kept])
        self.assertEqual(self.related("plugins/tasks/app/Status.js"), [kept])
        self.assertEqual(self.related("plugins/tasks/app/lib/Status.js"), [])      # another folder's
        self.assertEqual(self.related(".github/ci/check.py"), [])                  # in every test's docstring

    def test_an_import_counts(self):
        self.assertIn("plugins/tasks/lib/pin_test.py", self.related("plugins/tasks/lib/pin.py"))

    def test_a_distinctive_name_anywhere_and_its_test_beside_it(self):
        self.assertEqual(self.related("config/hypr/scripts/arrange-layout"),
                         ["config/hypr/scripts/arrange_layout_test.py", "config/hypr/scripts/other_test.py"])

    def test_a_bare_word_needs_its_folder(self):
        # "verify" in a sentence isn't this script; "scripts/verify" would be
        self.assertEqual(self.related("config/hypr/scripts/verify"), [])

    def test_docs_pick_none(self):
        self.assertEqual(self.related("plugins/tasks/README.md"), [])

    def test_a_folder_scan_runs_for_a_file_of_its_folder(self):
        # A kit Text without textFormat (#5127) is textformat_test's, which names no kit file (#5150)
        self.assertEqual(self.related("config/quickshell/kit/AppIconPanel.qml"),
                         ["config/quickshell/kit/textformat_test.py"])

    def test_a_scan_glob_keeps_to_its_folders(self):
        self.assertEqual(self.related("config/quickshell/kit/sub/Deeper.qml"), [])
        self.assertEqual(self.related("config/quickshell/kit/Theme.js"), [])
        self.assertEqual(self.related("config/welcome/Page.qml"), ["config/quickshell/kit/rowstate_test.py"])

    def test_double_star_is_any_depth(self):
        for f in ("plugins/mail/app/Row.qml", "plugins/mail/app/parts/deep/Row.qml"):
            self.assertEqual(self.related(f), ["config/quickshell/kit/rowstate_test.py"], f)
        self.assertEqual(self.related("plugins/mail/lib/Row.qml"), [])

    def test_the_repos_folder_tests_say_what_they_scan(self):
        # The real textformat_test carries its line: verify on a change like e38f9150 runs it
        repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(SCRIPT))))
        with open(os.path.join(repo, "config/quickshell/kit/textformat_test.py")) as f:
            globs = verify.scans(f.read())
        self.assertTrue(any(g.fullmatch("config/quickshell/kit/AppIconPanel.qml") for g in globs))

    def test_a_text_scan_runs_for_a_file_that_says_it(self):
        # sandbox crash's bus.py named the bus's sockets, and only CI ran the test that lists such files (#5972)
        os.makedirs(os.path.join(self.root, "config/new"))
        for name, text, tests in (("a.py", "S = 'x/two.sock'\n", [".github/ci/sockets_test.py"]), ("b.py", "S = 1\n", [])):
            with open(os.path.join(self.root, "config/new", name), "w") as f:
                f.write(text)
            self.assertEqual(self.related("config/new/" + name), tests)

    def test_area(self):
        self.assertEqual(verify.area("plugins/tasks/lib/cli.py"), "plugins/tasks")
        self.assertEqual(verify.area("config/inbox/store.py"), "config/inbox")
        self.assertEqual(verify.area("bin/nightdrive"), "bin")


@unittest.skipUnless(shutil.which("gitleaks"), "gitleaks is not installed")
class SecretsTest(unittest.TestCase):
    KEY = "api_key=q7Zt2LxV9bNc4KwR8mYp3HsD6fJg1TaE"   # made up

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.git("init", "-q")
        self.commit("old.sh", self.KEY)   # before the base: not this branch's
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                               *args], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, name, text):
        with open(os.path.join(self.root, name), "w") as f:
            f.write(text + "\n")
        self.git("add", name)
        self.git("commit", "-qm", name)

    def test_only_the_branchs_commits(self):
        self.commit("a.sh", "echo hi")
        self.assertEqual(verify.secrets(self.root, self.base), [])

    def test_a_secret_is_found_but_not_printed_even_when_taken_out_later(self):
        self.commit("a.sh", self.KEY)
        self.commit("a.sh", "echo hi")
        found = verify.secrets(self.root, self.base)
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("secrets: a.sh:1: generic-api-key"), found)
        self.assertNotIn(self.KEY[8:], found[0])

    def test_an_allowed_line(self):
        self.commit("a.sh", self.KEY + "  # gitleaks:allow (made up)")
        self.assertEqual(verify.secrets(self.root, self.base), [])

    def test_a_failed_scan_is_a_finding(self):
        self.assertEqual(verify.secrets(self.root, "nosuchrev")[0], "secrets: gitleaks failed")


class ReviewTest(unittest.TestCase):
    """verify_review.py: a big change, or a small one on a risky path, says a review is needed; a small ordinary one
    says it isn't (#4823)."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.git("init", "-q")
        self.write("plugins/today/lib/view.py", "x = 1\n")
        self.write("plugins/mail/lib/outgoing.py", "send = 1\n")
        self.write("plugins/today/lib/view_test.py", "t = 1\n" * 60)
        self.write("plugins/today/README.md", "words\n" * 60)
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                               *args], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, path, text, mode="w"):
        os.makedirs(os.path.join(self.root, os.path.dirname(path)), exist_ok=True)
        with open(os.path.join(self.root, path), mode) as f:
            f.write(text)

    def review(self, base=None):
        return verify_review.review(self.root, base or self.base)

    def test_a_big_change_needs_one(self):
        self.write("plugins/today/lib/view.py", "".join(f"x{i} = {i}\n" for i in range(80)))   # 80 added, 1 removed
        self.git("commit", "-qam", "more")
        self.write("plugins/today/lib/new.py", "y = 1\n" * 30)   # new, not yet in git
        rv = self.review()
        self.assertTrue(rv["needed"], rv)
        self.assertEqual((rv["lines"], rv["risks"]), (111, []))
        self.assertTrue(rv["line"].startswith("review: needed (111 lines of code (over 100))"), rv["line"])
        # the reviewer's diff names the new file, which git diff leaves out
        self.assertIn("and the new files plugins/today/lib/new.py", rv["line"])

    def test_a_small_ordinary_change_needs_none(self):
        self.write("plugins/today/lib/view.py", "x = 2\n")
        rv = self.review()
        self.assertFalse(rv["needed"], rv)
        self.assertEqual(rv["lines"], 2)
        self.assertTrue(rv["line"].startswith("review: not needed (2 lines of code, no risky paths)"), rv["line"])

    def test_a_small_risky_change_needs_one(self):
        self.write("plugins/calendar/app/EventDelete.qml", "Item {}\n")
        self.write("config/hypr/scripts/lock", "#!/bin/sh\n")
        rv = self.review()
        self.assertTrue(rv["needed"], rv)
        self.assertEqual(rv["risks"], [("the lock", "config/hypr/scripts/lock"),
                                       ("deletes, moves or saves user data", "plugins/calendar/app/EventDelete.qml")])
        self.assertIn("the lock: config/hypr/scripts/lock", rv["line"])

    def test_a_deleted_risky_file_counts(self):
        self.git("rm", "-q", "plugins/mail/lib/outgoing.py")
        self.git("commit", "-qm", "gone")
        self.assertEqual(self.review()["risks"], [("sends something out", "plugins/mail/lib/outgoing.py")])

    def test_tests_and_docs_dont_count_moved_either(self):
        self.write("plugins/today/lib/more_test.py", "t = 1\n" * 300)
        self.write("plugins/today/lib/save_test.py", "t = 1\n")   # a test's name is no risk
        self.git("mv", "plugins/today/lib/view_test.py", "plugins/today/lib/look_test.py")
        self.git("mv", "plugins/today/README.md", "plugins/today/GUIDE.md")
        self.write("plugins/today/lib/look_test.py", "t = 2\n", "a")
        self.write("plugins/today/GUIDE.md", "more\n", "a")
        self.git("commit", "-qam", "renamed")
        rv = self.review()
        self.assertEqual((rv["needed"], rv["lines"]), (False, 0), rv)

    def test_a_name_with_other_than_ascii(self):
        self.write("plugins/today/lib/sync_ä.py", "x = 1\n" * 120)   # new: counted, and a risk by its name
        self.write("plugins/today/lib/ä.md", "words\n" * 120)
        self.git("add", "plugins/today/lib/ä.md")   # in numstat, still a doc
        rv = self.review()
        self.assertEqual(rv["lines"], 120)
        self.assertEqual(rv["risks"], [("deletes, moves or saves user data", "plugins/today/lib/sync_ä.py")])

    def test_a_new_binary_doesnt_count(self):
        self.write("sounds/new.ogg", "\0\n" * 500)
        self.assertEqual(self.review()["lines"], 0)

    def test_a_wrong_base_says_so(self):
        rv = self.review("nosuchrev")
        self.assertIsNone(rv["needed"])
        self.assertTrue(rv["line"].startswith("review: unknown (no commit nosuchrev)"), rv["line"])

    def test_on_dev_it_says_only_uncommitted_counted(self):
        self.git("checkout", "-qb", "dev")
        self.write("plugins/today/lib/view.py", "x = 2\n")
        self.assertIn("2 uncommitted lines", self.review(self.git("rev-parse", "HEAD"))["line"])
        self.assertIn("--base", self.review(self.git("rev-parse", "HEAD"))["line"])

    def test_risky_paths(self):
        risky = ("config/hub/lib/client.py", "config/mcp/access.py", "config/mcp/registry.py", "plugins/mail/mcp.json",
                 "config/mcp/tools/mail.json", "config/quickshell/kit/ClaudePermit.qml", "plugins/1password/x.sh",
                 "config/greeter/nightdrive-lock.pam", "config/hypr/hyprlock.conf", "bin/nightdrive.d/update.sh",
                 "install.sh", "config/quickshell/InstallLevels.qml", "config/backup/excludes.txt",
                 "plugins/files/lib/fsops.py", "plugins/mail/app/SendStatus.qml",
                 "config/inbox/sender.py", "plugins/netdrive/lib/uploads.py", "config/quickshell/RemoveLevels.qml",
                 "config/systemd/user/nightdrive-update-check.timer", "config/companion/lib/permission.py",
                 "plugins/tasks/lib/turn.py", "config/hypr/scripts/ask-claude.d/setup.sh", "config/mcp/register.py",
                 "config/system/sshd-nightdrive.conf", "plugins/mail/lib/empty.py", "config/quickshell/SharePicker.qml")
        self.assertEqual([p for p in risky if not verify_review.risk(p)], [])
        ordinary = ("plugins/today/lib/view.py", "config/quickshell/Clock.qml", "plugins/tasks/lib/due.py",
                    "config/hypr/scripts/async-thing", "config/quickshell/Launcher.qml", "plugins/mail/lib/save_test.py",
                    # a word as part of another (shared, saver), a view's store, an empty state, an icon or a sound
                    "config/quickshell/kit/SharedKeys.js", "config/screensaver/SaverShell.qml",
                    "plugins/today/app/Store.qml", "config/quickshell/kit/AppEmpty.qml",
                    "config/thunderbird/icons/lucide/trash-2.svg", "sounds/system/lock.wav")
        self.assertEqual([p for p in ordinary if verify_review.risk(p)], [])

if __name__ == "__main__":
    unittest.main()
