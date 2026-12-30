"""tests.py's report: each file's result as it ends, also into a pipe, the failures' output and the slowest; a run cut
short names the files that were running, and nothing a test starts outlives it (#5053).

Run through .github/ci/check.py --test .github/ci/tests_test.py."""
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check  # noqa: E402
import shares  # noqa: E402
import tests  # noqa: E402

OK = "import unittest\nclass T(unittest.TestCase):\n    def test_fine(self): pass\nunittest.main()\n"
FAIL = OK.replace("pass", "self.fail('the reason')")
SLOW = OK.replace("pass", "__import__('time').sleep(60)").replace("test_fine", "test_stuck")
# Leaves a process behind that holds the output open and says its pid
LEFT = OK.replace("pass", "print('pid', __import__('subprocess').Popen(['sleep', '60']).pid, flush=True)")


class Repo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="tests-test-")
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def files(self, **texts):
        for name, text in texts.items():
            with open(os.path.join(self.root, name + "_test.py"), "w") as fh:
                fh.write(text)
        subprocess.run(["git", "add", "."], cwd=self.root, check=True)

    def start(self, args="", setup=""):
        """tests.run in a process of its own, its output in a pipe as CI's log has it."""
        return self.python(f"{setup}\nsys.exit(tests.run({self.root!r}, jobs=2, {args}))")

    def python(self, code):
        # SIGINT as in a terminal: a shell's & leaves it ignored
        code = (f"import signal, sys; signal.signal(signal.SIGINT, signal.default_int_handler)\n"
                f"sys.path.insert(0, {HERE!r}); import tests\n{code}")
        p = subprocess.Popen([sys.executable, "-I", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p

    def whole(self, *args):
        p = self.start(*args)
        out = p.communicate(timeout=50)[0]
        return p.returncode, out


class Heavy(Repo):
    def test_the_apps_key_tests_come_after_the_rest(self):
        ok = "import time, unittest\nclass T(unittest.TestCase):\n    def test_it(self): time.sleep(%s)\nunittest.main()\n"
        self.files(a_appkeys=ok % 0, b_slow=ok % 1.5, c_quick=ok % 0)
        code, out = self.whole()
        self.assertEqual(code, 0, out)
        self.assertLess(out.index("ok   b_slow_test.py"), out.index("ok   a_appkeys_test.py"), out)

    def test_the_ones_that_measure_time_come_last_and_alone(self):
        """After the key tests too, and not beside each other: each says when it began and ended"""
        ok = ("import time, unittest\nclass T(unittest.TestCase):\n    def test_it(self):\n        print('AT', time.monotonic())\n"
              "        time.sleep(0.5)\n        print('AT', time.monotonic())\n        self.fail()\nunittest.main()\n")
        self.files(a_perf=ok, b_perf=ok, c_appkeys=ok, d_quick=ok)
        _, out = self.whole("", "tests.ALONE = ('a_perf_test.py', 'b_perf_test.py')")
        parts = out.split("test: FAIL ")[1:5]
        self.assertEqual([p.split()[0] for p in parts], ["d_quick_test.py", "c_appkeys_test.py", "a_perf_test.py", "b_perf_test.py"], out)
        at = [float(t) for p in parts for t in re.findall(r"AT ([\d.]+)", p)]
        self.assertEqual(at, sorted(at), out)
        self.assertEqual(len(at), 8, out)


    def test_a_run_cut_short_goes_on_to_no_other_part(self):
        """Also when no file was named as running: the last one had ended, and its home was being removed"""
        self.files(a=OK, b_appkeys=OK, c_perf=OK)
        _, out = self.whole("", "tests.ALONE = ('c_perf_test.py',)\n"
                            "tests.run_files = lambda root, part, *a, **kw: (print('BEGUN', part), ([], []))[1]")
        self.assertEqual(out.count("BEGUN"), 1, out)
        self.assertIn("3 files have no result", out)


class Report(Repo):
    def test_a_result_comes_while_others_run(self):
        self.files(a=SLOW, b=OK)
        p = self.start()
        self.assertIn("test: ok   b_test.py (1 tests", p.stdout.readline())
        self.assertIsNone(p.poll())
        p.terminate()
        p.stdout.read()

    def test_a_failure_has_its_output_and_is_named_at_the_end(self):
        self.files(a=FAIL, b=OK)
        code, out = self.whole()
        self.assertEqual(code, 1, out)
        self.assertIn("test: FAIL a_test.py", out)
        self.assertIn("the reason", out)
        self.assertIn("  a_test.py\ntest: 1 of 2 files passed", out)

    def test_a_failure_shows_under_all_the_test_prints(self):
        self.files(a=FAIL.replace("self.fail(", "[print('noise', i) for i in range(200)]; self.fail("), b=OK)
        code, out = self.whole()
        self.assertEqual(code, 1, out)
        self.assertIn("AssertionError: the reason", out)

    def test_the_slowest_are_listed(self):
        self.files(a=OK, b=OK.replace("pass", "__import__('time').sleep(1)"), c=OK)
        code, out = self.whole("", "tests.SLOWEST = 1")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"the slowest:\n +\d+\.\d s  b_test.py\ntest: 3 of 3")


class CutShort(Repo):
    def test_the_limit_names_the_running_file_and_its_test(self):
        self.files(a=SLOW, b=OK, c=SLOW, d=OK)
        start = time.monotonic()
        code, out = self.whole("limit=4")
        self.assertLess(time.monotonic() - start, 30)
        self.assertIn("CUT SHORT by its time limit", out)
        self.assertRegex(out, r"CUT  a_test.py \(running for \d")
        self.assertIn("test_stuck", out)
        self.assertNotIn("CUT  b_test.py", out)
        self.assertEqual(code, 3, out)   # a, c and d have no result, and that is no pass
        self.assertIn("1 not begun", out)

    def test_a_signal_does_too(self):
        for number in signal.SIGTERM, signal.SIGINT, signal.SIGHUP:
            with self.subTest(number):
                self.files(a=SLOW, b=OK)
                p = self.start()
                p.stdout.readline()   # b's result: the run is under way
                p.send_signal(number)
                out = p.communicate(timeout=30)[0]
                self.assertIn(f"CUT SHORT by {number.name}", out)
                self.assertIn("CUT  a_test.py", out)
                self.assertNotEqual(p.returncode, 0)

    def test_a_line_names_the_running_files_now_and_then(self):
        self.files(a=SLOW, b=OK)
        p = self.start("", "tests.NEWS = 2")
        lines = [p.stdout.readline(), p.stdout.readline()]
        self.assertRegex(lines[1], r"test: 1 of 2 done, running now: a_test.py \(\d+ s\)")


class Processes(Repo):
    def test_verifys_tests_end_with_it(self):
        self.files(a=LEFT.replace("flush=True)", "flush=True); __import__('time').sleep(60)"))
        for number in signal.SIGTERM, signal.SIGINT, signal.SIGHUP:
            with self.subTest(number):
                p = self.python("import concurrent.futures, threading, time\n"
                                "def tell():\n"
                                "    while True:\n"
                                "        for _, _, out in running.list():\n"
                                "            if 'pid ' in out: return print(out, flush=True)\n"
                                "        time.sleep(0.1)\n"
                                "with tests.ended_with_us() as running, concurrent.futures.ThreadPoolExecutor(1) as pool:\n"
                                "    threading.Thread(target=tell, daemon=True).start()\n"
                                f"    list(pool.map(lambda f: tests.run_one({self.root!r}, f, running), ['a_test.py']))")
                line = ""
                while "pid " not in line:
                    line = p.stdout.readline()
                p.send_signal(number)
                p.communicate(timeout=20)
                self.assertNotEqual(p.returncode, 0)
                self.assertTrue(self.gone(line))

    def gone(self, out):
        pid = int(out.split("pid ")[1].split()[0])
        for _ in range(50):
            try:
                with open(f"/proc/{pid}/stat") as fh:
                    if fh.read().rpartition(")")[2].split()[0] == "Z":   # ended, not yet reaped by its new parent
                        return True
            except OSError:
                return True
            time.sleep(0.1)
        return False

    def test_one_left_behind_holds_nothing_up_and_ends(self):
        self.files(a=LEFT)
        _, ok, seconds, _, _, out = tests.run_one(self.root, "a_test.py")
        self.assertTrue(ok, out)
        self.assertLess(seconds, 30)
        self.assertTrue(self.gone(out))

    def test_the_timeout_ends_the_test_and_what_it_started(self):
        self.files(a=LEFT.replace("flush=True)", "flush=True); __import__('time').sleep(60)"))
        self.addCleanup(setattr, tests, "TIMEOUT", tests.TIMEOUT)
        tests.TIMEOUT = 3
        _, ok, seconds, _, _, out = tests.run_one(self.root, "a_test.py")
        self.assertFalse(ok)
        self.assertIn("timed out after 3 s", out)
        self.assertLess(seconds, 30)
        self.assertTrue(self.gone(out))


class Shards(Repo):
    def test_together_they_take_every_file_once(self):
        self.files(**{n: OK for n in "abcdefg"})
        seen = []
        for n in 1, 2, 3:
            code, out = self.whole(f"shard=({n}, 3)")
            self.assertEqual(code, 0, out)
            seen += [line.split()[2] for line in out.splitlines() if line.startswith("test: ok")]
        self.assertEqual(sorted(seen), [f"{n}_test.py" for n in "abcdefg"])

    def test_dealt_out_by_the_time_each_takes(self):
        files = [f"{n}_test.py" for n in range(60)] + [f"{n}/appkeys_test.py" for n in "abcdef"]
        took = {**{f"{n}_test.py": 5 * n for n in range(20)}, **{f"{n}/appkeys_test.py": 20 * i for i, n in enumerate("abcdef", 1)}}
        dealt = [shares.share(files, n, 3, took) for n in (1, 2, 3)]
        self.assertEqual(sorted(sum(dealt, [])), sorted(files))
        parts = [([f for f in s if not f.endswith(shares.HEAVY)], [f for f in s if f.endswith(shares.HEAVY)]) for s in dealt]
        self.assertEqual([len(heavy) for _, heavy in parts], [2, 2, 2])
        walls = [shares.wall(light, took) + shares.wall(heavy, took) for light, heavy in parts]
        self.assertLess(max(walls) - min(walls), 0.2 * max(walls), walls)

    def test_the_busy_ones_are_apart(self):
        """However long the others are, a share has no more of them side by side than it must, and each file is in one still"""
        busy = [f"plugins/photos/lib/cloud_{n}_test.py" for n in range(6)]
        files = [f"{n}_test.py" for n in range(30)] + busy
        took = {**{f"{n}_test.py": 10 * n for n in range(30)}, **{f: 190 - 10 * i for i, f in enumerate(busy)}}
        dealt = [shares.share(files, n, 3, took) for n in (1, 2, 3)]
        self.assertEqual(sorted(sum(dealt, [])), sorted(files))
        self.assertEqual([sum(f in busy for f in s) for s in dealt], [2, 2, 2])
        walls = [shares.wall(s, took) for s in dealt]
        self.assertLess(max(walls) - min(walls), 0.2 * max(walls), walls)
        self.assertTrue(all(s == sorted(s, key=lambda f: -took[f]) for s in dealt))     # the longest isn't begun last

    def test_those_of_many_windows_are_apart(self):
        """One to a share, however long: beside each other they starve their share (#6018). The busy ones go where they aren't"""
        many = [f"plugins/{n}/app/ownkeys_test.py" for n in "abc"] + ["config/settings/moved_test.py"]
        busy = [f"plugins/photos/lib/cloud_{n}_test.py" for n in range(4)]
        files = [f"{n}_test.py" for n in range(30)] + many + busy
        took = {**{f"{n}_test.py": 10 * n for n in range(30)}, **dict(zip(many, (120, 110, 60, 20))), **dict.fromkeys(busy, 100)}
        dealt = [shares.share(files, n, 5, took) for n in range(1, 6)]
        self.assertEqual(sorted(sum(dealt, [])), sorted(files))
        self.assertEqual(sorted(sum(f in many for f in s) for s in dealt), [0, 1, 1, 1, 1])
        self.assertTrue(all(sum(f in busy for f in s) == 0 for s in dealt if many[0] in s))
        # Each takes all the cores while it runs: with that counted the shares are as long, so the longest has the least beside it
        load = [sum(took[f] * (shares.WORKERS if f in many else 1) for f in s) for s in dealt]
        self.assertLess(max(load) - min(load), 0.2 * max(load), load)

    def test_those_that_run_alone_are_apart_and_last(self):
        files = [f"{n}_test.py" for n in range(30)] + ["a/appkeys_test.py", *shares.ALONE]
        dealt = [shares.share(files, n, 3, {}) for n in (1, 2, 3)]
        self.assertEqual(sorted(sum(dealt, [])), sorted(files))
        self.assertEqual(sorted(s[-1] for s in dealt if s[-1] in shares.ALONE), sorted(shares.ALONE))
        for f in shares.ALONE:      # a renamed one would run beside the others again
            self.assertTrue(os.path.exists(os.path.join(tests.ROOT, f)), f)

    def test_in_cis_shares_too(self):
        """As ci.yml deals the files there are now. With more of them than shares, ci.yml needs another share"""
        with open(os.path.join(tests.ROOT, ".github/workflows/ci.yml")) as fh:
            of = int(re.search(r"--shard \S+/(\d+)", fh.read())[1])
        files = tests.discover(tests.ROOT)
        for n in range(1, of + 1):
            self.assertLessEqual(len([f for f in shares.share(files, n, of) if shares.MANY.match(f)]), 1, n)

    def test_the_times_are_read_from_cis_log(self):
        log = ["tests 1/2\tCheck\t2026-12-25T21:00:00Z test: ok   a/b_test.py (4 tests, 2 skipped: needs a, b (c), 20.9 s)\n",
               "tests 1/2\tCheck\t2026-12-25T21:00:00Z test: FAIL c_test.py (? tests, 300.0 s)\n", "test: 3 of 4 done\n"]
        self.assertEqual(shares.read(log), {"a/b_test.py": 20.9, "c_test.py": 300.0})

    def test_the_median_of_several_runs(self):
        log = [f"test: ok   a_test.py (1 tests, {s} s)" for s in ("20.0", "90.0", "22.0")] + ["test: ok   new_test.py (1 tests, 5.0 s)"]
        self.assertEqual(shares.read(log), {"a_test.py": 22.0, "new_test.py": 5.0})

    def test_one_the_run_cut_short_keeps_its_time(self):
        here = ".github/ci/tests_test.py"
        self.assertEqual(shares.anew({"new_test.py": 30}, {here: 90, "gone_test.py": 50, "new_test.py": 10}), {here: 90, "new_test.py": 30})


class AsRoot(Repo):
    @unittest.skipUnless(os.geteuid() == 0, "not root: every permission holds already")
    def test_a_file_that_can_not_be_read_holds_as_root(self):
        self.files(a="import os\nopen('x', 'w').close()\nos.chmod('x', 0)\ntry:\n    open('x')\nexcept PermissionError:\n    pass\nelse:\n    raise SystemExit(1)")
        _, ok, _, _, _, out = tests.run_one(self.root, "a_test.py")
        self.assertTrue(ok, out)

    def test_only_root_goes_without_chromiums_sandbox(self):
        for uid, flags in (0, "--no-sandbox"), (1000, None):
            with mock.patch.object(os, "geteuid", lambda uid=uid: uid), mock.patch.dict(os.environ):
                os.environ.pop("CHROMIUM_USER_FLAGS", None)
                self.assertEqual(tests.isolated_env("/tmp/h").get("CHROMIUM_USER_FLAGS"), flags)


class Refused(unittest.TestCase):
    def test_a_wrong_share_is_refused(self):
        self.assertEqual(check.shard("2/3"), (2, 3))
        for text in "0/3", "4/3", "x", "1":
            with self.assertRaises(ValueError):
                check.shard(text)


if __name__ == "__main__":
    unittest.main()
