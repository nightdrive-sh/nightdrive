#!/usr/bin/env python3
"""A notification when a service keeps failing (#3313): `python3 config/hypr/scripts/unit_failed_test.py`. The rules
(unit_failed.py) on their own, then `unit-failed UNIT` as its OnFailure= unit runs it, with journalctl, systemctl,
nmcli and the signal bus stubbed: a throwaway home, no notification shows and nothing of systemd's is asked. The
notification is unit.failed's default rule (#3778): a signal with notify true, and the catalogue's template for it."""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import unit_failed as uf  # noqa: E402

CMD = os.path.join(HERE, "unit-failed")
UNIT = "nightdrive-test-fail.service"

STUBS = {
    # MESSAGE_ID=…: the unit's last success (UF_OK, Unix seconds; none when empty), the message UF_OK_ID ("Finished"
    # unless given); otherwise its log, newest first
    "journalctl": """#!/bin/bash
if [[ $* == *MESSAGE_ID=* ]]; then
  [[ -n ${UF_OK:-} ]] && printf '{"__REALTIME_TIMESTAMP": "%s000000", "MESSAGE_ID": "%s"}\\n' "$UF_OK" \\
    "${UF_OK_ID:-39f53479d3a045ac8e11786248231fbf}"
else
  echo '{"MESSAGE_ID": "be02cf6855d2428ba40df7e9d022f03d", "SYSLOG_IDENTIFIER": "systemd", "MESSAGE": "Failed to start"}'
  echo '{"SYSLOG_IDENTIFIER": "systemd", "MESSAGE": "test.service: Main process exited, code=exited"}'
  echo '{"SYSLOG_IDENTIFIER": "fail", "MESSAGE": "KeyError: default_reminder"}'
  echo '{"SYSLOG_IDENTIFIER": "fail", "MESSAGE": "Traceback (most recent call last):"}'
fi""",
    "systemctl": """#!/bin/bash
case "$*" in
  *"-p After"*) echo "${UF_AFTER:-basic.target}" ;;
  *"-p Description"*) echo "Test service" ;;
  *"-p Type"*) echo "${UF_TYPE:-oneshot}" ;;
esac""",
    "nmcli": "#!/bin/bash\necho \"${UF_NET:-full}\"",
}


class Rules(unittest.TestCase):
    def test_streak_counts_failures_in_a_row(self):
        e = None
        for i in range(uf.FAILS - 1):
            e = uf.record(e, 1000 + i * 60, None, True)
            self.assertFalse(uf.due(e, 1000 + i * 60, False))
        e = uf.record(e, 2000, None, True)
        self.assertEqual(e["count"], uf.FAILS)
        self.assertEqual(e["since"], 1000)
        self.assertTrue(uf.due(e, 2000, False))

    def test_success_in_between_starts_again(self):
        e = uf.record(uf.record(None, 1000, None, True), 1060, None, True)
        e = uf.record(e, 1200, 1100, True)        # finished well at 1100, after the last failure
        self.assertEqual((e["count"], e["since"]), (1, 1200))
        e = uf.record(e, 1260, 1100, True)        # the same old success doesn't reset it again
        self.assertEqual(e["count"], 2)

    def test_once_per_quiet_period(self):
        e = {"count": 50, "since": 0, "last": 5000, "notified": 4000}
        self.assertFalse(uf.due(e, 4000 + uf.QUIET - 1, False))
        self.assertTrue(uf.due(e, 4000 + uf.QUIET, False))

    def test_network_unit_offline_and_young_streak(self):
        e = uf.record(None, 1000, None, False)
        self.assertNotIn("count", e)               # offline: not counted, no streak started
        for t in (2000, 2300, 2600):
            e = uf.record(e, t, None, True)
        self.assertFalse(uf.due(e, 2600, True))   # three in a row, but not for NETWORK_AGE yet
        self.assertTrue(uf.due(e, 2000 + uf.NETWORK_AGE, True))
        self.assertTrue(uf.due(e, 2600, False))

    def test_prune_forgets_old_units(self):
        now = 10 * uf.FORGET
        state = {"old.service": {"count": 3, "last": now - uf.FORGET - 1},
                 "new.service": {"count": 1, "last": now - 60}}
        self.assertEqual(list(uf.prune(state, now)), ["new.service"])

    def test_last_run_opens_where_its_output_began(self):
        # Newest first: systemd's failure lines, the run's own (a traceback over 2 s), its start, an earlier run
        def line(ts, msg, ident="fail", mid=None):
            e = {"__REALTIME_TIMESTAMP": str(int(ts * 1e6)), "MESSAGE": msg, "SYSLOG_IDENTIFIER": ident}
            return json.dumps({**e, "MESSAGE_ID": mid} if mid else e)
        journal = "\n".join([
            line(1003, "Failed to start", "systemd", "be02cf6855d2428ba40df7e9d022f03d"),
            line(1003, "Main process exited", "systemd"),
            line(1002.2, "KeyError: x"), line(1002.1, "  File x.py"), line(1002, "Traceback (most recent call last):"),
            line(1001, "synced 1"),        # a second before the trace: not its burst
            line(999, "Starting Test", "systemd", "7d4958e842da4a758f6c1cdc7b36dcc5"),
            line(900, "an earlier run's line")])
        orig = uf._run
        try:
            uf._run = lambda cmd: journal
            self.assertEqual(uf.last_run(UNIT, 5000), ("KeyError: x", 1002))
            uf._run = lambda cmd: "\n".join([line(1000.2, "error"), line(1000.1, "a"), line(1000, "b"),
                                              line(999.5, "the run's first line"),
                                              line(999, "Started", "systemd", uf.FINISHED), line(998, "before")])
            self.assertEqual(uf.last_run(UNIT, 5000), ("error", 999.5))      # back to the run's start
            chatty = [line(2000 - i * 0.25, f"line {i}") for i in range(200)]
            uf._run = lambda cmd: "\n".join(chatty)
            self.assertEqual(uf.last_run(UNIT, 5000), ("line 0", 2000 - uf.RUN_BACK))   # at most RUN_BACK back
            uf._run = lambda cmd: ""
            self.assertEqual(uf.last_run(UNIT, 5000), ("", 5000 - uf.RUN_BACK))
        finally:
            uf._run = orig
        self.assertRegex(uf.iso(1000.25), r"^1970-01-01T\d\d:\d\d:\d\d\.250[+-]\d\d:\d\d$")

    def test_message(self):
        now = time.time()
        s, b = uf.message(UNIT, {"count": 4, "since": now - 120}, now, "Test service", "KeyError: x")
        self.assertEqual(s, "Test service keeps failing")
        self.assertIn("Failed 4 times in a row since", b)
        self.assertIn("KeyError: x", b)
        self.assertIn(f"journalctl --user -u {UNIT}", b)


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        bindir = os.path.join(self.tmp.name, "bin")
        os.makedirs(bindir)
        for name, body in STUBS.items():
            path = os.path.join(bindir, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        # The signals go to a file, never to the desktop's own bus
        self.signals = os.path.join(self.tmp.name, "signals.log")
        stub = os.path.join(bindir, "signals-stub")
        with open(stub, "w") as f:
            f.write('#!/bin/bash\nprintf "%s\\n" "$2 $4" >> "$UF_SIGNALS"\n')
        os.chmod(stub, 0o755)
        self.env = {"HOME": self.tmp.name, "PATH": bindir + ":/usr/bin:/bin",
                    "NIGHTDRIVE_SIGNALS": stub, "UF_SIGNALS": self.signals}
        self.state = os.path.join(self.tmp.name, ".local/state/nightdrive/unit-failed.json")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, *args, **env):
        p = subprocess.run([sys.executable, "-I", CMD, *args], env={**self.env, **env}, capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def notices(self, wait=None):
        """The notifications: the unit.failed signals sent with notify true (the default rule shows only those)."""
        return [d for t, d in self.sent() if t == "unit.failed" and d["notify"]]

    def test_one_notice_for_a_unit_failing_every_minute(self):
        for _ in range(uf.FAILS - 1):
            self.assertIn("in a row", self.run_cmd(UNIT))
        self.assertEqual(self.notices(wait=False), [])
        self.assertIn("notified", self.run_cmd(UNIT))
        notes = self.notices()
        self.assertEqual(len(notes), 1)
        n = notes[0]
        self.assertEqual(n["summary"], "Test service keeps failing")
        self.assertIn(f"Failed {uf.FAILS} times in a row", n["message"])
        self.assertIn("KeyError: default_reminder", n["message"])   # its own last line, not systemd's
        self.assertIn(f"journalctl --user -u {UNIT}", n["message"])
        self.assertTrue(all(d["notify"] is False for t, d in self.sent()[:uf.FAILS - 1]))
        self.assert_template(n)
        for _ in range(5):                                   # and none more today
            self.assertNotIn("notified", self.run_cmd(UNIT))
        time.sleep(0.3)
        self.assertEqual(len(self.notices()), 1)
        units = json.loads(self.run_cmd("list", "--json"))["units"]
        self.assertEqual([(u["unit"], u["count"]) for u in units], [(UNIT, uf.FAILS + 5)])

    def assert_template(self, data):
        """The catalogue's default rule shows it as unit-failed did itself: its texts, tag and Show the log."""
        sys.path.insert(0, os.path.join(HERE, "../../signals"))
        import actions, catalog, rules_defaults, rules_match
        entries, _ = catalog.load()
        rule = rules_defaults.rules(entries)["unit.failed"]
        msg = {"t": "unit.failed", "data": data}
        self.assertTrue(rules_match.matches(rule, msg, lambda *_: None))
        self.assertFalse(rules_match.matches(rule, {"t": "unit.failed", "data": {**data, "notify": False}},
                                             lambda *_: None))
        a = actions.filled(rule["do"][0], msg)
        self.assertEqual((a["title"], a["body"], a["app"], a["tag"]),
                         (data["summary"], data["message"], "Nightdrive", f"unit-failed-{UNIT}"))
        self.assertEqual(a["actions"][0]["label"], "Show the log")
        self.assertEqual(a["actions"][0]["run"], ["nightdrive", "unit-failed", "log", UNIT, "--at", data["at"]])

    def sent(self):
        try:
            with open(self.signals) as f:
                return [(l.split(" ", 1)[0], json.loads(l.split(" ", 1)[1])) for l in f if l.strip()]
        except OSError:
            return []

    def test_log_opens_logs_when_installed(self):
        # Show the log: Logs on the run when it is installed (its desktop file), else journalctl in a terminal
        log = os.path.join(self.tmp.name, "argv.log")
        bindir = os.path.join(self.tmp.name, "bin")
        for name in ("logs", "nightdrive"):
            path = os.path.join(bindir, name)
            with open(path, "w") as f:
                f.write(f'#!/bin/bash\necho "{name} $*" >> "{log}"\n')
            os.chmod(path, 0o755)
        at = "2026-12-05T21:00:00.000+02:00"
        self.run_cmd("log", UNIT, "--at", at)
        apps = os.path.join(self.tmp.name, ".local/share/applications")
        os.makedirs(apps)
        open(os.path.join(apps, "nightdrive-logs.desktop"), "w").close()
        self.run_cmd("log", UNIT, "--at", at)
        self.run_cmd("log", UNIT)
        with open(log) as f:
            self.assertEqual(f.read().splitlines(), [
                f"nightdrive terminal --class floating-tui -- journalctl --user -e -n 500 -u {UNIT}",
                f"logs open journal:{UNIT} --at {at}",
                f"logs open journal:{UNIT}"])

    def test_unit_failed_signal_every_counted_failure(self):
        self.run_cmd(UNIT)
        self.run_cmd(UNIT)
        self.run_cmd(UNIT, UF_AFTER="network-online.target", UF_NET="none")    # offline: not counted, not sent
        self.assertEqual([(t, d["unit"], d["streak"]) for t, d in self.sent()],
                         [("unit.failed", UNIT, 1), ("unit.failed", UNIT, 2)])
        self.assertEqual(self.sent()[0][1]["description"], "Test service")

    def test_backup_opens_its_page(self):
        # #1615: the click opens Settings › Backup, and Show the log is a button beside it; other units' click is the log
        sys.path.insert(0, os.path.join(HERE, "../../signals"))
        import actions, catalog, rules_defaults
        rule = rules_defaults.rules(catalog.load()[0])["unit.failed"]
        self.run_cmd(UNIT)
        self.run_cmd("nightdrive-backup.service")
        (_, other), (_, backup) = self.sent()
        self.assertNotIn("page", other)
        shown = actions.filled(rule["do"][0], {"t": "unit.failed", "data": backup})["actions"]
        self.assertEqual([(b["label"], b.get("click")) for b in shown], [("Open", True), ("Show the log", None)])
        self.assertEqual(shown[0]["run"], ["qs", "ipc", "call", "launcher", "openLevel", "backup"])
        shown = actions.filled(rule["do"][0], {"t": "unit.failed", "data": other})["actions"]
        self.assertEqual([(b["label"], b.get("click")) for b in shown], [("Show the log", True)])
        self.assertTrue(rule["do"][0]["actions"][1]["click"], "the rule itself isn't changed by filling it")

    def test_recover_ends_the_streak_once(self):
        path = os.path.join(self.tmp.name, "state.json")
        uf.save({UNIT: {"count": 4, "since": 100, "last": 200, "notified": 150}}, path)
        oneshot = lambda unit: True                          # noqa: E731
        self.assertEqual(uf.recover(UNIT, 150, path, is_oneshot=oneshot), 0)   # a success before its last failure
        self.assertEqual(uf.recover(UNIT, 300, path, is_oneshot=oneshot), 4)
        self.assertEqual(uf.recover(UNIT, 400, path, is_oneshot=oneshot), 0)   # told once
        self.assertEqual(uf.load(path)[UNIT], {"last": 200, "notified": 150})
        self.assertEqual(uf.recover("other.service", 400, path, is_oneshot=oneshot), 0)

    def test_success_resets_the_count(self):
        self.run_cmd(UNIT)
        self.run_cmd(UNIT)
        ok = str(int(time.time()) + 1)                       # it ran well after those two
        time.sleep(1.1)
        self.assertIn(": 1 in a row", self.run_cmd(UNIT, UF_OK=ok))
        self.assertEqual(self.notices(wait=False), [])

    def test_long_running_unit_notifies(self):
        # Type=simple with Restart=on-failure: "Started" (the same message id as a oneshot's "Finished") just before
        # each failure isn't a run done well, so three failures in a row notify (#4745)
        for i in range(uf.FAILS):
            started = str(int(time.time()))
            if i:
                time.sleep(1.1)                              # the start is after the previous failure
            out = self.run_cmd(UNIT, UF_TYPE="simple", UF_OK=started)
            self.assertIn(f": {i + 1} in a row", out)
        self.assertEqual(len(self.notices()), 1)

    def test_long_running_unit_up_a_while_or_stopped_cleanly_starts_again(self):
        def entry(ts, mid):
            return json.dumps({"__REALTIME_TIMESTAMP": str(int(ts * 1e6)), "MESSAGE_ID": mid})
        orig = uf._run
        try:
            now = 100000
            uf._run = lambda cmd: entry(now - 5, uf.FINISHED)                 # restarted 5 s before it failed
            self.assertIsNone(uf.last_success(UNIT, now, is_oneshot=False))
            uf._run = lambda cmd: entry(now - uf.STAY_UP, uf.FINISHED)        # up STAY_UP: it had worked
            self.assertEqual(uf.last_success(UNIT, now, is_oneshot=False), now - uf.STAY_UP)
            uf._run = lambda cmd: "\n".join([entry(now - 5, uf.FINISHED), entry(now - 60, uf.STOPPED_OK),
                                              entry(now - 3600, uf.FINISHED)])  # stopped cleanly, then started
            self.assertEqual(uf.last_success(UNIT, now, is_oneshot=False), now - 60)
            # Newest first: the restart's start (newer than the failure being handled), the failure, the failed
            # run's start a day ago: it had worked, whatever the restart's start says
            uf._run = lambda cmd: "\n".join([entry(now - 1, uf.FINISHED), entry(now - 2, uf.FAILED),
                                              entry(now - 86400, uf.FINISHED), entry(now - 90000, uf.FAILED)])
            self.assertEqual(uf.last_success(UNIT, now, is_oneshot=False), now - 86400)
            # It failed as it was stopped (killed at logout): "Stopped" after "Failed with result" isn't clean
            uf._run = lambda cmd: "\n".join([entry(now - 2, uf.FAILED), entry(now - 5, uf.FINISHED),
                                              entry(now - 60, uf.STOPPED_OK), entry(now - 60.1, uf.FAILED)])
            self.assertIsNone(uf.last_success(UNIT, now, is_oneshot=False))
            uf._run = lambda cmd: entry(now - 5, uf.FINISHED)                 # a oneshot's "Finished" is one
            self.assertEqual(uf.last_success(UNIT, now, is_oneshot=True), now - 5)
        finally:
            uf._run = orig

    def test_recover_a_long_running_unit_on_a_clean_stop_only(self):
        path = os.path.join(self.tmp.name, "state.json")
        uf.save({UNIT: {"count": 2, "since": 100, "last": 200}}, path)
        simple = lambda unit: False                          # noqa: E731
        self.assertEqual(uf.recover(UNIT, 300, path, is_oneshot=simple), 0)              # its "Started"
        self.assertEqual(uf.recover(UNIT, 300, path, clean=True, is_oneshot=simple), 2)

    def test_sync_offline_never_notifies(self):
        for _ in range(10):
            self.assertIn("offline", self.run_cmd(UNIT, UF_AFTER="network-online.target basic.target", UF_NET="none"))
        self.assertEqual(self.notices(wait=False), [])
        self.assertEqual(json.loads(self.run_cmd("list", "--json"))["units"], [])

    def test_sync_online_notifies_once_the_streak_is_old(self):
        net = {"UF_AFTER": "network-online.target", "UF_NET": "full"}
        for _ in range(uf.FAILS + 2):
            self.run_cmd(UNIT, **net)
        self.assertEqual(self.notices(wait=False), [])        # failing, but only for seconds
        with open(self.state) as f:
            state = json.load(f)
        state[UNIT]["since"] -= uf.NETWORK_AGE
        with open(self.state, "w") as f:
            json.dump(state, f)
        self.assertIn("notified", self.run_cmd(UNIT, **net))
        self.assertEqual(len(self.notices()), 1)

    def test_list_when_nothing_fails(self):
        self.assertIn("No Nightdrive service is failing", self.run_cmd("list"))
        self.assertEqual(json.loads(self.run_cmd("list", "--json")), {"units": []})

    def test_usage(self):
        p = subprocess.run([sys.executable, "-I", CMD], env=self.env, capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("unit-failed UNIT", p.stderr)


class InstallTest(unittest.TestCase):
    """The notice only works once its template is in ~/.config/systemd/user: without it systemd logs "Failed to enqueue
    OnFailure=… not found" and nothing shows (#3364). link.sh installs it, and `nightdrive update` runs link.sh."""

    REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
    UNITS = os.path.join(REPO, "config", "systemd", "user")
    TEMPLATE = "nightdrive-unit-failed@.service"

    def read(self, *path):
        with open(os.path.join(self.REPO, *path)) as f:
            return f.read()

    def linked(self):
        """The config/systemd/user files link.sh links: its units=( … ) list and its own link lines."""
        text = self.read("link.sh")
        names = set(re.search(r"^units=\(([^)]*)\)", text, re.M).group(1).split())
        names |= set(re.findall(r'^link "\$repo/config/systemd/user/([^/"]+)"', text, re.M))
        return names

    def test_link_sh_installs_every_unit_of_the_repo(self):
        # A new unit there that link.sh leaves out reaches nobody's ~/.config/systemd/user
        here = {f for f in os.listdir(self.UNITS) if os.path.isfile(os.path.join(self.UNITS, f))}
        self.assertIn(self.TEMPLATE, here)
        self.assertEqual(here - self.linked(), set())

    def test_link_sh_reloads_systemd_after_linking(self):
        # A unit linked after the daemon-reload would be "not found" until the next login
        text = self.read("link.sh")
        self.assertLess(text.index('for u in "${units[@]}"; do link'), text.index("systemctl --user daemon-reload"))

    def test_update_runs_link_sh(self):
        self.assertIn('"$r/link.sh"', self.read("bin", "nightdrive.d", "update.sh"))

    def test_every_on_failure_names_the_whole_unit(self):
        # %n is the failed unit's whole name (nightdrive-mail-sync.service): the template's %i passes it on as such, and
        # unit-failed gives it to journalctl -u and systemctl show. A doubled .service.service is that, not a mistake.
        self.assertIn("unit-failed %i", self.read("config", "systemd", "user", self.TEMPLATE))
        units = [os.path.join(self.UNITS, f) for f in os.listdir(self.UNITS)]
        plugins = os.path.join(self.REPO, "plugins")
        for p in os.listdir(plugins):
            d = os.path.join(plugins, p, "systemd")
            units += [os.path.join(d, f) for f in os.listdir(d)] if os.path.isdir(d) else []
        lines = []
        for u in units:
            if os.path.isfile(u):
                with open(u) as f:
                    lines += [ln.strip() for ln in f if ln.startswith("OnFailure=nightdrive-unit-failed@")]
        self.assertTrue(lines)
        self.assertEqual(set(lines), {"OnFailure=nightdrive-unit-failed@%n.service"})


if __name__ == "__main__":
    unittest.main()
