#!/usr/bin/env python3
"""The screenshot script on the signal bus (#3760) and what its pick takes (#5039; the geometry: screenshot_pick_test.py).

Each screenshot asks screenshot.request first and sends screenshot.taken for its picture; a rule's instead keeps it from
being taken, and with no bus it is taken all the same. On a bus of the test's own (testbus.py), with grim, slurp,
wl-copy, gdbus and xdg-user-dir as stubs: nothing touches the screen, the clipboard or the notifications.
"""
import json, os, shutil, stat, subprocess, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "screenshot")
sys.path.insert(0, os.path.join(HERE, "../../signals"))
import testbus  # noqa: E402

# grim writes a few bytes to its last argument (the picture); the others only say they ran
STUBS = {
    "grim": 'echo "grim $*" >> "$STUB_LOG"; eval "$STUB_GRIM"; printf PNG > "${@: -1}"',
    "notify-send": 'echo "notify-send $*" >> "$STUB_LOG"',
    "slurp": 'eval "${STUB_SLURP:-echo 10 10 100 100}"',   # its answer, X Y W H: a drag unless the test says
    "wl-copy": 'cat > /dev/null',
    "gdbus": 'echo "gdbus $*" >> "$STUB_LOG"',
    "pgrep": 'exit 1',
    "hyprctl": 'cat "$STUB_HYPR/$2"',
    "xdg-user-dir": 'echo "$STUB_PICTURES"',
}


# One display with one window on it, the pointer over both
HYPR = {
    "monitors": [{"id": 0, "name": "eDP-1", "x": 0, "y": 0, "width": 2000, "height": 1200, "scale": 2, "transform": 0,
                  "activeWorkspace": {"name": "1"}, "specialWorkspace": {"name": ""}}],
    "clients": [{"mapped": True, "hidden": False, "visible": True, "at": [10, 40], "size": [400, 300],
                 "workspace": {"name": "1"}, "floating": False, "monitor": 0, "pinned": False, "fullscreen": 0}],
    "cursorpos": {"x": 50, "y": 60},
}


class Screenshot(unittest.TestCase):
    def setUp(self):
        self.bus = testbus.Bus().start()
        self.tmp = tempfile.mkdtemp(prefix="shot")
        bin_dir = os.path.join(self.tmp, "bin")
        os.makedirs(bin_dir)
        for name, body in STUBS.items():
            path = os.path.join(bin_dir, name)
            with open(path, "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.tmp, "log")
        self.pictures = os.path.join(self.tmp, "Pictures")
        for what, answer in HYPR.items():
            with open(os.path.join(self.tmp, what), "w") as f:
                json.dump(answer, f)
        self.env = {**self.bus.env, "STUB_HYPR": self.tmp, "PATH": bin_dir + ":" + os.environ["PATH"], "STUB_LOG": self.log,
                    "STUB_PICTURES": self.pictures}

    def tearDown(self):
        self.bus.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def shot(self, *args, env=None):
        # stderr away: the shutter's sounds script isn't in the test's home
        subprocess.run([SCRIPT, *args], env=env or self.env, timeout=10, check=True, stderr=subprocess.DEVNULL)

    def ran(self, what):
        if not os.path.exists(self.log):
            return False
        with open(self.log) as f:
            return what in f.read().split()

    def signals(self, *names, wait=2.0):
        """The bus's recent signals of these topics, once the last of them has come (taken is sent in the background)."""
        end = time.monotonic() + wait
        while True:
            got = [m for m in self.bus.ask({"op": "recent", "n": 50})["signals"] if m["t"] in names]
            if {m["t"] for m in got} >= set(names) or time.monotonic() > end:
                return {m["t"]: m for m in got}
            time.sleep(0.02)

    def test_a_saved_screenshot_asks_then_tells(self):
        self.shot("full", "--by", "launcher")
        got = self.signals("screenshot.request", "screenshot.taken")
        self.assertEqual(got["screenshot.request"]["data"], {"mode": "screen", "saved": True, "by": "launcher"})
        taken = got["screenshot.taken"]["data"]
        self.assertEqual((taken["kind"], taken["saved"], taken["by"]), ("screen", True, "launcher"))
        self.assertTrue(taken["path"].startswith(os.path.join(self.pictures, "Screenshots")))
        self.assertTrue(os.path.exists(taken["path"]))

    def test_clipboard_only_is_not_saved(self):
        self.shot("clip", "--by", "key")
        taken = self.signals("screenshot.taken")["screenshot.taken"]["data"]
        self.assertEqual((taken["kind"], taken["saved"], taken["by"]), ("region", False, "key"))
        self.assertTrue(taken["path"].startswith(os.path.join(self.bus.root, "screenshots")))
        self.assertFalse(os.path.exists(os.path.join(self.pictures, "Screenshots")))

    def picked(self, mode, slurp):
        """What a pick that slurp answers so took: screenshot.taken's kind, grim's arguments, the notification's line."""
        self.shot(mode, env={**self.env, "STUB_SLURP": slurp})
        kind = self.signals("screenshot.taken")["screenshot.taken"]["data"]["kind"]
        with open(self.log) as f:
            lines = f.read().splitlines()
        grim = next(ln for ln in lines if ln.startswith("grim ")).rsplit(" ", 1)[0]
        note = next(ln for ln in lines if ln.startswith("gdbus ")).split("lucide:")[1].split("  [")[0]
        return kind, grim, note

    def test_a_drag_takes_the_region(self):
        self.assertEqual(self.picked("clip", "echo 20 50 200 100"),
                         ("region", "grim -g 20,50 200x100", "crop Region copied to clipboard"))

    def test_a_click_takes_the_window(self):
        self.assertEqual(self.picked("clip", "echo 10 40 400 300"),
                         ("window", "grim -g 10,40 400x300", "app-window Window copied to clipboard"))

    def test_a_right_click_takes_the_display(self):
        self.assertEqual(self.picked("clip", "kill -USR1 $$"),
                         ("screen", "grim -o eDP-1", "monitor Screen copied to clipboard"))

    def test_a_right_click_is_saved_too(self):
        self.assertEqual(self.picked("region", "kill -USR1 $$"),
                         ("screen", "grim -o eDP-1", "monitor Screen saved and copied to clipboard"))
        self.assertEqual(len(os.listdir(os.path.join(self.pictures, "Screenshots"))), 1)

    def displays(self, *more):
        with open(os.path.join(self.tmp, "monitors"), "w") as f:
            json.dump(HYPR["monitors"] + [{**HYPR["monitors"][0], **m} for m in more], f)

    def test_full_takes_every_display_but_the_test_screens(self):
        """grim on its own made one image out to testwin's screens at -40000 and crashed (#5137)."""
        self.displays({"id": 1, "name": "DP-1", "x": -200, "y": -1080, "width": 1920, "height": 1080, "scale": 1},
                      {"id": 2, "name": "HEADLESS-AGENT-X100", "x": -40000, "y": -40000})
        self.assertEqual(self.picked("fullclip", "exit 1"),
                         ("screen", "grim -g -200,-1080 1920x1680", "monitor Screen copied to clipboard"))

    def test_a_failed_capture_says_so(self):
        for mode in ("fullclip", "full", "clip"):
            for grim, why in (("kill -SEGV $$", "grim crashed (signal 11)"), ("echo no output >&2; exit 1", "no output")):
                with self.subTest(mode=mode, grim=grim):
                    r = subprocess.run([SCRIPT, mode], env={**self.env, "STUB_GRIM": grim}, timeout=10,
                                       stderr=subprocess.DEVNULL)
                    self.assertEqual(r.returncode, 1)
                    with open(self.log) as f:
                        log = f.read()
                    os.remove(self.log)
                    self.assertIn(f"notify-send -e -a Screenshot Screenshot failed {why}", log)
                    self.assertNotIn("gdbus", log)   # "copied to clipboard"
        self.assertEqual(os.listdir(os.path.join(self.pictures, "Screenshots")), [])
        self.assertNotIn("screenshot.taken", self.signals("screenshot.taken", wait=0.3))

    def test_nothing_picked_leaves_nothing(self):
        for mode in ("clip", "region", "window"):
            self.shot(mode, env={**self.env, "STUB_SLURP": "exit 1"})
        self.assertFalse(self.ran("grim"))
        self.assertFalse(os.path.exists(self.pictures))
        self.assertNotIn("screenshot.taken", self.signals("screenshot.taken", wait=0.3))

    def test_without_by_it_is_a_command(self):
        self.shot("window")
        self.assertEqual(self.signals("screenshot.request")["screenshot.request"]["data"]["by"], "command")

    def test_a_rule_instead_keeps_it_from_being_taken(self):
        self.bus.write_rules([{"id": "no", "on": "screenshot.request", "instead": True,
                               "do": [{"type": "notify", "title": "Not now"}]}])
        self.shot("full")
        self.assertIn("screenshot.request", self.signals("screenshot.request"))
        time.sleep(0.3)
        self.assertNotIn("screenshot.taken", self.signals("screenshot.taken", wait=0))
        self.assertFalse(self.ran("grim"))

    def test_no_bus_still_takes_it(self):
        self.bus.stop()
        os.makedirs(self.bus.root, exist_ok=True)   # the runtime dir is there, the bus isn't
        self.shot("full")
        self.assertTrue(self.ran("grim"))
        self.assertEqual(len(os.listdir(os.path.join(self.pictures, "Screenshots"))), 1)

    def test_the_request_is_quick(self):
        """Without a rule a screenshot waits for the bus at most ~20 ms over the command's own start (#3760)."""
        cmd = [testbus.CLI, "emit", "screenshot.request", "mode=region", "saved:=false", "by=key", "--src", "screenshot"]
        best = min(self.timed(cmd) for _ in range(5))
        print(f"\nscreenshot.request answered in {best * 1000:.1f} ms", file=sys.stderr)
        self.assertLess(best, 0.05, f"{best * 1000:.0f} ms")   # loose for CI; ~15 ms on a desktop

    def timed(self, cmd):
        t = time.monotonic()
        out = subprocess.run(cmd, env=self.env, capture_output=True, text=True, timeout=5)
        self.assertEqual(out.stdout.strip(), "go")
        return time.monotonic() - t


if __name__ == "__main__":
    unittest.main()
