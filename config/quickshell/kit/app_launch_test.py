#!/usr/bin/env python3
"""The kit's app.sh starts an app once, however many launches come at once (#4774): run with `.github/ci/check.py
--test config/quickshell/kit/app_launch_test.py`. Two launches at the same moment each found no app running and
started a copy each; one a fraction of a second after the first found the app but no window yet, and its focus
stopped the app still loading and started it again; and `stop` answered 0 while the app was still quitting, so a
restart could start a second copy beside it. `qs` and `hyprctl` here are stand-ins on PATH: the app they run is a
sleep that loads in LOAD seconds, so nothing reaches a desktop."""

import os
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

APP_SH = Path(__file__).resolve().parent / "app.sh"
LOAD = 0.4   # the stand-in app's time to load: as long as a real one's, the window the bug's second launch missed

# Quickshell's stand-in. State in $FAKE: run.N (a running instance, its pid), loaded.N (it answers over IPC and has its
# window), starts (a line per start). SLOW_QUIT: a kill is ignored, as by an app still saving. between: it is between
# two engine generations (a reload, its popup), answers IPC "Not ready" with exit 0 as Quickshell 0.3.2 does, and a
# `qs kill` then would segfault on its way out (#5291): it leaves crashed.
FAKE_QS = r'''#!/bin/bash
F=$FAKE
live() { for f in "$F"/run.*; do [[ -e $f ]] && kill -0 "$(cat "$f")" 2>/dev/null && echo "$f"; done; }
case $1 in
  list) for f in $(live); do echo "  Process ID: $(cat "$f")"; done ;;
  ipc)  [[ -e $F/between ]] && { echo "Not ready to accept queries yet."; exit 0; }
        [[ $2 == -p && $4 == show ]] || exit 1
        for f in $(live); do [[ -e $F/loaded.${f##*.} ]] && { echo "target $APP_IPC"; exit 0; }; done; exit 1 ;;
  kill) [[ -e $F/between ]] && : > "$F/crashed"
        for f in $(live); do kill -TERM "$(cat "$f")"; done ;;
  -p)   echo start >> "$F/starts"
        n=$$; echo $$ > "$F/run.$n"
        if [[ -n ${SLOW_QUIT:-} ]]; then trap '' TERM; else trap 'rm -f "$F/run.$n" "$F/loaded.$n"; exit 0' TERM; fi
        sleep "$LOAD"; : > "$F/loaded.$n"
        for _ in $(seq 300); do sleep 0.1; done ;;
esac
'''

# Hyprland's stand-in: a loaded instance has a window titled Test; a focus is a line in $FAKE/raised
FAKE_HYPRCTL = r'''#!/bin/bash
F=$FAKE
if [[ $1 == -j ]]; then
  echo -n '['; sep=
  for f in "$F"/loaded.*; do [[ -e $f ]] || continue
    echo -n "$sep{\"pid\": ${f##*.}, \"title\": \"Test\", \"address\": \"0x${f##*.}\"}"; sep=,; done
  echo ']'
elif [[ $1 == dispatch ]]; then echo "$2" >> "$F/raised"; fi
'''


@unittest.skipUnless(shutil.which("jq") and shutil.which("flock"), "needs jq and flock")
class Launch(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.fake = self.tmp / "state"
        self.fake.mkdir()
        (self.tmp / "run").mkdir(mode=0o700)
        for name, text in (("qs", FAKE_QS), ("hyprctl", FAKE_HYPRCTL)):
            p = self.bin / name
            p.write_text(text)
            p.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:{os.environ['PATH']}", "HOME": str(self.tmp), "FAKE": str(self.fake),
                    "LOAD": str(LOAD), "XDG_RUNTIME_DIR": str(self.tmp / "run"), "APP_IPC": "test"}

    def tearDown(self):
        for f in self.fake.glob("run.*"):
            try:
                os.kill(int(f.read_text()), signal.SIGKILL)
            except (ValueError, ProcessLookupError):
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def sh(self, script, **env):
        """Bash with the kit sourced, as an app's command has it"""
        head = f'QS_DIR={self.tmp}/app; APP_TITLE=Test; APP_IPC=test; source "{APP_SH}"\n'
        return subprocess.run(["bash", "-c", head + script], env={**self.env, **env}, capture_output=True,
                              text=True, timeout=30)

    def starts(self):
        f = self.fake / "starts"
        return len(f.read_text().splitlines()) if f.exists() else 0

    def live(self):
        n = 0
        for f in self.fake.glob("run.*"):
            try:
                os.kill(int(f.read_text()), 0)
                n += 1
            except (ValueError, ProcessLookupError):
                pass
        return n

    def test_launches_at_once_start_one(self):
        r = self.sh("open_window & open_window & open_ready & open_ipc ping & wait")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.starts(), 1)
        self.assertEqual(self.live(), 1)

    def test_launch_while_loading_waits_for_it(self):
        # The second comes while the first is loading: it finds the app but no window, and must not restart it
        r = self.sh("open_window & sleep 0.15; open_window; wait")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.starts(), 1)
        self.assertEqual(self.live(), 1)
        self.assertTrue((self.fake / "raised").exists(), "the second launch brings the window forward")

    def test_lock_isnt_left_with_the_app(self):
        # Quickshell started under the lock mustn't inherit it, or every later launch would wait out the timeout
        self.assertEqual(self.sh("open_window").returncode, 0)
        lock = self.tmp / "run/nightdrive/app-test.lock"
        r = subprocess.run(["flock", "-n", str(lock), "true"])
        self.assertEqual(r.returncode, 0, "the running app holds the launch lock")
        t = time.monotonic()
        self.assertEqual(self.sh("open_window").returncode, 0)
        self.assertLess(time.monotonic() - t, 5)
        self.assertEqual(self.starts(), 1)

    def test_stop_waits_and_says_when_it_couldnt(self):
        self.assertEqual(self.sh("open_window").returncode, 0)
        r = self.sh("stop; echo $?")
        self.assertEqual(r.stdout.strip(), "0")
        self.assertEqual(self.live(), 0)

        self.assertEqual(self.sh("open_window", SLOW_QUIT="1").returncode, 0)
        r = self.sh("stop; echo $?")
        self.assertEqual(r.stdout.strip(), "1", "stop answers 1 while the app still runs")
        r = self.sh("app_command restart")
        self.assertEqual(r.returncode, 1)
        self.assertIn("still quitting", r.stderr)
        self.assertEqual(self.starts(), 2, "restart doesn't start a second copy beside the one quitting")
        self.assertEqual(self.live(), 1)

    def test_stop_waits_out_a_reload(self):
        # A failed reload's popup, 5.5 s and some: stop waits for one generation again before it asks the app to go. The old stop
        # took the "Not ready" answer to `leave quit` for a yes, waited 4 s and sent `qs kill` into the popup
        self.assertEqual(self.sh("open_window").returncode, 0)
        (self.fake / "between").touch()
        settles = threading.Timer(7, (self.fake / "between").unlink)
        settles.start()
        self.addCleanup(settles.cancel)
        r = self.sh("stop; echo $?")
        self.assertEqual(r.stdout.strip(), "0", r.stderr)
        self.assertEqual(self.live(), 0)
        self.assertFalse((self.fake / "crashed").exists(), "qs kill came between two generations")

    def test_stop_ends_one_that_never_settles_without_qs_kill(self):
        # A failed reload's popup held under the pointer: after APP_SETTLE, SIGTERM, which tears nothing down
        self.assertEqual(self.sh("open_window").returncode, 0)
        (self.fake / "between").touch()
        t = time.monotonic()
        r = self.sh("stop; echo $?", APP_SETTLE="1")
        self.assertEqual(r.stdout.strip(), "0", r.stderr)
        self.assertLess(time.monotonic() - t, 5, "it waits for one settle, not two")
        self.assertEqual(self.live(), 0)
        self.assertFalse((self.fake / "crashed").exists(), "qs kill came between two generations")


if __name__ == "__main__":
    unittest.main()
