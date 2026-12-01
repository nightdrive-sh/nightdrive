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
  status) echo '{"ok": true, "state": "streaming"}' ;;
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
        for name, body in (("doubletake-ctl", CTL), ("notify-send", "#!/bin/sh\n"), ("qs", "#!/bin/sh\n"),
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


if __name__ == "__main__":
    unittest.main()
