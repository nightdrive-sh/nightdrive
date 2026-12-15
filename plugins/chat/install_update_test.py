#!/usr/bin/env python3
"""Chat's install.sh --update (#5167), as nightdrive update runs it: soju is built again only where Chat's soju is built
and its stamp no longer matches the pin in backend/build-poc.sh, and a soju running as its unit is restarted on the new
build. install.sh runs here as a copy beside a stand-in build-poc.sh, with rpm and systemctl stand-ins on PATH that log
their calls, in a throwaway HOME. Run through .github/ci/check.py --test plugins/chat/install_update_test.py."""
import os, shutil, subprocess, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = "a" * 40
OLD = "b" * 40

STUB_BUILD = f"""#!/bin/bash
SOJU_COMMIT={PIN}   # the pin install.sh reads
echo "build $*" >> "$LOG"
mkdir -p "$2" && echo "$SOJU_COMMIT" > "$2/.soju-commit"
"""
STUB_SYSTEMCTL = """#!/bin/bash
echo "systemctl $*" >> "$LOG"
[[ " $* " == *" is-active "* ]] && exit "${ACTIVE:-3}"
exit 0
"""


class Update(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        t = tmp.name
        self.home = os.path.join(t, "home")
        self.bin = os.path.join(self.home, ".cache/nightdrive/chat/bin")
        self.plugin = os.path.join(t, "chat")
        os.makedirs(os.path.join(self.plugin, "backend"))
        shutil.copy(os.path.join(HERE, "install.sh"), self.plugin)
        stubs = os.path.join(t, "stubs"); os.makedirs(stubs)
        for path, text in ((os.path.join(self.plugin, "backend/build-poc.sh"), STUB_BUILD),
                           (os.path.join(stubs, "systemctl"), STUB_SYSTEMCTL),
                           (os.path.join(stubs, "rpm"), "#!/bin/bash\nexit 0\n")):
            with open(path, "w") as f: f.write(text)
            os.chmod(path, 0o755)
        self.log = os.path.join(t, "log")
        self.env = {"PATH": stubs + ":/usr/bin:/bin", "HOME": self.home, "LOG": self.log}

    def built(self, stamp):
        os.makedirs(self.bin, exist_ok=True)
        with open(os.path.join(self.bin, "soju"), "w") as f: f.write("#!/bin/true\n")
        os.chmod(os.path.join(self.bin, "soju"), 0o755)
        if stamp:
            with open(os.path.join(self.bin, ".soju-commit"), "w") as f: f.write(stamp + "\n")

    def run_update(self, **env):
        r = subprocess.run([os.path.join(self.plugin, "install.sh"), "--update"], env={**self.env, **env},
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return open(self.log).read().splitlines() if os.path.exists(self.log) else []

    def test_not_installed_builds_nothing(self):
        self.assertEqual(self.run_update(), [])

    def test_same_pin_builds_nothing(self):
        self.built(PIN)
        self.assertEqual(self.run_update(ACTIVE="0"), [])

    def test_moved_pin_rebuilds_and_restarts_a_running_soju(self):
        self.built(OLD)
        calls = self.run_update(ACTIVE="0")
        self.assertEqual(calls[0], f"build --soju-only {self.bin}")
        self.assertIn("systemctl --user restart nightdrive-chat-soju", calls)

    def test_no_stamp_rebuilds_and_a_stopped_soju_stays_stopped(self):
        self.built("")
        calls = self.run_update()
        self.assertEqual(calls[0], f"build --soju-only {self.bin}")
        self.assertFalse([c for c in calls if "restart" in c], calls)


if __name__ == "__main__":
    unittest.main()
