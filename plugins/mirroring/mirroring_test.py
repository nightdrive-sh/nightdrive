"""mirroring.active (#3772): on once doubletake streams, off on stop, with a fake doubletake-ctl, notify-send and qs,
so nothing reaches the desktop."""
import os
import shutil
import subprocess
import tempfile
import unittest

CMD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin/mirroring")
CTL = """#!/bin/sh
case $1 in
  devices) echo '{"devices": [{"name": "Living Room", "ip": "10.0.0.5"}]}' ;;
  status)
    # PIN_LOOKS: the receiver asks for its code that many times first (a code typed late)
    n=$(cat "$HOME/looks" 2>/dev/null || echo 0); echo $((n + 1)) > "$HOME/looks"
    if [ "$n" -lt "${PIN_LOOKS:-0}" ]; then echo '{"ok": true, "state": "pin_required"}'
    else echo '{"ok": true, "state": "streaming"}'; fi ;;
esac
"""


class Active(unittest.TestCase):
    def setUp(self):
        if not shutil.which("jq"):
            self.skipTest("jq isn't installed")
        self.tmp = tempfile.mkdtemp()
        bin_ = os.path.join(self.tmp, ".local/bin")
        os.makedirs(bin_)
        self.log = os.path.join(self.tmp, "sent")
        # sleep: at once, so a wait of minutes takes none
        for name, body in (("doubletake-ctl", CTL), ("notify-send", '#!/bin/sh\necho "note $*" >> "$HOME/told"\n'),
                           ("qs", '#!/bin/sh\necho "qs $*" >> "$HOME/told"\n'),
                           ("sleep", "#!/bin/sh\n"),
                           ("signals", f'#!/bin/sh\nprintf "%s\\n" "$*" >> {self.log}\n')):
            with open(os.path.join(bin_, name), "w") as f:
                f.write(body)
            os.chmod(os.path.join(bin_, name), 0o755)
        self.env = {**os.environ, "HOME": self.tmp, "PATH": f"{bin_}:/usr/bin:/bin",
                    "NIGHTDRIVE_SIGNALS": os.path.join(bin_, "signals")}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_connect_then_stop(self):
        subprocess.run([CMD, "connect", "10.0.0.5"], env=self.env, check=True, timeout=10)
        subprocess.run([CMD, "stop"], env=self.env, check=True, timeout=10)
        with open(self.log) as f:
            self.assertEqual(f.read().splitlines(), [
                "emit mirroring.active --state --src mirroring -q on:=true receiver=Living Room",
                "emit mirroring.active --state --src mirroring -q on:=false receiver=",
            ])

    def test_a_code_typed_after_two_minutes_still_mirrors(self):
        env = dict(self.env, PIN_LOOKS="400")   # 400 looks at the code's wait: over 6 minutes, more than the 240 before
        subprocess.run([CMD, "connect", "10.0.0.5"], env=env, check=True, timeout=60)
        with open(self.log) as f:
            self.assertEqual(f.read().splitlines(), [
                "emit mirroring.active --state --src mirroring -q on:=true receiver=Living Room"])

    def test_who_asks_for_the_code(self):
        for args, launcher in (([], 1), (["--code-in-settings"], 0)):
            for name in ("told", "looks"):
                if os.path.exists(os.path.join(self.tmp, name)):
                    os.unlink(os.path.join(self.tmp, name))
            subprocess.run([CMD, "connect", "10.0.0.5", *args], env=dict(self.env, PIN_LOOKS="3"), check=True, timeout=10)
            with open(os.path.join(self.tmp, "told")) as f:
                told = f.read()
            self.assertEqual(told.count("openLevel mirrorpin"), launcher, told)
            self.assertEqual(told.count("Living Room shows a code"), 1 - launcher, told)

    def test_a_code_never_typed_ends_the_wait(self):
        env = dict(self.env, PIN_LOOKS="100000")
        subprocess.run([CMD, "connect", "10.0.0.5"], env=env, timeout=60)
        with open(os.path.join(self.tmp, "looks")) as f:
            self.assertLess(int(f.read()), 1000)
        self.assertFalse(os.path.exists(self.log))   # no stream, nothing told


if __name__ == "__main__":
    unittest.main()
