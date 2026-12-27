#!/usr/bin/env python3
"""The desktop's shell on Aurora (#6126): drawn without the GPU only once its driver has refused it three times, until the
computer restarts, and not passed on to the apps. On Asahi and elsewhere the same lines change nothing. qs, hyprctl and
the platform's files are stand-ins; the runtime folder is the test's own, so the user's shell isn't seen."""
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REFUSED = "MESA: error: DRM_IOCTL_ASAHI_SUBMIT coalesced (24 batches, 24 renders, 0 computes) failed: No space left on device"
# qs: `qs` alone writes its start to $D/starts and the lines of $D/says to its errors, then waits for `qs kill`
QS = """#!/bin/bash
case ${1:-} in
  list) exit 0 ;;
  kill) p=$(cat "$D/pid" 2>/dev/null) && kill -TERM "$p"; exit 0 ;;
esac
echo $$ > "$D/pid"
echo "software=${NIGHTDRIVE_SHELL_SOFTWARE:-} backend=${QT_QUICK_BACKEND:-}" >> "$D/starts"
[[ -n ${QT_QUICK_BACKEND:-} ]] || cat "$D/says" >&2
trap 'exit 0' TERM
while :; do sleep 0.05; done
"""


class Shell(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        os.mkdir(self.dir + "/bin")
        for name, text in (("qs", QS), ("hyprctl", "#!/bin/sh\n"), ("rpm", "#!/bin/sh\nexit 1\n")):
            with open(f"{self.dir}/bin/{name}", "w") as f:
                f.write(text)
            os.chmod(f"{self.dir}/bin/{name}", 0o755)
        with open(self.dir + "/compatible", "wb") as f:
            f.write(b"apple,j716c\0apple,arm-platform\0")

    def run_shell(self, variant, said, locale="C.UTF-8"):
        """The supervisor on that system, with qs saying `said` lines: what qs was started with, and the journal"""
        with open(self.dir + "/os-release", "w") as f:
            f.write(f"ID=fedora\nVARIANT_ID={variant}\n")
        with open(self.dir + "/says", "w") as f:
            f.write("".join(line + "\n" for line in said))
        env = {**os.environ, "D": self.dir, "XDG_RUNTIME_DIR": self.dir, "PATH": self.dir + "/bin:" + os.environ["PATH"],
               "NIGHTDRIVE_OS_RELEASE": self.dir + "/os-release", "NIGHTDRIVE_COMPATIBLE": self.dir + "/compatible",
               "LC_ALL": locale}
        for name in ("QT_QUICK_BACKEND", "NIGHTDRIVE_SHELL_SOFTWARE"):
            env.pop(name, None)
        with open(self.dir + "/journal", "w") as err:
            p = subprocess.Popen([HERE + "/desktop-shell", "run"], env=env, stderr=err, start_new_session=True)
        time.sleep(1.5)
        with open(self.dir + "/pid") as f:       # qs quits cleanly: the supervisor ends with it
            os.kill(int(f.read()), signal.SIGTERM)
        self.addCleanup(lambda: p.poll() is None and os.killpg(p.pid, signal.SIGKILL))
        self.assertEqual(p.wait(10), 0)
        with open(self.dir + "/starts") as f, open(self.dir + "/journal") as j:
            return f.read().splitlines(), j.read()

    def test_refused_on_aurora(self):
        starts, journal = self.run_shell("aurora", ["other", REFUSED, REFUSED, REFUSED, REFUSED])
        self.assertEqual(starts, ["software= backend=", "software=1 backend=software"])
        self.assertIn("other\n", journal)
        self.assertEqual(journal.count("linux#7929"), 1)
        # A crash or `nightdrive restart` keeps it, a restart of the computer (the runtime folder gone) doesn't
        self.assertEqual(self.run_shell("aurora", [])[0][2:], ["software=1 backend=software"])
        os.unlink(self.dir + "/nightdrive-desktop-shell.software")
        self.assertEqual(self.run_shell("aurora", [])[0][3:], ["software= backend="])

    def test_in_the_users_language(self):
        """Mesa gives the reason in the session's language: Finnish here has no English text in it"""
        text = "import errno, locale, os; locale.setlocale(locale.LC_ALL, ''); print(os.strerror(errno.ENOSPC))"
        for locale in ("fi_FI.UTF-8", "de_DE.UTF-8", "fr_FR.UTF-8"):
            r = subprocess.run(["python3", "-Ic", text], env={**os.environ, "LC_ALL": locale}, capture_output=True, text=True)
            if r.returncode == 0 and "No space" not in r.stdout:
                break
        else:
            self.skipTest("no locale but English here")
        said = [REFUSED.replace("No space left on device", r.stdout.strip())] * 3
        self.assertEqual(self.run_shell("aurora", said, locale)[0], ["software= backend=", "software=1 backend=software"])

    def test_a_driver_that_serves_it(self):
        self.assertEqual(self.run_shell("aurora", [REFUSED, REFUSED, "x: No space left on device"])[0], ["software= backend="])

    def test_asahi_as_before(self):
        starts, journal = self.run_shell("minimal", [REFUSED] * 5)
        self.assertEqual(starts, ["software= backend="])
        self.assertEqual(journal, (REFUSED + "\n") * 5)


class Apps(unittest.TestCase):
    def test_an_app_opened_from_it_has_the_gpu(self):
        """kit/app.sh takes the shell's choice out, and leaves the user's own"""
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(d + "/bin")
            with open(d + "/bin/setsid", "w") as f:
                f.write(f'#!/bin/bash\necho "${{QT_QUICK_BACKEND:-none}}" > {d}/got\n')
            os.chmod(d + "/bin/setsid", 0o755)
            for mark, want in (("1", "none"), ("", "software")):
                env = {**os.environ, "PATH": d + "/bin:" + os.environ["PATH"], "QT_QUICK_BACKEND": "software",
                       "NIGHTDRIVE_SHELL_SOFTWARE": mark}
                subprocess.run(["bash", "-c", f'. "{HERE}/../../quickshell/kit/app.sh"; QS_DIR=/nonexistent; start'],
                               env=env, check=True)
                with open(d + "/got") as f:
                    self.assertEqual(f.read().strip(), want)

    def test_the_scripts_that_open_programs(self):
        """terminal and launch-or-focus (focus-app and the screensaver have the same line) do as kit/app.sh"""
        with tempfile.TemporaryDirectory() as d:
            got = f'#!/bin/bash\necho "${{QT_QUICK_BACKEND:-none}}" > {d}/got\n'
            for name, text in (("hyprctl", "#!/bin/sh\necho '[]'\n"), ("xdg-terminal-exec", got), ("app", got)):
                with open(f"{d}/{name}", "w") as f:
                    f.write(text)
                os.chmod(f"{d}/{name}", 0o755)
            for cmd in ([HERE + "/terminal"], [HERE + "/launch-or-focus", "^none$", d + "/app"]):
                for mark, want in (("1", "none"), ("", "software")):
                    if os.path.exists(d + "/got"):
                        os.unlink(d + "/got")
                    env = {**os.environ, "PATH": d + ":" + os.environ["PATH"], "QT_QUICK_BACKEND": "software",
                           "NIGHTDRIVE_SHELL_SOFTWARE": mark}
                    p = subprocess.Popen(cmd, env=env, start_new_session=True)   # launch-or-focus goes on to wait for a window
                    for _ in range(40):
                        if os.path.exists(d + "/got") and os.path.getsize(d + "/got"):
                            break
                        time.sleep(0.05)
                    with open(d + "/got") as f:
                        self.assertEqual(f.read().strip(), want, cmd)
                    if p.poll() is None:
                        os.killpg(p.pid, signal.SIGKILL)
                    p.wait()


if __name__ == "__main__":
    unittest.main()
