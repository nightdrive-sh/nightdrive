"""Tests for hypr/scripts/brightness: the perceptual curve between the percent shown and the device value.

The script runs against a fake brightnessctl (a state file: name, class, value, max), a fake sysfs for the panel's
scale and a fake hyprctl (the outputs and their DPMS in a JSON file; absent, Hyprland isn't running), so nothing touches
the real backlight or screens.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brightness")

# brightnessctl's -m line is name,class,value,percent%,max; `set N` writes a raw value, -s saves the old one first
FAKE_BRIGHTNESSCTL = r"""#!/bin/bash
read -r name class cur max < "$FAKE_STATE"
save=0 cmd="" val=""
while (( $# )); do
  case $1 in
    -c|-d) shift ;;
    -s) save=1 ;;
    -m) cmd=get ;;
    set) cmd=set; val=$2; shift ;;
  esac
  shift
done
if [[ $cmd == set ]]; then
  (( save )) && echo "$cur" > "$FAKE_STATE.saved"
  # Whole or not at all: a fade's step writes while a key's run reads it, and a read between the truncation and the
  # write found no value, so that run said there was no screen brightness and exited 1 (CI, #5632)
  echo "$name $class $val $max" > "$FAKE_STATE.$$" && mv -f "$FAKE_STATE.$$" "$FAKE_STATE"
  echo "$val" >> "$FAKE_STATE.log"
else
  echo "$name,$class,$cur,$(( cur * 100 / max ))%,$max"
fi
"""

# hyprctl: `monitors -j` from $FAKE_STATE.monitors (no file: Hyprland isn't running), `dispatch` of hl.dsp.dpms turns
# the named output (with none, as Hyprland does, every output) off or on, `eval` is logged
FAKE_HYPRCTL = r"""#!/usr/bin/python3 -I
import json, os, re, sys
path = os.environ["FAKE_STATE"] + ".monitors"
if not os.path.exists(path):
    sys.exit("Couldn't connect to the Hyprland socket")
mons = json.load(open(path))
cmd = sys.argv[1]
if cmd == "monitors":
    print(json.dumps(mons))
elif cmd == "dispatch":
    m = re.fullmatch(r'hl\.dsp\.dpms\(\{action = "(on|off)"(?:, monitor = "([^"]*)")?\}\)', sys.argv[2])
    for mon in mons:
        if m.group(2) in (None, mon["name"]):
            mon["dpmsStatus"] = m.group(1) == "on"
    json.dump(mons, open(path, "w"))
    print("ok")
elif cmd == "eval":
    with open(path + ".eval", "a") as f:
        f.write(sys.argv[2] + "\n")
    print("ok")
"""


@unittest.skipUnless(shutil.which("awk") and shutil.which("jq"), "needs awk and jq")
class BrightnessTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        bindir = os.path.join(self.dir, "bin")
        os.mkdir(bindir)
        for name, body in (("brightnessctl", FAKE_BRIGHTNESSCTL), ("qs", "#!/bin/sh\necho \"$*\" >> \"$FAKE_STATE.osd\"\n"),
                           ("hyprctl", FAKE_HYPRCTL)):
            path = os.path.join(bindir, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        self.state = os.path.join(self.dir, "state")
        self.sysfs = os.path.join(self.dir, "sysfs")
        self.env = dict(os.environ, PATH=bindir + ":" + os.environ.get("PATH", "/usr/bin:/bin"),
                        FAKE_STATE=self.state, BRIGHTNESS_SYSFS=self.sysfs, XDG_RUNTIME_DIR=self.dir)
        self.panel(400, 500, "linear")

    def panel(self, cur, maximum, scale, name="apple-panel-bl"):
        with open(self.state, "w") as f:
            f.write(f"{name} backlight {cur} {maximum}\n")
        os.makedirs(os.path.join(self.sysfs, name), exist_ok=True)
        with open(os.path.join(self.sysfs, name, "scale"), "w") as f:
            f.write(scale + "\n")

    def outputs(self, **dpms):
        """Hyprland running with these outputs: name=dpms on."""
        with open(self.state + ".monitors", "w") as f:
            json.dump([{"name": n.replace("_", "-"), "dpmsStatus": on} for n, on in dpms.items()], f)

    def dpms(self):
        with open(self.state + ".monitors") as f:
            return {m["name"]: m["dpmsStatus"] for m in json.load(f)}

    def evals(self):
        try:
            with open(self.state + ".monitors.eval") as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def raw(self):
        with open(self.state) as f:
            return int(f.read().split()[2])

    def run_(self, *args, dev="screen"):
        r = subprocess.run([SCRIPT, dev, *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, f"brightness {dev} {' '.join(args)}: {r.stderr.strip()}")
        return json.loads(r.stdout)["brightness"]

    def test_linear_panel_reads_through_the_curve(self):
        # 400 of 500 is 80 % of the light, which the eye sees as about 89 %
        self.assertEqual(self.run_(), 89)

    def test_setting_maps_percent_to_square(self):
        self.assertEqual(self.run_("50"), 50)
        self.assertEqual(self.raw(), 125)   # 500 * 0.5^2
        self.run_("100")
        self.assertEqual(self.raw(), 500)

    def test_read_back_is_what_was_set_where_the_panel_can_tell(self):
        for p in range(20, 101):
            self.assertEqual(self.run_(str(p)), p, p)

    def test_setting_what_was_read_keeps_the_value(self):
        # An undo sets the percent read before: it must land on the same device value, low end included
        for p in range(1, 101):
            self.run_(str(p))
            before = self.raw()
            self.run_(str(self.run_()))
            self.assertEqual(self.raw(), before, p)

    def test_zero_without_hyprland_writes_the_panels_zero(self):
        self.assertEqual(self.run_("0"), 0)
        self.assertEqual(self.raw(), 0)

    def test_zero_turns_the_built_in_output_off_at_the_lowest_value(self):
        self.outputs(eDP_1=True, DP_1=True, HEADLESS_AGENT_X100=True)
        self.assertEqual(self.run_("0"), 0)
        self.assertEqual(self.dpms(), {"eDP-1": False, "DP-1": True, "HEADLESS-AGENT-X100": True})
        self.assertEqual(self.raw(), 1)   # lit when anything turns the output on again
        self.assertEqual(self.run_(), 0)   # and it reads as 0 while dark
        # Another screen is in use: typing there mustn't light the panel
        self.assertIn("key_press_enables_dpms = false", self.evals()[-1])

    def test_the_only_screen_wakes_on_any_key(self):
        self.outputs(eDP_1=True, HEADLESS_AGENT_X100=True)   # testwin's screen is out of sight
        self.run_("0")
        self.assertIn("key_press_enables_dpms = true, mouse_move_enables_dpms = true", self.evals()[-1])

    def test_the_key_wake_outlasts_a_reload(self):
        # A reload (the lid, a screen plugged) put the runtime setting back to off: appearance.lua reads this flag (#4743)
        flag = os.path.join(self.dir, "nightdrive-dark-wake")
        self.outputs(eDP_1=True)
        self.run_("0")
        self.assertTrue(os.path.exists(flag))
        self.run_("up", "--quiet")
        self.assertFalse(os.path.exists(flag))
        self.outputs(eDP_1=True, DP_1=True)
        self.run_("0")
        self.assertFalse(os.path.exists(flag))   # another screen in use: no key wake

    def test_every_way_back_lights_it(self):
        for back in (("up", "--quiet"), ("40",), ("1",)):
            self.outputs(eDP_1=True)
            self.run_("0")
            got = self.run_(*back)
            self.assertTrue(self.dpms()["eDP-1"], back)
            self.assertGreater(got, 0, back)
            self.assertIn("key_press_enables_dpms = false", self.evals()[-1], back)
        self.assertEqual(self.raw(), 1)   # 1 %: the lowest lit value

    def test_up_from_dark_is_the_lowest_lit_step(self):
        self.outputs(eDP_1=True)
        self.run_("0")
        self.assertEqual(self.run_("up", "--quiet"), 4)   # device value 1 of 500, the step that went dark
        self.assertEqual(self.raw(), 1)

    def test_keys_go_dark_below_the_lowest_lit_step(self):
        self.outputs(eDP_1=True)
        self.panel(500, 500, "linear")
        while self.dpms()["eDP-1"]:
            self.run_("down", "--quiet")
        self.assertEqual(self.raw(), 1)
        self.assertEqual(self.run_("down", "--quiet"), 0)   # stays dark
        self.assertFalse(self.dpms()["eDP-1"])

    def test_off_by_idle_isnt_dark(self):
        # hypridle turned every screen off at 60 %: a read says 60, and up steps on from there
        self.outputs(eDP_1=False)
        self.panel(180, 500, "linear")
        self.assertEqual(self.run_(), 60)
        self.assertEqual(self.run_("up", "--quiet"), 65)

    def test_a_key_woke_it(self):
        # Hyprland lit the panel again on a key: it reads as its lowest lit value and steps on from there
        self.outputs(eDP_1=True)
        self.run_("0")
        self.outputs(eDP_1=True)
        self.assertEqual(self.run_(), 4)
        self.run_("up", "--quiet")
        self.assertIn("key_press_enables_dpms = false", self.evals()[-1])   # the key wake ends with the next setting
        self.run_("4")
        self.assertEqual(self.run_("down", "--quiet"), 0)
        self.assertFalse(self.dpms()["eDP-1"])

    def test_every_step_changes_the_device_value(self):
        self.panel(500, 500, "linear")
        seen = [self.raw()]
        while self.raw() > 0:
            self.run_("down", "--quiet")
            self.assertLess(self.raw(), seen[-1])
            seen.append(self.raw())
        # 5 % steps at the top, bigger ones only where percents share a device value
        self.assertEqual(self.run_(), 0)
        self.assertGreater(len(seen), 15)
        while self.raw() < 500:
            before = self.raw()
            self.run_("up", "--quiet")
            self.assertGreater(self.raw(), before)

    def test_up_from_top_and_down_from_zero_stay(self):
        self.panel(500, 500, "linear")
        self.assertEqual(self.run_("up", "--quiet"), 100)
        self.panel(0, 500, "linear")
        self.assertEqual(self.run_("down", "--quiet"), 0)

    def test_quiet_shows_no_toast_and_keys_do(self):
        self.run_("up", "--quiet")
        self.assertFalse(os.path.exists(self.state + ".osd"))
        self.run_("up")
        with open(self.state + ".osd") as f:
            self.assertEqual(f.read().split(), ["ipc", "call", "osd", "brightness"])

    def test_non_linear_panel_stays_straight(self):
        self.panel(400, 500, "non-linear", name="intel_backlight")
        self.assertEqual(self.run_(), 80)
        self.run_("50")
        self.assertEqual(self.raw(), 250)

    def test_keyboard_stays_straight_in_tens(self):
        self.panel(100, 255, "linear", name="kbd_backlight")
        self.assertEqual(self.run_(dev="kbd"), 39)
        self.assertEqual(self.run_("up", "--quiet", dev="kbd"), 40)
        self.assertEqual(self.run_("down", "--quiet", dev="kbd"), 30)

    def dim(self, pct="10", fade_ms=None):
        env = dict(self.env, BRIGHTNESS_DIM_FADE_MS=str(fade_ms)) if fade_ms is not None else self.env
        out = subprocess.run([SCRIPT, "screen", "dim", pct], env=env, capture_output=True, text=True, check=True).stdout
        return json.loads(out)["brightness"]

    def fading(self):
        return os.path.exists(os.path.join(self.dir, "nightdrive-dim.fade"))

    def wait_fade(self, limit=5):
        end = time.monotonic() + limit
        while self.fading() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertFalse(self.fading(), "the fade didn't end")

    def sets(self):
        try:
            with open(self.state + ".log") as f:
                return [int(v) for v in f.read().split()]
        except FileNotFoundError:
            return []

    def test_dim_fades_on_the_eyes_curve(self):
        # 400 of 500 (89 %) to 10 % (5): the command returns at once, the steps come over the fade's time
        start = time.monotonic()
        self.assertEqual(self.dim(fade_ms=300), 10)
        self.assertLess(time.monotonic() - start, 0.25)
        self.wait_fade()
        got = self.sets()
        self.assertEqual(got[-1], 5)
        self.assertEqual(got, sorted(got, reverse=True))
        self.assertEqual(len(got), len(set(got)))   # no value written twice
        self.assertGreaterEqual(len(got), 25)       # smooth, not a few stairs
        # Even steps of the percent: the first step drops more device value than the last
        self.assertGreater(400 - got[0], got[-2] - got[-1])

    def test_undim_during_the_fade_restores_at_once_and_for_good(self):
        self.dim(fade_ms=3000)
        time.sleep(0.4)
        self.assertLess(self.raw(), 400)   # under way
        self.assertTrue(self.fading())
        start = time.monotonic()
        self.assertEqual(self.run_("undim"), 89)
        self.assertLess(time.monotonic() - start, 0.3)
        self.assertEqual(self.raw(), 400)
        self.assertFalse(self.fading())
        time.sleep(0.3)   # no step of the fade lands after it
        self.assertEqual(self.raw(), 400)

    def test_undim_after_the_fade_restores(self):
        self.dim(fade_ms=100)
        self.wait_fade()
        self.assertEqual(self.raw(), 5)
        self.run_("undim")
        self.assertEqual(self.raw(), 400)
        self.run_("50")
        self.run_("undim")   # nothing saved any more: stays
        self.assertEqual(self.raw(), 125)

    def test_dim_only_lowers(self):
        self.panel(3, 500, "linear")
        self.dim()
        self.wait_fade()
        self.assertEqual(self.raw(), 3)
        self.assertEqual(self.sets(), [])

    def test_a_setting_stops_the_fade_and_wins(self):
        self.dim(fade_ms=3000)
        time.sleep(0.2)
        self.run_("60")
        self.assertFalse(self.fading())
        time.sleep(0.2)
        self.assertEqual(self.raw(), 180)
        self.run_("undim")   # the user's setting stays
        self.assertEqual(self.raw(), 180)

    def test_a_brightness_key_wakes_from_the_value_before_the_dim(self):
        # The key is the input that ends the idle: its step and undim run together, in either order
        for first_undim in (False, True):
            self.panel(400, 500, "linear")
            self.dim(fade_ms=3000)
            time.sleep(0.2)
            if first_undim:
                self.run_("undim")
            self.assertEqual(self.run_("up", "--quiet"), 90)   # 89 % before the dim, one step up
            self.run_("undim")
            self.assertEqual(self.run_(), 90, first_undim)
            self.assertFalse(self.fading())

    def test_the_keyboard_light_leaves_the_screens_dim_alone(self):
        self.dim(fade_ms=100)
        self.wait_fade()
        self.run_("up", "--quiet", dev="kbd")   # the same fake device: only the screen's saved value matters here
        self.panel(5, 500, "linear")
        self.run_("undim")
        self.assertEqual(self.raw(), 400)

    def test_a_dim_overtaken_by_its_resume_doesnt_fade(self):
        # The resume took the lock before the dim that hypridle started first: undim's time is after the dim began
        with open(os.path.join(self.dir, "nightdrive-dim.resumed"), "w") as f:
            f.write(str(int((time.time() + 60) * 1e6)))
        self.dim(fade_ms=100)
        time.sleep(0.3)
        self.assertEqual(self.raw(), 400)
        self.assertFalse(self.fading())

    def test_rejects_bad_percent(self):
        r = subprocess.run([SCRIPT, "screen", "150"], env=self.env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
