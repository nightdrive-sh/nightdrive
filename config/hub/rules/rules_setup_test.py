"""`nightdrive hub setup … rules on|off|update` (rules_setup.py, #5733) against a fake machine (Ask's
install_test.FakeMachine: a throwaway home whose systemctl and tailscale only log) and the Hub in memory: on copies the
service's few files, which run there with nothing else of Nightdrive's, writes its unit and service.json, and needs no
sudo; what is missing there is said and changes nothing; update brings newer code and never older; off leaves nothing.

    .github/ci/check.py --test config/hub/rules/rules_setup_test.py
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parent / "ask"))
import rules_setup  # noqa: E402
import testhub  # noqa: E402  (config/hub/lib, which rules_setup put on the path)
from install_test import LOGGER, FakeMachine  # noqa: E402

UNIT = ".config/systemd/user/nightdrive-hub-rules.service"


@unittest.skipUnless(shutil.which("git") and shutil.which("tar"), "needs git and tar")
@unittest.skipUnless(importlib.util.find_spec("cryptography"), "needs python3-cryptography")
class RulesSetupTest(unittest.TestCase):
    def setUp(self):
        root = Path(tempfile.mkdtemp(prefix="rules-setup-"))
        self.addCleanup(shutil.rmtree, root, True)
        self.hub = testhub.TestHub()
        self.addCleanup(self.hub.stop)
        self.home = root / "there"
        (self.home / "run").mkdir(parents=True, mode=0o700)
        bin_ = root / "bin"
        bin_.mkdir()
        for name in ("sudo", "systemctl", "tailscale"):
            (bin_ / name).write_text(LOGGER % (name, "true"))
            (bin_ / name).chmod(0o755)
        self.log = root / "log"
        self.log.touch()
        self.machine = FakeMachine(self.home, "%s:/usr/bin:/bin" % bin_, self.log)
        self.folder = root / "remind-hub"
        (root / "conf/nightdrive").mkdir(parents=True)
        self.joined = root / "conf/nightdrive/hub.json"
        self.joined.write_text(json.dumps({"url": self.hub.url, "server": self.hub.mem.server_id}))
        for p in (mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(root / "conf"), "XDG_STATE_HOME": str(root / "st"),
                                               "REMIND_HUB_DIR": str(self.folder), "NIGHTDRIVE_HUB_NO_TIMER": "1"}),
                  mock.patch.object(rules_setup, "SETTLE", "0"),
                  mock.patch.object(rules_setup.remote, "confirm", lambda q: True)):
            p.start()
            self.addCleanup(p.stop)

    def on(self):
        return rules_setup.on("jari@hub", ssh=self.machine)

    def service(self):
        return json.loads((self.folder / "service.json").read_text())

    def test_on_then_off(self):
        self.assertEqual(0, self.on())
        unit = (self.home / UNIT).read_text()
        self.assertIn("--hub %s --hub-id %s" % (self.hub.url, self.hub.mem.server_id), unit)
        self.assertIn("systemctl --user enable nightdrive-hub-rules", self.log.read_text())
        self.assertNotIn("sudo", self.log.read_text())
        self.assertEqual((True, "jari@hub"), (self.service()["on"], self.service()["setup"]["where"]))
        self.assertIn("service.json", self.hub.live("remind"), "every other computer hears of it")
        src = self.home / rules_setup.BASE / "src"
        there = sorted(str(p.relative_to(src)) for p in src.rglob("*") if p.is_file())
        self.assertEqual(sorted(rules_setup.FILES), there)

        self.assertEqual(0, rules_setup.off("jari@hub", ssh=self.machine))
        self.assertFalse((self.home / UNIT).exists() or (self.home / rules_setup.BASE).exists())
        self.assertEqual({}, self.hub.live("remind"))
        self.assertFalse((self.folder / "service.json").exists())

    def test_another_machine_takes_over_and_off_at_the_wrong_one_leaves_it_on(self):
        self.assertEqual(0, self.on())
        first = self.service()
        self.assertIn("--service " + first["service"], (self.home / UNIT).read_text())
        self.assertEqual(0, self.on())
        self.assertEqual(first["service"], self.service()["service"], "again on the same machine: the same service")
        rules_setup.write_service(dict(first, service="fedcba9876543210",
                                       setup=dict(first["setup"], machine="other", where="jari@other")))
        self.assertEqual(0, self.on())
        now = self.service()
        self.assertNotIn(now["service"], (first["service"], "fedcba9876543210"))
        self.assertIn("--service " + now["service"], (self.home / UNIT).read_text())

        moved = dict(now, service="0123456789abcdef", setup=dict(now["setup"], machine="third", where="jari@third"))
        rules_setup.write_service(moved)
        self.assertEqual(0, rules_setup.off("jari@hub", ssh=self.machine), "what was left there goes")
        self.assertFalse((self.home / UNIT).exists())
        self.assertEqual(1, rules_setup.off("jari@hub", ssh=self.machine), "nothing there")
        self.assertEqual(moved, self.service())
        self.assertIn("service.json", self.hub.live("remind"))

    def test_another_users_on_the_same_machine_is_another_service(self):
        self.assertEqual(0, self.on())
        first = self.service()["service"]
        home = self.home.parent / "anna"
        (home / "run").mkdir(parents=True, mode=0o700)
        anna = FakeMachine(home, self.machine.env()["PATH"], self.log)
        self.assertEqual(0, rules_setup.on("anna@hub", ssh=anna))
        now = self.service()["service"]
        self.assertNotEqual(first, now)
        self.assertIn("--service " + now, (home / UNIT).read_text())
        self.assertIn("--service " + first, (self.home / UNIT).read_text(), "silent from now on")

    def test_a_hub_out_of_reach_from_here_isnt_a_success(self):
        self.assertEqual(0, self.on())
        self.assertTrue(rules_setup.sync_now())
        with mock.patch.object(rules_setup, "sync_now", lambda quiet=False: False):
            before = self.service()
            self.assertEqual(1, self.on())
            self.assertEqual(before, self.service())
        self.hub.stop()
        self.assertFalse(rules_setup.sync_now(quiet=True))

    def test_the_copied_files_run_by_themselves(self):
        self.assertEqual(0, self.on())
        cmd = next(ln for ln in (self.home / UNIT).read_text().splitlines() if ln.startswith("ExecStart="))[10:]
        p = subprocess.Popen(cmd.split(), env=self.machine.env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, cwd="/")
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertIn("following " + self.hub.url, p.stdout.readline())
        # Its waiting request open at the Hub: it got through its imports and its first look
        end = time.monotonic() + 20
        reads = lambda: [path for path, _ in self.hub.mem.reads]      # noqa: E731
        while "service.json" not in reads() and p.poll() is None and time.monotonic() < end:
            time.sleep(0.05)
        self.assertIn("service.json", reads())
        out = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); import webpush; "
                              "print(webpush.available())" % str(self.home / rules_setup.BASE /
                                                                 "src/config/companion/lib")],
                             capture_output=True, text=True, cwd="/")
        self.assertEqual("True\n", out.stdout, out.stderr)

    def test_what_is_missing_there_is_said_and_nothing_changes(self):
        self.joined.write_text(json.dumps({"url": self.hub.url, "server": "another"}))
        self.assertEqual(1, self.on())
        self.joined.unlink()
        self.assertEqual(1, self.on())
        self.assertFalse((self.home / UNIT).exists() or self.folder.exists())

    def test_a_service_that_stops_at_once_isnt_on(self):
        with mock.patch.object(rules_setup, "RUNS", "false %s %s %s"):
            self.assertEqual(1, self.on())
        self.assertFalse(self.folder.exists(), "no reminders go where nothing tells them")

    def test_update_only_to_newer_code(self):
        self.assertEqual(0, self.on())
        with mock.patch.object(rules_setup, "code_time", lambda files=None: 1000):
            rules_setup.write_service(dict(self.service(), code=1000))
            self.assertIsNone(rules_setup.pending())
            rules_setup.write_service(dict(self.service(), code=2000))
            self.assertIsNone(rules_setup.pending(), "a computer on dev put newer code there")
            rules_setup.write_service(dict(self.service(), code=500))
            self.assertIsNotNone(rules_setup.pending())
            self.assertEqual(("jari@hub", None), rules_setup.reach(self.service()))
            old = self.home / rules_setup.BASE / "src/config/hub/rules/server.py"
            old.write_text("old")
            self.assertEqual(1, rules_setup.update("jari@other", ssh=self.machine))
            self.assertEqual("old", old.read_text())
            self.assertEqual(0, rules_setup.update("jari@hub", ssh=self.machine))
            self.assertNotEqual("old", old.read_text())
            self.assertEqual((1000, "jari@hub"), (self.service()["code"], self.service()["setup"]["where"]))

    def test_a_synced_address_isnt_gone_to_by_itself(self):
        """service.json comes through the Hub: whoever writes it mustn't choose where nightdrive update opens ssh"""
        self.assertEqual(0, self.on())
        gone, remote, why = [], rules_setup.remote, io.StringIO()

        def run(where):
            rules_setup.write_service(dict(self.service(), code=1, setup=dict(self.service()["setup"], where=where)))
            said = io.StringIO()
            why.seek(0), why.truncate()
            with mock.patch.object(rules_setup, "update", lambda w, batch: gone.append(w) or 0), contextlib.redirect_stdout(said), \
                    contextlib.redirect_stderr(why):
                return rules_setup.run(), said.getvalue()
        self.assertEqual((1, "nightdrive hub setup jari@evil.example rules update\n"), run("jari@evil.example"))
        self.assertEqual([], gone)
        self.assertIn("jari@evil.example: an address from a synced file", why.getvalue())
        remote.remember("jari@evil.example")            # the user gave it themselves
        self.assertEqual((0, ""), run("jari@evil.example"))
        self.joined.write_text(json.dumps({"url": "https://box.tail1.ts.net:8470", "server": self.hub.mem.server_id}))
        for where, ok in (("jari@box", True), ("jari@box.tail1.ts.net", True), ("ssh://jari@BOX:22", True), ("ssh:box", True),
                          ("jari@box.evil.example", False), ("jari@ts.net", False), ("jari@boxes", False)):
            self.assertEqual(ok, remote.known(where), where)

    def test_by_hand_where_update_cant_reach_it(self):
        self.assertIn("on box-1: nightdrive hub setup here rules update",
                      rules_setup.reach({"setup": {"where": "here", "from": "box-1"}})[1])
        self.assertIn("USER@HOST", rules_setup.reach({"setup": {"where": "-oProxyCommand=x"}})[1])
        self.assertIn("USER@HOST", rules_setup.reach({})[1])

    def test_as_nightdrive_update_runs_it(self):
        """python3 -I in a process of its own, which leaves the script's folder out of the path (#6038)"""
        self.assertEqual(0, self.on())
        s, new = self.service(), 1 << 40
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        env["HOME"] = str(self.home)

        def update(what, code, ha, **setup):
            rules_setup.write_service(dict(s, code=code, ha={"code": ha, "service": "ab"}, setup=dict(s["setup"], **setup)))
            r = subprocess.run([sys.executable, "-I", str(HERE / "rules_setup.py"), what], env=env, capture_output=True,
                               text=True, timeout=60)
            self.assertNotIn("Traceback", r.stderr)
            return r.returncode, r.stdout

        # Set up on another computer, at an address this one hasn't gone to: nothing is reached, the command is named
        far = {"where": "jari@far.example", "from": "box-1"}
        self.assertEqual((0, ""), update("pending", new, new, **far))
        self.assertEqual((0, ""), update("run", new, new, **far))
        self.assertEqual((1, ""), update("pending", new, 1, **far))
        self.assertEqual((1, "nightdrive hub setup jari@far.example rules ha update\n"), update("run", new, 1, **far))
        self.assertEqual((1, "nightdrive hub setup jari@far.example rules update\n"), update("run", 1, 1, **far))
        # Set up on the Hub's machine itself
        self.assertEqual((1, "on box-1: nightdrive hub setup here rules ha update\n"),
                         update("run", new, 1, where="here", **{"from": "box-1"}))

    def test_a_failure_in_updates_step_is_one_line(self):
        self.assertEqual(0, self.on())

        def step(what, fails="ha_pending"):
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(rules_setup, fails, side_effect=ImportError("No module\nnamed 'x'")), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = rules_setup.step(what)
            self.assertEqual(1, err.getvalue().count("\n"), err.getvalue())
            self.assertIn("ImportError", err.getvalue())
            return code, out.getvalue()
        self.assertEqual((0, ""), step("pending"), "the update goes on without it")
        self.assertEqual((0, ""), step("run"), "the service itself is up to date")
        self.assertEqual((1, "nightdrive hub setup jari@hub rules update\n"), step("run", "update_service"))


if __name__ == "__main__":
    unittest.main()
