#!/usr/bin/env python3
"""overview.py, running.py, kept.py and ask_setup.py: what Settings › Backup and the top bar's mark show (#1615)."""
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import testenv  # noqa: E402
# A home of its own before conf.py reads it: no real backup, keyring or bus
TMP = testenv.isolate("backup-overview-test-")
import ask_setup  # noqa: E402
import cli  # noqa: E402
import conf  # noqa: E402
import kept  # noqa: E402
import overview  # noqa: E402
import restic  # noqa: E402
import running  # noqa: E402
import watch  # noqa: E402

HOME = os.environ["HOME"]


def stamp(hours_ago, now=None):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime((now or time.time()) - hours_ago * 3600))


def quiet(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue() + err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(conf.STATE_DIR, ignore_errors=True)
        shutil.rmtree(conf.CONFIG_DIR, ignore_errors=True)
        conf.save(conf.render("/nonexistent/repo", None, "echo x"))
        self.active, self.tick = True, None
        self.patch(watch, "timer_active", lambda: self.active)
        self.patch(overview, "next_tick", lambda: self.tick)

    def patch(self, module, name, value):
        self.addCleanup(setattr, module, name, getattr(module, name))
        setattr(module, name, value)

    def status(self, **st):
        conf.write_status(st)
        return overview.status()


class Problem(Base):
    def check_problem(self, kind, alert, text, advice="", **st):
        p = self.status(**st)["problem"]
        self.assertEqual((p["kind"], p["alert"]), (kind, alert), p)
        self.assertIn(text, p["text"])
        self.assertIn(advice, p["advice"])

    def test_good(self):
        self.assertIsNone(self.status(state="ok", last_ok=stamp(5))["problem"])
        self.assertIsNone(self.status(setup=stamp(1))["problem"], "just set up: nothing has gone wrong")

    def test_not_set_up(self):
        os.remove(conf.CONF)
        out = overview.status()
        self.assertFalse(out["configured"])
        self.assertIsNone(out["problem"])

    def test_failed(self):
        self.check_problem("failed", True, "The last try failed: Fatal: wrong password", "password-cmd", state="error",
                           error="Fatal: wrong password or no key found", last_ok=stamp(5))
        conf.save(conf.render("/nonexistent/repo", None))       # the keyring's: setup asks for it again
        self.check_problem("failed", True, "wrong password", "setup /nonexistent/repo --existing", state="error",
                           error="Fatal: wrong password or no key found", last_ok=stamp(5))
        # ssh's own words have "password" in them too: not the repository's
        self.check_problem("failed", True, "publickey", "Check that ssh", state="error",
                           error="Permission denied (publickey,password).", last_ok=stamp(5))
        self.check_problem("failed", True, "No backup in 4 days", state="error", error="x", last_ok=stamp(97))

    def test_a_path_left_out_isnt_a_failed_backup(self):
        self.check_problem("failed", True, "/srv isn't there", "Plug the disk in", state="error", last_ok=stamp(5),
                           error="/srv isn't there, so it was left out (a path in x)", summary={"missing": ["/srv"]})

    def test_out_of_reach_only_after_days(self):
        self.check_problem("waiting", False, "out of reach", "by itself", state="offline", error="box:22 out of reach",
                           last_ok=stamp(30))
        self.check_problem("stale", True, "No backup in 4 days: box:22", "by itself", state="offline",
                           error="box:22 out of reach", last_ok=stamp(97))
        self.check_problem("waiting", False, "keyring", "Log in", state="waiting", error="the keyring is locked",
                           last_ok=stamp(30))

    def test_timer(self):
        self.active = False
        self.check_problem("stale", True, "isn't running", "Turn Daily backup on", state="ok", last_ok=stamp(97))
        cli.timer(False)        # turned off by the person: not a fault
        self.check_problem("waiting", False, "as you turned it off", state="ok", last_ok=stamp(97))
        self.assertEqual(overview.status()["timer"], "off by you")
        # … but a try of theirs that failed is
        self.check_problem("failed", True, "The last try failed", state="error", error="x", last_ok=stamp(97))

    def test_broken_settings(self):
        # A run fails on them before it writes its status: the page and the bar tell it all the same
        with open(conf.CONF, "a") as f:
            f.write("paths = ~/Work\n")
        out = self.status(state="ok", last_ok=stamp(5))
        self.assertTrue(out["configured"])
        self.assertTrue(out["problem"]["alert"])
        self.assertIn("is not a setting", out["problem"]["text"])
        self.assertEqual(quiet("status")[0], 1)
        self.assertEqual(quiet("status", "--json")[0], 0)
        if os.geteuid():        # root reads it all the same
            os.chmod(conf.CONF, 0)
            self.assertTrue(overview.status()["problem"]["alert"])


class NextRun(unittest.TestCase):
    def test_first_tick_once_due(self):
        now = time.mktime((2026, 12, 13, 16, 30, 0, 0, 0, -1))
        tick = now + 40 * 60                                    # 17:10, then hourly

        def at(st):
            return overview.next_run(st, tick, now)[11:16]
        self.assertEqual(at({"last_ok": stamp(18, now)}), "19:10")      # due at 18:30
        self.assertEqual(at({"last_ok": stamp(30, now)}), "17:10")
        self.assertEqual(at({"setup": stamp(0.1, now)}), "18:10")       # FIRST_WAIT_HOURS from the setup
        self.assertIsNone(overview.next_run({}, None, now))


class Running(Base):
    def test_lock_says_what_runs(self):
        self.assertIsNone(running.read())
        with cli.Lock():
            running.progress({"percent_done": 0.4219, "bytes_done": 42, "total_bytes": 100})
            got = overview.status()["running"]
            self.assertEqual((got["what"], got["percent"], got["bytes_done"]), ("backup", 42, 42))
            running.phase("prune")
            self.assertEqual(running.read()["since"], got["since"])
            self.assertNotIn("percent", running.read())
            self.assertIn("already running", quiet("run", "--background")[1])
            # Reading the status never takes the run's lock
            with self.assertRaises(cli.Busy):
                cli.Lock().__enter__()
            self.assertIsNotNone(running.read(), "one turned away leaves the run's file")
        self.assertIsNone(running.read())

    def test_full_disk_leaves_no_files(self):
        self.patch(conf.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("No space left on device")))
        running.write({"pid": 1})
        self.assertEqual(os.listdir(conf.STATE_DIR), [])

    def test_killed_run_isnt_running(self):
        p = subprocess.Popen(["sleep", "30"])
        start = running.proc_start(p.pid)
        running.write({"pid": p.pid, "start": start, "what": "backup", "since": conf.now()})
        self.assertIsNotNone(running.read())
        running.write({"pid": p.pid, "start": start - 1, "what": "backup", "since": conf.now()})
        self.assertIsNone(running.read(), "the pid is another process's by now")
        p.kill()
        p.wait()
        running.write({"pid": p.pid, "start": start, "what": "backup", "since": conf.now()})
        self.assertIsNone(running.read())


class Kept(Base):
    def test_only_this_repositorys(self):
        cfg = conf.load()
        kept.save_unreadable(cfg, [{"path": "/home/x/a", "error": "permission denied"}])
        conf.write_status({"summary": {"unreadable": 3}})
        got = json.loads(quiet("unreadable", "--json")[1])
        self.assertEqual((got["count"], got["files"][0]["path"]), (3, "/home/x/a"))
        self.assertIn("and 2 more", quiet("unreadable")[1])
        self.assertEqual(stat.S_IMODE(os.stat(conf.STATE_DIR / "unreadable.json").st_mode), 0o600)
        self.assertNotIn("/home/x/a", quiet("status", "--json")[1], "names stay out of what Claude reads")
        self.assertIsNone(kept.unreadable(dict(cfg, repository="/another")))

    def test_own_snapshots(self):
        self.patch(restic, "machine_tag", lambda: "machine-me")
        self.patch(kept.socket, "gethostname", lambda: "fedora")
        snaps = [{"id": "1", "hostname": "fedora", "time": "2026-01-01", "tags": ["nightdrive", "machine-me"]},
                 {"id": "2", "hostname": "fedora", "time": "2026-01-03", "tags": ["nightdrive", "machine-other"]},
                 {"id": "3", "hostname": "fedora", "time": "2026-01-02"},
                 {"id": "4", "hostname": "box", "time": "2026-01-04"}]
        self.assertEqual([s["id"] for s in kept.own(snaps)], ["3", "1"])


class Setup(Base):
    def test_place(self):
        self.assertEqual(ask_setup.place(" ~/disk "), HOME + "/disk")
        self.assertEqual(ask_setup.place("sftp:box:/home/x"), "sftp:box:/home/x")
        self.assertIsNone(ask_setup.place("backup"))       # a folder wherever the terminal opened
        self.assertIsNone(ask_setup.place(""))

    def test_no_one_to_ask_or_set_up_already(self):
        self.assertIn("set up already", quiet("setup")[1])
        os.remove(conf.CONF)
        stdin, sys.stdin = sys.stdin, io.StringIO("")
        self.addCleanup(setattr, sys, "stdin", stdin)
        code, out = quiet("setup")
        self.assertEqual(code, 1)
        self.assertIn("REPOSITORY", out)


@unittest.skipUnless(shutil.which("restic"), "restic isn't installed")
class Whole(Base):
    """Real runs against a local repository in the test's own folder."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(os.path.join(HOME, "docs"), ignore_errors=True)
        os.makedirs(os.path.join(HOME, "docs"))
        with open(os.path.join(HOME, "docs", "a.txt"), "w") as f:
            f.write("hello")
        os.remove(conf.CONF)
        self.repo = os.path.join(TMP, "repo-%s" % self._testMethodName)
        code, out = quiet("setup", self.repo, "--password-cmd", "echo test", "--path", os.path.join(HOME, "docs"))
        self.assertEqual(code, 0, out)

    def test_run_leaves_the_page_what_it_shows(self):
        locked = os.path.join(HOME, "docs", "locked")
        if os.geteuid():
            with open(locked, "w") as f:
                f.write("x")
            os.chmod(locked, 0)
        self.assertEqual(quiet("run")[0], 0)
        out = overview.status()
        self.assertGreater(out["repository_size"], 0)
        self.assertEqual(out["snapshots"], 1)
        self.assertIsNone(out["running"])
        self.assertNotIn("unreadable_files", out["summary"])
        if os.geteuid():
            self.assertEqual(json.loads(quiet("unreadable", "--json")[1]),
                             {"count": 1, "files": [{"path": locked, "error": "permission denied"}]})
            os.chmod(locked, 0o600)
        # The list without the repository: away from it
        shutil.rmtree(self.repo)
        code, text = quiet("snapshots", "--json", "--cached")
        self.assertEqual((code, [s["own"] for s in json.loads(text)]), (0, [True]))
        self.assertEqual(quiet("snapshots", "--json")[0], 1)

    def test_recorded_before_the_prune_and_the_check(self):
        seen = []
        self.patch(restic, "forget", lambda *a: seen.append(conf.read_status().get("last_ok")))
        self.assertEqual(quiet("run")[0], 0)
        self.assertTrue(seen[0], "a run killed in the prune has backed up")

    @unittest.skipUnless(os.geteuid(), "root reads a folder of mode 000")
    def test_unreadable_folder_counts_once(self):
        locked = os.path.join(HOME, "docs", "locked")
        os.makedirs(locked)
        os.chmod(locked, 0)
        try:
            self.assertEqual(quiet("run")[0], 0)
        finally:
            os.chmod(locked, 0o700)
        got = json.loads(quiet("unreadable", "--json")[1])
        self.assertEqual((got["count"], [f["path"] for f in got["files"]]), (1, [locked]))

    def test_lost_keyring_password_is_asked_again(self):
        repo = self.repo + "-keyring"
        code, out = quiet("setup", repo, "--force", "--path", os.path.join(HOME, "docs"))
        self.assertEqual(code, 0, out)
        password = cli.keyring_get(repo)
        for lost in (lambda: cli.keyring_clear(repo), lambda: cli.keyring_store(repo, "another")):
            lost()
            before = cli.keyring_get(repo)
            self.patch(cli.getpass, "getpass", lambda *_: "wrong")
            self.assertEqual(quiet("setup", repo, "--existing")[0], 1)
            self.assertEqual(cli.keyring_get(repo), before, "a setup that failed leaves the keyring as it was")
            self.patch(cli.getpass, "getpass", lambda *_: password)
            code, out = quiet("setup", repo, "--existing")
            self.assertEqual((code, cli.keyring_get(repo)), (0, password), out)

    def test_background(self):
        code, out = quiet("run", "--background")
        self.assertEqual(code, 0, out)
        for _ in range(300):
            if conf.read_status().get("last_ok") and not running.read():
                break
            time.sleep(0.1)
        self.assertEqual(conf.read_status()["state"], "ok")


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
