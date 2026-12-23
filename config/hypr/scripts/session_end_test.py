#!/usr/bin/env python3
"""A restart that is refused says so (session-end, shutdown-held, #5822): `.github/ci/check.py --test
config/hypr/scripts/session_end_test.py`. On a bus of the tests' own, with a systemctl, logind and sound of its own in
PATH and HOME: nothing here can reach the machine's."""
import importlib.machinery, importlib.util, json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.realpath(os.path.join(HERE, "../../signals")))
sys.dont_write_bytecode = True
from testbus import Bus  # noqa: E402

SESSION_END = os.path.join(HERE, "session-end")
AKMODS = ["idle:sleep:shutdown", "akmods", "Akmods Transaction running", "block", 0, 50940]
DELAY = ["shutdown:sleep", "Nightdrive Companion", "The sessions' snapshot goes to the Hub first", "delay", 1000, 1786]
OURS = ["handle-lid-switch:sleep", "Nightdrive", "Shutting down", "block", 1000, 1]
BUILDING = "A driver for the new kernel is still being built. It takes a few minutes."


def load():
    loader = importlib.machinery.SourceFileLoader("shutdown_held", os.path.join(HERE, "shutdown-held"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("shutdown_held", loader))
    loader.exec_module(m)
    return m


class SessionEndTest(unittest.TestCase):
    def setUp(self):
        self.bus = Bus().start()
        self.addCleanup(self.bus.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.did = os.path.join(self.tmp, "did")
        self.script("systemd-inhibit", 'while [ "${1#--}" != "$1" ]; do shift; done\nexec "$@"')
        self.script("busctl", 'case "$*" in *PreparingForShutdown) cat "%s/going";; *) cat "%s/locks";; esac' % (
            self.tmp, self.tmp))
        self.going(False)
        self.systemctl(0)
        self.script("sounds", 'echo "sound $2" >>"%s"' % self.did,
                    os.path.join(self.bus.root, ".config/hypr/scripts"))
        self.locks(DELAY, OURS)
        self.env = {**self.bus.env, "PATH": self.tmp + ":" + os.environ["PATH"]}

    def script(self, name, body, folder=None):
        folder = folder or self.tmp
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, name), "w") as f:
            f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(os.path.join(folder, name), 0o755)

    def systemctl(self, code, error=""):
        self.script("systemctl", 'echo "systemctl $*" >>"%s"\n[ -z "%s" ] || echo "%s" >&2\nexit %d' % (
            self.did, error, error, code))

    def locks(self, *rows):
        with open(os.path.join(self.tmp, "locks"), "w") as f:
            json.dump({"type": "a(ssssuu)", "data": [rows]}, f)

    def going(self, down):
        with open(os.path.join(self.tmp, "going"), "w") as f:
            json.dump({"type": "b", "data": down}, f)

    def end(self, *args):
        """session-end run → (exit code, what it did in order, the signals it sent)."""
        s, f = self.bus.watcher(["restart.*", "shutdown.*"])
        with s, f:
            r = subprocess.run([SESSION_END, *args], env=self.env, capture_output=True, text=True, timeout=30)
            self.bus.datagram({"t": "shutdown.end-of-test", "data": {}})     # after the run's own, so nothing is waited for
            s.settimeout(10)
            sent = []
            while (m := json.loads(f.readline()))["t"] != "shutdown.end-of-test":
                sent.append((m["t"], m["data"]))
        did = []
        if os.path.exists(self.did):
            with open(self.did) as f:
                did = f.read().splitlines()
        return r.returncode, did, sent

    def test_goes_with_its_sound(self):
        self.assertEqual(self.end("reboot"), (0, ["sound shutdown", "systemctl reboot"], []))

    def test_a_lock_is_told_before_the_sound(self):
        self.locks(DELAY, AKMODS)
        self.assertEqual(self.end("reboot"), (3, [], [("restart.held", {"why": BUILDING, "who": "akmods"})]))
        self.assertEqual(self.end("poweroff")[2], [("shutdown.held", {"why": BUILDING, "who": "akmods"})])

    def test_systemctl_refuses(self):
        self.systemctl(1, "Call to Reboot failed: Access denied")
        self.assertEqual(self.end("reboot"), (3, ["sound shutdown", "systemctl reboot"], [
            ("restart.held", {"why": "Call to Reboot failed: Access denied", "who": ""})]))
        self.systemctl(1)
        self.assertEqual(self.end("poweroff")[2][0][1]["why"], "The system refused it and gave no reason.")

    def test_anyway_goes_past_the_lock(self):
        self.locks(AKMODS)
        self.assertEqual(self.end("reboot", "--anyway"), (0, ["systemctl reboot --check-inhibitors=no"], []))

    def test_anyway_refused_says_the_real_reason(self):
        self.locks(AKMODS)
        self.systemctl(1, "Call to Reboot failed: Connection timed out")
        self.assertEqual(self.end("reboot", "--anyway")[2][0][1]["why"], "Call to Reboot failed: Connection timed out")

    def test_a_lock_taken_during_the_sound(self):
        self.script("sounds", 'cp "%s/later" "%s/locks"' % (self.tmp, self.tmp),
                    os.path.join(self.bus.root, ".config/hypr/scripts"))
        self.locks(AKMODS)
        os.rename(os.path.join(self.tmp, "locks"), os.path.join(self.tmp, "later"))
        self.locks(DELAY)
        self.systemctl(1, "Call to Reboot failed: Operation denied due to active block inhibitor")
        self.assertEqual(self.end("reboot")[2], [("restart.held", {"why": BUILDING, "who": "akmods"})])

    def test_pressed_twice_is_not_a_refusal(self):
        self.going(True)
        self.systemctl(1, "Call to Reboot failed: There's already a shutdown or sleep operation in progress")
        self.assertEqual(self.end("reboot"), (0, ["sound shutdown", "systemctl reboot"], []))

    def test_no_lid_lock_goes_without(self):
        self.script("systemd-inhibit", "exit 1")
        self.assertEqual(self.end("reboot"), (0, ["sound shutdown", "systemctl reboot"], []))

    def test_the_button_never_fails_the_rule(self):
        """actions.py shows "A rule failed" for a button whose command fails, beside the refusal already told."""
        with open(os.path.join(HERE, "../../signals/power.json")) as f:
            entries = {e["name"]: e for e in json.load(f)["signals"]}
        self.script("nightdrive", 'echo "$*" >>"%s"; exit 3' % self.did)
        for topic, action in (("restart.held", "restart"), ("shutdown.held", "shutdown")):
            run = entries[topic]["notify"]["actions"][0]["run"]
            self.assertEqual(subprocess.run(run, env=self.env, timeout=30).returncode, 0)
            with open(self.did) as f:
                self.assertEqual(f.read().splitlines()[-1], f"power {action} --by button --anyway")

    def test_anyway_once_the_lock_is_gone(self):
        self.assertEqual(self.end("reboot", "--anyway"), (0, ["sound shutdown", "systemctl reboot"], []))

    def test_no_answer_from_logind_goes(self):
        self.script("busctl", "exit 1")
        self.assertEqual(self.end("poweroff"), (0, ["sound shutdown", "systemctl poweroff"], []))

    def test_which_locks_refuse(self):
        m = load()
        weak = ["shutdown", "Editor", "Unsaved work.", "block-weak", 1000, 7]
        self.assertEqual(m.refusing([DELAY, OURS, weak], 1000), [])
        self.assertEqual(m.refusing([DELAY, OURS, weak], 1001), [("Editor", "Unsaved work.")])
        self.assertEqual(m.words([("Editor", "Unsaved work."), ("Editor", "Unsaved work.")]),
                         "Editor keeps it on: Unsaved work.")


if __name__ == "__main__":
    unittest.main()
