#!/usr/bin/env python3
"""The screenshot script on the signal bus (#3760): `python3 config/hypr/scripts/screenshot_test.py`.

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
    "grim": 'echo grim >> "$STUB_LOG"; printf PNG > "${@: -1}"',
    "slurp": 'echo "10,10 100x100"',
    "wl-copy": 'cat > /dev/null',
    "gdbus": 'echo gdbus >> "$STUB_LOG"',
    "pgrep": 'exit 1',
    "hyprctl": '[[ $2 == activeworkspace ]] && echo \'{"id": 1}\' || echo "[]"',   # no window: slurp's stub picks
    "xdg-user-dir": 'echo "$STUB_PICTURES"',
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
        self.env = {**self.bus.env, "PATH": bin_dir + ":" + os.environ["PATH"], "STUB_LOG": self.log,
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
