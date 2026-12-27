"""Tests for hypr/scripts/lock: which lock counts as up, the restarts and their limit, hyprlock's fallback and --replace
(#2342, #2899, #4743, #6161).

lock runs against fakes on PATH: pgrep lists the locks from a file (-P: the fake qs's own pid, -x hyprlock: a file),
qs plays a lock that exits with the codes listed in a file and writes down its environment, hyprlock, hyprctl,
busctl and logger write down their calls, and sleep writes down its seconds and returns at once. A lock up now is a
real process (a `sleep` of the test's), so --replace's kill -9 hits nothing else; its environment comes from a fake
/proc (NIGHTDRIVE_LOCK_PROC) and its log from a fake XDG_RUNTIME_DIR.
"""
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lock")

FAKES = {
    "pgrep": r"""#!/bin/bash
case " $* " in
  *" -x hyprlock "*) f=hyprlock ;;
  *" -P "*) f=child ;;
  *" -a "*) exit 1 ;;   # no screensaver running
  *) f=locks ;;
esac
[ -s "$FAKE/$f" ] || exit 1
cat "$FAKE/$f"
""",
    # The lock: its environment to $FAKE/qs, then the next exit code from $FAKE/exits (none left: 0, an unlock).
    # With $FAKE/secure it logs that it is secure and stays until $FAKE/until names a file that exists.
    "qs": r"""#!/bin/bash
echo "$NIGHTDRIVE_LOCK_PAM" >> "$FAKE/pam"
echo "PAM=${NIGHTDRIVE_LOCK_PAM:+set} QUICK=$NIGHTDRIVE_LOCK_QUICK SAVING=$NIGHTDRIVE_LOCK_SAVING${NIGHTDRIVE_LOCK_FINGER:+ FINGER=$NIGHTDRIVE_LOCK_FINGER}" >> "$FAKE/qs"
echo $$ > "$FAKE/child"
if [ -e "$FAKE/secure" ]; then
  mkdir -p "$XDG_RUNTIME_DIR/quickshell/by-pid/$$"
  echo "INFO qml: nightdrive-lock: secure" > "$XDG_RUNTIME_DIR/quickshell/by-pid/$$/log.log"
fi
if [ -s "$FAKE/until" ]; then
  for _ in $(seq 200); do eval "$(cat "$FAKE/until")" && break; /usr/bin/sleep 0.05; done
fi
code=$(head -1 "$FAKE/exits" 2>/dev/null); sed -i 1d "$FAKE/exits" 2>/dev/null
: > "$FAKE/child"
exit "${code:-0}"
""",
    "hyprlock": '#!/bin/sh\necho "$*" >> "$FAKE/hyprlock-ran"\n'
                'case "$*" in *--config*) [ -e "$FAKE/hyprlock-finger-fails" ] && exit 1 ;; esac\nexit "$(cat "$FAKE/hyprlock-rc" 2>/dev/null || echo 0)"\n',
    "hyprctl": '#!/bin/sh\necho "$*" >> "$FAKE/hyprctl"\n',
    "loginctl": '#!/bin/sh\ncat "$FAKE/hint" 2>/dev/null || echo no\n',
    "busctl": '#!/bin/sh\necho "$*" >> "$FAKE/busctl"\n'
              'case "$*" in *Fprint*) [ -e "$FAKE/reader" ] ;; esac\n',
    "logger": '#!/bin/sh\nshift 2\necho "$*" >> "$FAKE/log"\n',
    "sleep": '#!/bin/sh\necho "$1" >> "$FAKE/sleeps"\n[ -e "$FAKE/on-sleep" ] && . "$FAKE/on-sleep"\nexit 0\n',
}


def gone(pid, wait=5):
    """Whether pid has ended, within wait seconds"""
    for i in range(wait * 20 + 1):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        if i < wait * 20: time.sleep(0.05)
    return False


class LockTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.fake = os.path.join(self.dir, "fake")
        self.run_dir = os.path.join(self.dir, "run")
        bindir = os.path.join(self.dir, "bin")
        for d in (self.fake, self.run_dir, bindir):
            os.mkdir(d)
        for name, body in FAKES.items():
            path = os.path.join(bindir, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        self.env = dict(os.environ, PATH=bindir + ":" + os.environ.get("PATH", "/usr/bin:/bin"), FAKE=self.fake,
                        XDG_RUNTIME_DIR=self.run_dir, HOME=self.dir,
                        NIGHTDRIVE_LOCK_PROC=os.path.join(self.fake, "proc"),
                        NIGHTDRIVE_LOCK_PAM_DIR=self.fake,
                        NIGHTDRIVE_COMPATIBLE=os.path.join(self.fake, "compatible"))

    def write(self, name, text):
        with open(os.path.join(self.fake, name), "w") as f:
            f.write(text)

    def read(self, name):
        try:
            with open(os.path.join(self.fake, name)) as f:
                return f.read()
        except FileNotFoundError:
            return ""

    def up(self, kind="lock", secure=True, unlocked=False, parent=1, log=True):
        """A process that pgrep lists as a lock: a real one (a sleep), so a kill reaches only it. Its pid. Not the
        test's child, whose zombie kill -0 would still find, but a shell's that waits for it: left to process 1, a
        container's may never reap it (GitHub's is a tail). parent: its parent's pid in /proc; log=False: it has no
        Quickshell log."""
        sh = subprocess.Popen(["sh", "-c", "/usr/bin/sleep 60 >/dev/null 2>&1 & echo $!; wait"],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.addCleanup(sh.wait)
        with sh.stdout:
            pid = int(sh.stdout.readline())
        self.addCleanup(lambda: gone(pid, wait=0) or os.kill(pid, signal.SIGKILL))
        with open(os.path.join(self.fake, "locks"), "a") as f:
            f.write(f"{pid}\n")
        d = os.path.join(self.fake, "proc", str(pid))
        os.makedirs(d)
        with open(os.path.join(d, "environ"), "wb") as f:
            f.write(b"NIGHTDRIVE_LOCK_PREVIEW=1\0" if kind == "preview" else b"NIGHTDRIVE_LOCK_PAM=login\0")
        with open(os.path.join(d, "status"), "w") as f:
            f.write(f"Name:\tqs\nPid:\t{pid}\nPPid:\t{parent}\nUid:\t1000\n")
        if not log: return pid
        d = os.path.join(self.run_dir, "quickshell", "by-pid", str(pid))
        os.makedirs(d)
        with open(os.path.join(d, "log.log"), "w") as f:
            f.write(("INFO qml: nightdrive-lock: secure\n" if secure else "")
                    + ("INFO qml: nightdrive-lock: unlocked\n" if unlocked else ""))
        return pid

    def lock(self, *args):
        # Reaped first (the background watch of --replace runs while kill -0 finds the script, a zombie too), then its
        # output's end: the watch has ended as well, before the fakes are removed
        p = subprocess.Popen([SCRIPT, *args], env=self.env, stdout=subprocess.PIPE)
        rc = p.wait(timeout=60)
        p.stdout.read()
        p.stdout.close()
        return rc

    def starts(self):
        return self.read("qs").splitlines()

    # Whether a lock is up already
    def test_no_lock_up_locks(self):
        self.assertEqual(self.lock(), 0)
        self.assertEqual(self.starts(), ["PAM=set QUICK=1 SAVING=0"])

    def test_a_lock_up_stays_alone(self):
        self.up()
        self.assertEqual(self.lock(), 0)
        self.assertEqual(self.starts(), [])

    def test_a_preview_is_no_lock(self):
        # nightdrive preview login open: ⌃⌘L, the idle lock and the lock before sleep did nothing (#4743)
        self.up("preview", secure=False)
        self.lock()
        self.assertEqual(len(self.starts()), 1)

    def test_a_lock_that_has_unlocked_is_no_lock(self):
        # The second between the password and its quit: a lid closed then woke unlocked (#4743)
        self.up(unlocked=True)
        self.lock()
        self.assertEqual(len(self.starts()), 1)

    # Its password check: a child with the lock's own argv and environment, for a second or two (#6161)
    def process(self, pid, cmdline):
        d = os.path.join(self.fake, "proc", str(pid))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "cmdline"), "w") as f:
            f.write("\0".join(cmdline) + "\0")

    def locks_up(self):
        out = subprocess.run(["bash", "-c", f'. "{SCRIPT}s.sh"; locks_up'], env=self.env, capture_output=True, text=True)
        self.assertEqual(out.stderr, "")
        return [int(p) for p in out.stdout.split()]

    def test_a_password_check_is_no_second_lock(self):
        lock = self.up()
        check = self.up(parent=lock, log=False)
        self.assertEqual(self.locks_up(), [lock])
        # Nor is it one left behind: another lock's restart leaves it be
        subprocess.run(["bash", "-c", f'. "{SCRIPT}s.sh"; end_orphans'], env=self.env, check=True)
        self.assertFalse(gone(check, wait=0))

    def test_a_check_that_has_just_ended_is_no_lock(self):
        # Listed and its environment read, then gone before its parent is
        check = self.up(log=False)
        os.remove(os.path.join(self.fake, "proc", str(check), "status"))
        self.assertEqual(self.locks_up(), [])

    def test_a_lock_that_dies_checking_a_password_starts_again(self):
        # The check outlives it, as systemd's or process 1's child
        self.process(1, ["/usr/lib/systemd/systemd", "--user"])
        check = self.up(parent=1, log=False)
        self.write("exits", "139\n")
        self.assertEqual(self.lock(), 0)
        self.assertEqual(len(self.starts()), 2)
        self.assertIn("the lock died (exit 139), starting it again", self.read("log"))
        self.assertTrue(gone(check))   # it would hold the dead lock's Wayland connection

    def test_a_lock_asked_for_before_the_restart_stays_alone(self):
        other = self.up()
        self.write("locks", "")
        self.write("on-sleep", f'echo {other} > "$FAKE/locks"')
        self.write("exits", "1\n")
        self.assertEqual(self.lock(), 0)
        self.assertEqual(len(self.starts()), 1)

    def test_a_lock_just_started_is_one_before_its_log(self):
        self.process(4242, ["/bin/bash", "/home/me/.config/hypr/scripts/lock", "--boot"])
        lock = self.up(parent=4242, log=False)
        self.assertEqual(self.locks_up(), [lock])

    def test_a_lock_whose_script_is_gone_is_still_one(self):
        self.process(1, ["/usr/lib/systemd/systemd", "--user"])
        lock = self.up(parent=1)
        self.assertEqual(self.locks_up(), [lock])

    def test_hyprlock_up_stays_alone(self):
        self.write("hyprlock", "4242\n")
        self.assertEqual(self.lock(), 0)
        self.assertEqual(self.starts(), [])

    def test_boot_shows_the_intro(self):
        self.lock("--boot")
        self.assertEqual(self.starts(), ["PAM=set QUICK= SAVING=0"])

    # Restarts
    def test_a_lock_that_dies_starts_again_quick(self):
        self.write("exits", "1\n")
        self.assertEqual(self.lock("--boot"), 0)
        self.assertEqual(self.starts(), ["PAM=set QUICK= SAVING=0", "PAM=set QUICK=1 SAVING=0"])
        self.assertIn("the lock died (exit 1), starting it again", self.read("log"))
        self.assertEqual(self.read("hyprlock-ran"), "")

    def test_a_load_failure_is_no_unlock(self):
        # qs exits 255 when lock.qml doesn't load: started again, not taken for the password (#4743's check)
        self.write("exits", "255\n")
        self.lock()
        self.assertEqual(len(self.starts()), 2)

    def test_it_stops_when_hyprland_is_gone(self):
        with open(os.path.join(self.dir, "bin", "hyprctl"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        self.write("exits", "1\n1\n")
        self.assertEqual(self.lock(), 0)
        self.assertEqual(len(self.starts()), 1)

    def test_one_that_keeps_dying_gives_way_to_hyprlock(self):
        self.write("exits", "1\n" * 10)
        self.assertEqual(self.lock(), 0)
        self.assertEqual(len(self.starts()), 6)   # the first and RESTARTS (5) more within the minute
        self.assertIn("keeps dying (exit 1), hyprlock takes over", self.read("log"))
        self.assertIn("--grace 0", self.read("hyprlock-ran"))
        self.assertIn("NightdriveUnlocked()", self.read("hyprctl"))
        # Said to be locked while hyprlock is up (no lock.qml may have got to say so), and no longer after it
        self.assertEqual(self.hints(), ["true", "false"])

    def hints(self):
        return re.findall(r"SetLockedHint b (\w+)", self.read("busctl"))

    def test_hyprlock_failing_too_exits_with_an_error(self):
        self.write("exits", "1\n" * 10)
        self.write("hyprlock-rc", "1")
        self.assertEqual(self.lock(), 1)
        self.assertIn("hyprlock failed too", self.read("log"))
        self.assertNotIn("NightdriveUnlocked()", self.read("hyprctl"))
        self.assertEqual(self.hints(), ["true", "false"])   # nothing ever locked it: not left said to be locked

    def test_hyprlock_failing_over_a_secure_lock_stays_locked(self):
        self.write("exits", "1\n" * 10)
        self.write("hyprlock-rc", "1")
        self.write("hint", "yes\n")                         # a lock.qml was secure before it died
        self.assertEqual(self.lock(), 1)
        self.assertEqual(self.hints(), ["true"])

    # The finger beside the password (#6149)
    def finger(self, pam="auth        [success=done default=bad]   pam_fprintd.so\n", unlocked=True, mac=True):
        self.write("fingerprint-auth", pam)
        self.write("compatible", "apple,j716c\0apple,arm-platform\0" if mac else "")
        if unlocked:
            with open(os.path.join(self.run_dir, "nightdrive-apps-started"), "w"): pass

    def tries(self, n=None):
        path = os.path.join(self.run_dir, "nightdrive-finger-tries")
        if n is not None:
            with open(path, "w") as f: f.write(str(n))
        return os.path.exists(path)

    def test_a_finger_beside_the_password(self):
        self.finger()
        self.lock()
        self.assertEqual(self.starts(), ["PAM=set QUICK=1 SAVING=0 FINGER=Touch ID"])

    def test_a_pcs_reader_by_its_own_name(self):
        self.finger(mac=False)
        self.lock()
        self.assertTrue(self.starts()[0].endswith(" FINGER=Fingerprint"))

    ASKS = "auth        sufficient     pam_fprintd.so\n"      # Fedora's system-auth asks for the finger first
    GUARD = "auth        [success=1 default=ignore]    pam_succeed_if.so service notin sudo:sudo-i:polkit-1 quiet\n"  # Aurora's

    def system(self, system_auth, own=None):
        self.write("password-auth", "auth        sufficient     pam_unix.so nullok\n")
        self.write("system-auth", system_auth)
        if own is not None: self.write("nightdrive-lock", own)

    def test_the_password_isnt_kept_waiting_for_the_finger(self):
        login, new = "auth       include      login\n", "auth       substack     password-auth\n"
        for system, own, unlocked, service in (
                (self.ASKS, None, True, "password-auth"), (self.GUARD + self.ASKS, None, True, "login"),
                ("auth sufficient pam_unix.so\n", None, True, "login"),
                ("auth sufficient pam_sss.so try_cert_auth\n" + self.ASKS, None, True, "login"),
                (self.ASKS, login, True, "password-auth"), (self.ASKS, login, False, "nightdrive-lock"),
                (self.ASKS, new, True, "nightdrive-lock"), (self.ASKS, new, False, "nightdrive-lock"),
                (self.GUARD + self.ASKS, login, True, "nightdrive-lock")):
            with self.subTest(system=system, own=own, unlocked=unlocked):
                for f in (os.path.join(self.fake, "nightdrive-lock"), os.path.join(self.run_dir, "nightdrive-apps-started")):
                    if os.path.exists(f): os.remove(f)
                self.write("pam", "")
                self.system(system, own)
                self.finger("", unlocked=unlocked)      # with-faillock and the like: whether a finger may open or not
                self.lock()
                self.assertEqual(self.read("pam"), service + "\n")

    def test_the_installed_service_opens_the_keyring_without_the_finger(self):
        switch = os.path.join(os.path.dirname(SCRIPT), "../../greeter/switch.sh")
        with open(switch) as f:
            body = re.search(r"^lock_service\(\) \(.*?^\)$", f.read(), re.M | re.S).group()
        with open(os.path.join(os.path.dirname(switch), "nightdrive-lock.pam")) as f:
            shipped = f.read()
        for system, same in ((self.ASKS, False), (self.GUARD + self.ASKS, True), ("auth sufficient pam_unix.so\n", True)):
            with self.subTest(system=system):
                self.system(system)
                out = subprocess.run(["bash", "-euo", "pipefail", "-c", body + "\nlock_service"], capture_output=True,
                                     text=True, env=dict(self.env, here=os.path.dirname(switch))).stdout
                if same: self.assertEqual(out, shipped)
                else:
                    auth = [line.split()[1:3] for line in out.splitlines() if line.startswith("auth")]
                    self.assertEqual(auth[0], ["substack", "password-auth"])
                    self.assertIn("pam_gnome_keyring.so", out)

    def test_hyprlock_doesnt_keep_the_password_waiting(self):
        # After misses hyprlock comes without the reader, and its own PAM mustn't ask for the finger either
        self.finger()
        self.system(self.ASKS)
        self.tries(5)
        self.write("exits", "1\n" * 10)
        self.assertEqual(self.lock(), 0)
        with open(os.path.join(self.run_dir, "nightdrive-hyprlock.conf")) as f:
            conf = f.read()
        self.assertIn("module = password-auth", conf)
        self.assertNotIn("fingerprint", conf)
        self.assertEqual(len(self.read("hyprlock-ran").splitlines()), 1)

    def test_only_the_password_opens_an_autologin_start(self):
        # Its password opens the keyring. One that dies and is started again, too
        self.finger(unlocked=False)
        self.write("exits", "1\n")
        self.lock("--boot")
        self.assertEqual(self.starts(), ["PAM=set QUICK= SAVING=0", "PAM=set QUICK=1 SAVING=0"])

    def test_no_finger_where_the_system_has_none(self):
        # Asahi and a PC without with-fingerprint: authselect's file then; and none at all
        for pam in ("auth required pam_debug.so auth=authinfo_unavail\n", "# auth sufficient pam_fprintd.so\n", None):
            with self.subTest(pam=pam):
                self.write("qs", "")
                self.finger(pam or "")
                if pam is None: os.remove(os.path.join(self.fake, "fingerprint-auth"))
                self.lock()
                self.assertEqual(self.starts(), ["PAM=set QUICK=1 SAVING=0"])

    def test_no_finger_with_faillock(self):
        # It counts each wait that nobody answers as a wrong try, and would lock the password too
        self.finger("auth required pam_faillock.so preauth silent\nauth [success=done default=bad] pam_fprintd.so\n"
                    "auth required pam_faillock.so authfail\n")
        self.lock()
        self.assertEqual(self.starts(), ["PAM=set QUICK=1 SAVING=0"])

    def test_the_misses_are_forgotten_at_the_unlock_only(self):
        self.finger()
        self.tries(4)
        self.write("exits", "1\n")
        self.write("until", '[ -e "$XDG_RUNTIME_DIR/nightdrive-finger-tries" ] && echo kept >> "$FAKE/kept"')
        self.lock()
        self.assertEqual(self.read("kept"), "kept\nkept\n")   # the restarted lock still knows of them
        self.assertFalse(self.tries())

    def test_hyprlock_takes_the_finger_too(self):
        self.finger()
        self.write("reader", "")
        self.write("exits", "1\n" * 10)
        self.assertEqual(self.lock(), 0)
        conf = os.path.join(self.run_dir, "nightdrive-hyprlock.conf")
        self.assertEqual(len(self.read("hyprlock-ran").splitlines()), 1)
        self.assertIn("--config " + conf, self.read("hyprlock-ran"))
        with open(conf) as f:
            self.assertIn("enabled = true", f.read())

    def test_hyprlock_without_the_finger(self):
        # No reader answering, or misses behind: the password alone
        for reader, tries in ((False, None), (True, 5)):
            with self.subTest(reader=reader, tries=tries):
                self.write("hyprlock-ran", "")
                self.finger()
                if reader: self.write("reader", "")
                if tries: self.tries(tries)
                self.write("exits", "1\n" * 10)
                self.assertEqual(self.lock(), 0)
                self.assertNotIn("--config", self.read("hyprlock-ran"))

    def test_hyprlock_failing_with_the_finger_runs_without_it(self):
        self.finger()
        self.write("reader", "")
        self.write("hyprlock-finger-fails", "")
        self.write("exits", "1\n" * 10)
        self.assertEqual(self.lock(), 0)
        ran = self.read("hyprlock-ran").splitlines()
        self.assertEqual(["--config" in line for line in ran], [True, False])

    # --replace
    def test_replace_closes_the_old_lock_once_the_new_one_is_secure(self):
        old = self.up()
        self.write("secure", "")
        self.write("until", f"! kill -0 {old} 2>/dev/null")   # the new lock stays until the old one is gone
        self.assertEqual(self.lock("--replace"), 0)
        self.assertTrue(gone(old))
        self.assertIn("the new lock is secure, the old one closed", self.read("log"))

    def test_replace_keeps_the_old_lock_while_the_new_one_isnt_secure(self):
        old = self.up()
        # Not secure: it ends (an unlock) once the slow polling has begun
        self.write("until", f'grep -sqx 2 "$FAKE/sleeps"')
        self.assertFalse(gone(old, wait=0))
        self.assertEqual(self.lock("--replace"), 0)
        self.assertIn("isn't secure after 10 s", self.read("log"))
        sleeps = self.read("sleeps").splitlines()
        self.assertEqual(sleeps.count("0.1"), 99)   # ten a second for 10 s, then every 2 s (#4743)
        self.assertIn("2", sleeps)
        self.assertNotIn("the old one closed", self.read("log"))
        # The new lock's unlock closes the old one then (close_replaced)
        self.assertTrue(gone(old))


if __name__ == "__main__":
    unittest.main()
