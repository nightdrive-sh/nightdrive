"""Tests for hypr/scripts/idle: the times written into hypridle's config, and the supervisor that keeps hypridle (the
only lock handler) running (#4743).

Everything runs in a throwaway HOME whose ~/.config/hypr has the real template and script, against fakes on PATH:
hypridle writes down its config's times and stays (until killed, or exits at once with $FAKE/crash), hyprctl answers
`version` (unless $FAKE/no-hyprland) and writes down the rest (an eval with $FAKE/eval-runs runs `idle start`, as daemons.lua's NightdriveDaemon does),
pkill, busctl and logger write down their calls. The supervisor runs with short delays (RESTART_DELAY and the others
set through a small wrapper).
"""
import importlib.machinery
import importlib.util
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "idle")
TEMPLATE = os.path.join(HERE, "..", "hypridle.conf")

FAKES = {
    "hypridle": r"""#!/bin/bash
echo "$$ $(grep -oE 'timeout = [0-9]+' "$2" | cut -d' ' -f3 | paste -sd' ')" >> "$FAKE/hypridle"
[ -e "$FAKE/crash" ] && exit 3
exec /usr/bin/sleep 300
""",
    "hyprctl": r"""#!/bin/bash
[ "$1" = version ] && { [ -e "$FAKE/no-hyprland" ] && exit 1; exit 0; }
echo "$*" >> "$FAKE/hyprctl"
if [ "$*" = 'eval NightdriveDaemon("idle")' ] && [ -e "$FAKE/eval-runs" ]; then
  setsid -f "$HOME/.config/hypr/scripts/idle" start >/dev/null 2>&1
fi
exit 0
""",
    "pkill": '#!/bin/sh\necho "$*" >> "$FAKE/pkill"\nexit 1\n',
    "busctl": '#!/bin/sh\necho "$*" >> "$FAKE/busctl"\n',
    "logger": '#!/bin/sh\nshift 2\necho "$*" >> "$FAKE/log"\n',
}

# The script with short delays: python3 WRAPPER ARGS…
WRAPPER = r"""
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("idle", sys.argv[1])
spec = importlib.util.spec_from_loader("idle", loader)
idle = importlib.util.module_from_spec(spec)
loader.exec_module(idle)
idle.RESTART_DELAY, idle.BACKOFF, idle.CRASH_LIMIT, idle.START_WAIT = 0.05, 2, 4, 1.5
idle.main(sys.argv[2:])
"""


def load_idle(home):
    """The script as a module (its paths under HOME)"""
    old = os.environ.get("HOME")
    os.environ["HOME"] = home
    try:
        loader = importlib.machinery.SourceFileLoader("idle_script", SCRIPT)
        spec = importlib.util.spec_from_loader("idle_script", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod
    finally:
        if old is not None: os.environ["HOME"] = old


def listeners(text):
    """{on-timeout command: timeout} of each listener"""
    out = {}
    for block in re.findall(r"listener\s*\{(.*?)\n\}", text, re.S):
        cmd = re.search(r"on-timeout\s*=\s*(.*)", block).group(1).strip()
        out[cmd] = int(re.search(r"timeout\s*=\s*(\d+)", block).group(1))
    return out


LOCK = "loginctl lock-session"
SAVER = "~/.config/screensaver/start"
OFF = "hyprctl dispatch 'hl.dsp.dpms({action = \"off\"})'"


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.idle = load_idle(tempfile.gettempdir())
        with open(TEMPLATE) as f:
            self.template = f.read()

    def render(self, saver, off):
        return listeners(self.idle.render(self.template, {"saver": saver, "off": off, "style": "random"}))

    def test_the_defaults_are_the_templates(self):
        self.assertEqual(self.render(10, 30), listeners(self.template))

    def test_the_lock_follows_screen_off(self):
        # Screen off after 5 min locked only at 30: the screen went dark at 5:30, any key showed the desktop (#4743)
        got = self.render(10, 5)
        self.assertEqual(got[LOCK], 300)
        self.assertEqual(got[OFF], 330)
        self.assertEqual(got[SAVER], 600)

    def test_never_off_keeps_the_lock_at_30(self):
        got = self.render(10, 0)
        self.assertNotIn(OFF, got)
        self.assertEqual(got[LOCK], 1800)

    def test_never_saver_leaves_it_out_and_the_rest(self):
        got = self.render(0, 45)
        self.assertNotIn(SAVER, got)
        self.assertEqual((got[LOCK], got[OFF]), (2700, 2730))
        self.assertEqual(got["~/.config/hypr/scripts/brightness screen dim 10"], 300)   # not a setting's: as it is

    def test_the_sleep_lock_isnt_touched(self):
        self.assertIn("loginctl lock-session\n", self.idle.render(self.template, {"saver": 0, "off": 0, "style": "random"})
                      .split("before_sleep_cmd", 1)[1])


class SupervisorTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.fake = os.path.join(self.dir, "fake")
        self.run_dir = os.path.join(self.dir, "run")
        self.home = os.path.join(self.dir, "home")
        bindir = os.path.join(self.dir, "bin")
        scripts = os.path.join(self.home, ".config", "hypr", "scripts")
        for d in (self.fake, self.run_dir, bindir, scripts):
            os.makedirs(d)
        os.symlink(os.path.abspath(TEMPLATE), os.path.join(self.home, ".config", "hypr", "hypridle.conf"))
        # `idle start` as Hyprland runs it (a restart's dispatch), with the short delays
        with open(os.path.join(self.dir, "wrapper.py"), "w") as f:
            f.write(WRAPPER)
        with open(os.path.join(scripts, "idle"), "w") as f:
            f.write(f'#!/bin/sh\nexec {sys.executable} -I {self.dir}/wrapper.py {SCRIPT} "$@"\n')
        os.chmod(os.path.join(scripts, "idle"), 0o755)
        for name, body in FAKES.items():
            path = os.path.join(bindir, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        bus = os.path.join(self.dir, "system_bus_socket")   # only that it exists: hypridle is a fake
        open(bus, "w").close()
        self.env = {"PATH": bindir + ":/usr/bin:/bin", "FAKE": self.fake, "XDG_RUNTIME_DIR": self.run_dir,
                    "HOME": self.home, "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=" + bus}
        self.addCleanup(self.stop_all)

    def idle(self, *args, **kw):
        return subprocess.run([os.path.join(self.home, ".config", "hypr", "scripts", "idle"), *args], env=self.env,
                              capture_output=True, text=True, timeout=30, **kw)

    def start(self):
        p = subprocess.Popen([os.path.join(self.home, ".config", "hypr", "scripts", "idle"), "start"], env=self.env)
        self.procs = getattr(self, "procs", []) + [p]
        self.wait_for(lambda: len(self.hypridles()) >= 1)
        return p

    def stop_all(self):
        pid = self.supervisor()
        if pid:
            try: os.kill(pid, signal.SIGTERM)
            except ProcessLookupError: pass
        for p in getattr(self, "procs", []):
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired: p.kill(); p.wait()
        for pid, _ in self.hypridles():
            try: os.kill(int(pid), signal.SIGKILL)
            except ProcessLookupError: pass

    def supervisor(self):
        try:
            with open(os.path.join(self.run_dir, "nightdrive-idle.lock")) as f:
                text = f.read().strip()
        except FileNotFoundError:
            return None
        return int(text) if text.isdigit() and alive(int(text)) else None

    def read(self, name):
        try:
            with open(os.path.join(self.fake, name)) as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def hypridles(self):
        """(pid, timeouts) of each hypridle started, in order"""
        return [tuple(line.split(" ", 1)) for line in self.read("hypridle").splitlines()]

    def wait_for(self, cond, secs=10):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            if cond(): return
            time.sleep(0.05)
        self.fail("timed out")

    def test_a_killed_hypridle_starts_again(self):
        # kill -9: every lock request did nothing until the next login (#4743)
        self.start()
        first = int(self.hypridles()[0][0])
        os.kill(first, signal.SIGKILL)
        self.wait_for(lambda: len(self.hypridles()) == 2)
        self.assertTrue(alive(int(self.hypridles()[1][0])))
        self.assertIn("hypridle exited (-9), starting it again", self.read("log"))

    def test_one_supervisor(self):
        self.start()
        second = self.idle("start")
        self.assertEqual(second.returncode, 0)
        time.sleep(0.3)
        self.assertEqual(len(self.hypridles()), 1)

    def test_it_stops_an_unsupervised_hypridle_in_this_session_only(self):
        self.start()
        self.assertRegex(self.read("pkill"), r"^--ns \d+ --nslist pid -u \d+ -x hypridle$")

    def test_a_crash_loop_tells_and_goes_on_trying(self):
        open(os.path.join(self.fake, "crash"), "w").close()
        self.start()
        self.wait_for(lambda: "keeps exiting" in self.read("hyprctl"))
        self.assertEqual(self.read("hyprctl").count("notify"), 1)
        n = len(self.hypridles())
        os.remove(os.path.join(self.fake, "crash"))
        self.wait_for(lambda: len(self.hypridles()) > n)   # after BACKOFF, and it stays
        self.assertTrue(alive(int(self.hypridles()[-1][0])))
        self.assertIn("starting it again in 2 s", self.read("log"))

    def test_a_stop_doesnt_wait_out_the_backoff(self):
        open(os.path.join(self.fake, "crash"), "w").close()
        p = self.start()
        self.wait_for(lambda: "keeps exiting" in self.read("hyprctl"))
        os.kill(self.supervisor(), signal.SIGTERM)
        self.assertEqual(p.wait(timeout=1), 143)   # BACKOFF is 2 s here, 30 on the desktop

    def test_without_a_system_bus_it_doesnt_start(self):
        # The sandbox: hypridle exits at once there, and a crash loop's notice would show in its pictures
        self.env["DBUS_SYSTEM_BUS_ADDRESS"] = "unix:path=" + os.path.join(self.dir, "none")
        r = self.idle("start")
        self.assertEqual(r.returncode, 0)   # not a failure, which systemd would start again (scripts/daemon)
        self.assertEqual(self.hypridles(), [])
        self.assertIn("no system bus", self.read("log"))

    def test_the_session_ending_stops_it(self):
        p = self.start()
        open(os.path.join(self.fake, "no-hyprland"), "w").close()
        os.kill(int(self.hypridles()[0][0]), signal.SIGTERM)
        self.assertEqual(p.wait(timeout=5), 1)   # systemd tells a session that ended from a Hyprland slow to answer
        self.assertEqual(len(self.hypridles()), 1)

    def test_a_new_time_restarts_it_with_the_lock_at_that_time(self):
        self.start()
        self.assertEqual(self.hypridles()[0][1], "60 300 600 1800 1830")
        r = self.idle("off", "5")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.wait_for(lambda: len(self.hypridles()) == 2)
        self.assertEqual(self.hypridles()[1][1], "60 300 600 300 330")
        self.assertFalse(alive(int(self.hypridles()[0][0])))
        self.assertNotIn("exited", self.read("log"))   # a restart asked for isn't a crash

    def test_restart_without_a_supervisor_starts_one_through_hyprland(self):
        # A session from before the supervisor: its plain hypridle stays until the new one runs (it stops it then)
        open(os.path.join(self.fake, "eval-runs"), "w").close()
        r = self.idle("restart")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('eval NightdriveDaemon("idle")', self.read("hyprctl"))
        self.assertTrue(self.supervisor())
        self.wait_for(lambda: self.read("pkill") != "")

    def test_restart_says_so_when_none_starts(self):
        # The eval failed: nothing was killed, and update lists it
        r = self.idle("restart")
        self.assertEqual(r.returncode, 1)
        self.assertIn("didn't start", r.stderr)
        self.assertEqual(self.read("pkill"), "")


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


if __name__ == "__main__":
    unittest.main()
