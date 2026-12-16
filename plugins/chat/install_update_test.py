#!/usr/bin/env python3
"""Chat's install.sh --update (#5167), as nightdrive update runs it: soju is built again only where Chat's soju is built
and its stamp no longer matches the pin in backend/build-poc.sh, and a soju running as its unit is restarted on the new
build, or the step fails; a new build that can't be put in place keeps the old stamp (build-poc.sh with git and go
stand-ins). install.sh runs here as a copy beside a stand-in build-poc.sh, with rpm and systemctl stand-ins on PATH that log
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
[[ " $* " == *" restart "* ]] && exit "${RESTART:-0}"
exit 0
"""
STUB_CHAT = """#!/bin/bash
echo "chat $*" >> "$LOG"
"""


class Update(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        t = tmp.name
        self.home = os.path.join(t, "home")
        self.bin = os.path.join(self.home, ".cache/nightdrive/chat/bin")
        self.plugin = os.path.join(t, "chat")
        os.makedirs(os.path.join(self.plugin, "backend"))
        os.makedirs(os.path.join(self.plugin, "bin"))
        shutil.copy(os.path.join(HERE, "install.sh"), self.plugin)
        stubs = os.path.join(t, "stubs"); os.makedirs(stubs)
        for path, text in ((os.path.join(self.plugin, "backend/build-poc.sh"), STUB_BUILD),
                           (os.path.join(stubs, "systemctl"), STUB_SYSTEMCTL),
                           (os.path.join(self.plugin, "bin/chat"), STUB_CHAT),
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

    def run_update(self, flag="--update", **env):
        r = subprocess.run([os.path.join(self.plugin, "install.sh"), flag], env={**self.env, **env},
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return open(self.log).read().splitlines() if os.path.exists(self.log) else []

    def test_the_watcher_is_enabled_once_where_chat_is_installed_and_on(self):
        """install.sh --watch, which every nightdrive update runs (#5280): Chat installed before the watcher gets it,
        once; not an uninstalled Chat (soju's build stays), one turned off, or a watcher turned off since."""
        state = os.path.join(self.home, ".local/state/nightdrive")
        desktop = os.path.join(self.home, ".local/share/applications/nightdrive-chat.desktop")
        self.built(PIN)
        self.assertEqual(self.run_update("--watch"), [])                      # uninstalled: only soju's build left
        os.makedirs(os.path.dirname(desktop))
        open(desktop, "w").close()
        self.assertEqual(self.run_update("--watch"), ["chat enable-watch"])
        os.makedirs(os.path.join(state, "chat"))
        open(os.path.join(state, "chat/watch-enabled"), "w").close()          # enable_watch's mark
        os.remove(self.log)
        self.assertEqual(self.run_update("--watch"), [])                      # once: turned off since, it stays off
        os.remove(os.path.join(state, "chat/watch-enabled"))
        os.makedirs(os.path.join(state, "plugins-off"))
        open(os.path.join(state, "plugins-off/chat"), "w").close()
        self.assertEqual(self.run_update("--watch"), [])                      # Chat turned off
        self.assertEqual(self.run_update(), [])                               # and --update never does it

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

    def test_failed_restart_fails_the_step(self):
        self.built(OLD)
        r = subprocess.run([os.path.join(self.plugin, "install.sh"), "--update"], env={**self.env, "ACTIVE": "0",
                           "RESTART": "1"}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)


# git and go stand-ins for the real build-poc.sh: the clone is a folder at the pinned commit, the build two files
STUB_GIT = """#!/bin/bash
for a; do [[ $a == rev-parse ]] && { sed -n 's/^SOJU_COMMIT=\\([0-9a-f]*\\).*/\\1/p' "$POC"; exit; }; done
mkdir -p "${@: -1}"
"""
STUB_GO = """#!/bin/bash
[[ $1 == build ]] || exit 0
for a; do [[ $a == -o ]] && o=1 && continue; ((o)) && { out=$a; break; }; done
echo new > "$out/soju"; echo new > "$out/sojuctl"
"""


class Build(unittest.TestCase):
    def test_failed_rename_keeps_the_old_stamp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        stubs = os.path.join(tmp.name, "stubs"); os.makedirs(stubs)
        for name, text in (("git", STUB_GIT), ("go", STUB_GO)):
            with open(os.path.join(stubs, name), "w") as f: f.write(text)
            os.chmod(os.path.join(stubs, name), 0o755)
        bin_ = os.path.join(tmp.name, "bin")
        os.makedirs(os.path.join(bin_, "soju", "x"))      # a folder in soju's place: mv can't put the file over it
        with open(os.path.join(bin_, ".soju-commit"), "w") as f: f.write(OLD + "\n")
        poc = os.path.join(HERE, "backend/build-poc.sh")
        r = subprocess.run([poc, "--soju-only", bin_], env={"PATH": stubs + ":/usr/bin:/bin", "HOME": tmp.name,
                           "POC": poc}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(open(os.path.join(bin_, ".soju-commit")).read().strip(), OLD)


if __name__ == "__main__":
    unittest.main()
