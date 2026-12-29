#!/usr/bin/env python3
"""bin/keep-awake's holds (#4570), with stand-ins for systemd and the bar: `.github/ci/check.py --test plugins/keep-awake/keep_awake_test.py`."""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
COMMAND = os.path.join(HERE, "bin", "keep-awake")
EMIT = os.path.join(HERE, "..", "..", "config", "topbar", "scripts", "emit")
# A unit is a file in units/ with its command; it runs only when a test runs it
SYSTEMCTL = """#!/bin/bash
[[ $1 == --user ]] && shift
[[ $1 == -q ]] && shift
verb=$1; shift
for u; do
  case $verb in
    is-active) [[ -e $FAKE/units/$u ]] || exit 3 ;;
    stop) rm -f "$FAKE/units/$u" ;;
  esac
done
"""
SYSTEMD_RUN = """#!/bin/bash
[[ -e $FAKE/refuse ]] && exit 1
for a; do case $a in --unit=*) unit=${a#--unit=} ;; --on-calendar=*) kind=.timer; echo "${a#*=}" > "$FAKE/calendar" ;; esac; done
[[ $unit == *.service ]] || unit+=${kind:-.service}
while [[ $1 != -- ]]; do shift; done
shift
printf '%s\\n' "$@" > "$FAKE/units/$unit"
echo "$unit" >> "$FAKE/started"
"""
SIGNALS = """#!/bin/bash
printf '%s\\n' "$*" >> "$FAKE/signals"
"""
# The lease's: the first ends at once, with the hold asked again meanwhile for 2 s more
SLEEP = """#!/bin/bash
echo "$1" >> "$FAKE/slept"
[[ -e $FAKE/until ]] && exec %(sleep)s "$1"
echo $(( $(date +%%s) + 2 )) > "$FAKE/until"
{ cat "$FAKE/until"; echo "Forge prints Hook"; } > "$FAKE/again" && mv "$FAKE/again" "%(file)s"
"""
UNIT = "nightdrive-keep-awake-hold-forge.service"


@unittest.skipUnless(shutil.which("jq"), "needs jq")
class Holds(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        for d in ("bin", "units", "run", "home/.config/hypr/scripts", "home/.config/topbar/scripts"):
            os.makedirs(self.path(d))
        for name, text in (("bin/systemctl", SYSTEMCTL), ("bin/systemd-run", SYSTEMD_RUN), ("bin/qs", "#!/bin/sh\n"),
                           ("home/.config/hypr/scripts/signals", SIGNALS)):
            with open(self.path(name), "w") as f:
                f.write(text)
            os.chmod(self.path(name), 0o755)
        shutil.copy(EMIT, self.path("home/.config/topbar/scripts/emit"))
        self.env = {"HOME": self.path("home"), "XDG_RUNTIME_DIR": self.path("run"), "FAKE": self.dir,
                    "PATH": self.path("bin") + ":" + os.environ["PATH"]}

    def path(self, name):
        return os.path.join(self.dir, name)

    def run_(self, *args, code=0):
        r = subprocess.run([COMMAND, *args], env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(r.returncode, code, r.stderr)
        return r.stdout

    def status(self):
        s = json.loads(self.run_("status"))
        return s["on"], [h["why"] for h in s["holds"]]

    def lines(self, name):
        try:
            with open(self.path(name)) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def cup(self):
        r = subprocess.run(["./status"], cwd=HERE, env=self.env, capture_output=True, text=True, check=True)
        return json.loads(r.stdout)["class"]

    def test_held_and_released(self):
        self.assertEqual((self.status(), self.cup()), ((False, []), "off"))
        why = 'Forge prints "Hook" 50% := $HOME'
        self.run_("hold", "forge", why)
        self.assertEqual((self.status(), self.cup()), ((False, [why]), "active"))
        unit = self.lines("units/" + UNIT)
        self.assertIn("--what=sleep:handle-lid-switch", unit)       # not idle: the screen turns off and locks
        self.assertIn("--why=" + why, unit)
        self.assertEqual(unit[-2:], ["lease", "forge"])
        self.assertIn("held:=" + json.dumps(why), self.lines("signals")[-1])
        self.run_("release", "forge")
        self.assertEqual((self.status(), self.cup()), ((False, []), "off"))
        self.assertIn('held:=""', self.lines("signals")[-1])
        told = len(self.lines("signals"))
        self.run_("release", "forge")                               # nothing to let go of, nothing told
        self.assertEqual(len(self.lines("signals")), told)

    def test_the_users_own_is_apart(self):
        self.run_("on")
        self.run_("hold", "forge", "Forge prints Hook")
        self.assertEqual(self.status(), (True, ["Forge prints Hook"]))
        self.run_("off")
        self.assertEqual(self.status(), (False, ["Forge prints Hook"]))
        self.run_("toggle")
        self.run_("release", "forge")
        self.assertEqual(self.status(), (True, []))

    def test_asked_again(self):
        self.run_("hold", "forge", "Forge prints Hook", "1")
        first = json.loads(self.run_("status"))["holds"][0]["until"]
        self.run_("hold", "forge", "Forge prints Hook")
        self.assertGreater(json.loads(self.run_("status"))["holds"][0]["until"], first + 600)
        self.assertEqual((self.lines("started"), len(self.lines("signals"))), ([UNIT], 1))      # the same inhibitor
        self.run_("hold", "forge", "Forge prints Cube")
        self.assertEqual((self.status()[1], len(self.lines("started"))), (["Forge prints Cube"], 2))
        os.unlink(self.path("units/" + UNIT))                       # killed: it holds nothing, and is begun again
        self.assertEqual(self.status()[1], [])
        self.run_("hold", "forge", "Forge prints Cube")
        self.assertEqual((self.status()[1], len(self.lines("started"))), (["Forge prints Cube"], 3))

    def test_the_lease_ends_by_itself(self):
        """Asked again while it waits, it goes on to the new time. The asking is done by its own first sleep, whole at once
        as hold does it: written from here beside it, the lease could read the file still empty and end (CI, #6214)."""
        self.run_("hold", "forge", "Forge prints Hook")
        path = self.path("run/nightdrive/keep-awake.d/forge")
        with open(self.path("bin/sleep"), "w") as f:
            f.write(SLEEP % {"file": path, "sleep": shutil.which("sleep")})
        os.chmod(self.path("bin/sleep"), 0o755)
        subprocess.run([COMMAND, "lease", "forge"], env=self.env, check=True, timeout=60)
        self.assertGreaterEqual(int(time.time()), int(self.lines("until")[0]))
        self.assertGreater(len(self.lines("slept")), 1)
        self.assertFalse(os.path.exists(path))
        self.assertIn('held:=""', self.lines("signals")[-1])

    def test_minutes_with_a_leading_zero(self):
        self.run_("on", "08")                                       # bash took it for octal
        s = json.loads(self.run_("status"))
        self.assertEqual((s["on"], s["minutes"]), (True, 8))
        self.assertAlmostEqual(s["until"], time.time() + 480, delta=10)

    def test_the_end_is_given_in_utc(self):
        # A local time without its zone would move with a change of time zone
        self.env["TZ"] = "Europe/Helsinki"
        self.run_("restore", "true", "1900000000", "30")
        self.assertEqual(self.lines("calendar"), ["2030-03-17 17:46:40 UTC"])
        self.assertIn("nightdrive-keep-awake-end.timer", self.lines("started"))

    def test_plugins_off_stops_its_units(self):
        with open(os.path.join(HERE, "plugin.conf")) as f:
            units = next(l for l in f if l.startswith("units=")).split("=", 1)[1].split()
        self.run_("on", "30")
        self.assertEqual(sorted(self.lines("started")), sorted(units))

    def test_refused(self):
        self.run_("hold", "../forge", "why", code=2)
        self.run_("hold", "forge", "", code=2)
        self.run_("hold", "forge", "why", "soon", code=2)
        with open(self.path("refuse"), "w"):
            pass
        self.run_("hold", "forge", "why", code=1)
        self.assertEqual(self.status(), (False, []))


if __name__ == "__main__":
    unittest.main()
