#!/usr/bin/env python3
"""crash-report's watcher and containers (#3311): `python3 config/hypr/scripts/crash_report_test.py`. A crash in
Nightdrive's sandbox (its check's Hyprland --verify-config segfaults) gets no notification, one in another container says
so, and the desktop's own reads as before. Copy (#4215) puts a short report on the clipboard. journalctl, podman,
notify-send, rpm and wl-copy are stubbed: nothing shows and the clipboard stays as it was."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "crash-report")
SANDBOX_ID = "ab" * 32    # running, labelled nightdrive.sandbox
TOOLBOX_ID = "cd" * 32    # running, no such label
GONE_ID = "ef" * 32       # removed before the watcher asked

STUBS = {
    # the coredump entries in CR_CRASHES (JSON lines), then ends as the journal never does, a moment later: the
    # notifications are the watcher's daemon threads, which die with it
    # (-f); crash-report's lookup of one crash (crash()) gets the file at once
    "journalctl": '#!/bin/bash\ncat "$CR_CRASHES"\ncase " $* " in *" -f "*) sleep 1.5 ;; esac\n',
    "podman": """#!/bin/bash
case "$*" in
  *%s*) printf 'nightdrive-sandbox-t1\\tt1\\n' ;;
  *%s*) printf 'fedora-toolbox-44\\t<no value>\\n' ;;
  *) echo "Error: no such container" >&2; exit 125 ;;
esac""" % (SANDBOX_ID, TOOLBOX_ID),
    # keeps the title and text (the last two arguments), one per line, and the buttons (-A) apart; answers a --wait
    # with CR_ACTION, none when unset
    "notify-send": """#!/bin/bash
printf "%s | %s\\n" "${@: -2:1}" "${@: -1}" >>"$CR_SHOWN"
prev=""; for a in "$@"; do [ "$prev" = -A ] && printf "%s\\n" "$a" >>"$CR_BUTTONS"; prev=$a; done
case " $* " in *" --wait "*) [ -n "$CR_ACTION" ] && echo "$CR_ACTION" ;; esac
""",
    "wl-copy": '#!/bin/bash\ncat >"$CR_CLIPBOARD"\n',
    "rpm": '#!/bin/bash\necho "gedit-49.0-1.fc44.aarch64"\n',
}


def entry(pid, comm, cgroup="/user.slice/user-1000.slice/session-2.scope", leader=None, cmdline=None, top=None,
          frames=()):
    message = f"Process {pid} ({comm}) dumped core." + (f"\n\n#0  0x0000aaab93df9790 {top} (/usr/bin/{comm})" if top else "")
    if frames:   # as systemd-coredump writes it: the modules, then each thread's frames
        message += "\n\nModule /usr/bin/x from rpm x-1.fc44.aarch64\nStack trace of thread 7:\n" + "".join(
            f"#{i}  0x0000aaab93df{i:04x} {f} (/usr/bin/{comm} + 0x{i:x})\n" for i, f in enumerate(frames)) + \
            "\nStack trace of thread 8:\n#0  0x0 other_thread (libc.so.6 + 0x1)\n"
    c = {"MESSAGE": message, "COREDUMP_PID": str(pid), "COREDUMP_COMM": comm, "COREDUMP_CMDLINE": cmdline or comm,
         "COREDUMP_UID": str(os.getuid()), "COREDUMP_EXE": f"/usr/bin/{comm}", "COREDUMP_SIGNAL_NAME": "SIGSEGV",
         "COREDUMP_CGROUP": cgroup, "COREDUMP_TIMESTAMP": "1796217733000000"}
    if leader:
        c["COREDUMP_CONTAINER_CMDLINE"] = leader
    return c


def podman(cid):
    return f"/user.slice/user-1000.slice/user@1000.service/user.slice/libpod-{cid}.scope/container"


class Watch(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        bin_dir = os.path.join(self.dir, "bin")
        os.mkdir(bin_dir)
        for name, body in STUBS.items():
            path = os.path.join(bin_dir, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)
        self.shown = os.path.join(self.dir, "shown")
        self.env = {"PATH": bin_dir + ":/usr/bin:/bin", "HOME": self.dir, "CR_SHOWN": self.shown,
                    "CR_CRASHES": os.path.join(self.dir, "crashes"),
                    "CR_BUTTONS": os.path.join(self.dir, "buttons"), "CR_CLIPBOARD": os.path.join(self.dir, "clipboard"),
                    "TZ": "UTC"}

    def tearDown(self):
        shutil.rmtree(self.dir)

    def crashes(self, *crashes):
        with open(self.env["CR_CRASHES"], "w") as f:
            f.write("".join(json.dumps(c) + "\n" for c in crashes))

    def watch(self, *crashes):
        self.crashes(*crashes)
        r = subprocess.run([SCRIPT, "watch"], env=self.env, timeout=20, capture_output=True, text=True)
        # journalctl's end is a failure, or systemd leaves the watcher down (Restart=on-failure, #5926)
        self.assertEqual((r.returncode, r.stderr.strip()), (1, "crash-report: journalctl ended"))
        return self.lines()

    def read(self, name):
        try:
            with open(self.env[name]) as f:
                return f.read()
        except FileNotFoundError:
            return None

    def lines(self):
        try:
            with open(self.shown) as f:
                return sorted(f.read().splitlines())
        except FileNotFoundError:
            return []

    def test_the_desktops_own_crash(self):
        self.assertEqual(self.watch(entry(10, "Hyprland")),
                         ["Hyprland crashed | /usr/bin/Hyprland (SIGSEGV)"])

    def test_a_name_cut_inside_a_character(self):
        # The kernel cuts COMM at 15 bytes, which can split a UTF-8 character: journalctl's JSON then gives the field
        # as a list of bytes. It is shown (the broken byte replaced), and the watcher goes on to the next (#4745).
        cut = {**entry(40, "P"), "COREDUMP_COMM": [80, 195]}
        self.assertEqual(self.watch(cut, entry(41, "gedit")),
                         sorted(["gedit crashed | /usr/bin/gedit (SIGSEGV)", "P\ufffd crashed | /usr/bin/P (SIGSEGV)"]))

    def test_sandbox_crashes_are_left_out(self):
        verify = "/bin/bash /home/nd/nightdrive/config/sandbox/inside check"
        shown = self.watch(entry(11, "Hyprland", podman(SANDBOX_ID), verify),
                           # removed already: its leader ran the sandbox's script
                           entry(12, "qs", podman(GONE_ID), verify))
        self.assertEqual(shown, [])

    def test_another_container_says_so(self):
        shown = self.watch(entry(13, "gedit", podman(TOOLBOX_ID), "/usr/bin/bash -l"),
                           entry(14, "vim", podman(GONE_ID), "/usr/bin/bash -l"),
                           entry(15, "less", leader="/sbin/init"))
        self.assertEqual(shown, [
            "gedit crashed in a container | /usr/bin/gedit (SIGSEGV), in container fedora-toolbox-44: not the desktop",
            "less crashed in a container | /usr/bin/less (SIGSEGV), in a container: not the desktop",
            "vim crashed in a container | /usr/bin/vim (SIGSEGV), in container efefefefefef: not the desktop",
        ])

    def test_a_containers_crash_doesnt_hold_back_the_desktops(self):
        shown = self.watch(entry(16, "Hyprland", podman(TOOLBOX_ID), "/usr/bin/bash -l"), entry(17, "Hyprland"))
        self.assertEqual(len(shown), 2)
        self.assertIn("Hyprland crashed | /usr/bin/Hyprland (SIGSEGV)", shown)

    def test_verify_configs_crash_on_the_desktop_is_harmless(self):
        # Hyprland 0.56–0.57: --verify-config segfaults after its result; the running desktop at that frame still shows
        top = "_ZN17CEventLoopManager11removeTimerEN9Hyprutils6Memory14CSharedPointerI15CEventLoopTimerEE"
        shown = self.watch(entry(18, "Hyprland", cmdline="Hyprland --verify-config -c /home/u/.config/hypr/hyprland.lua",
                                 top=top), entry(19, "Hyprland", top=top))
        self.assertEqual(shown, ["Hyprland crashed | /usr/bin/Hyprland (SIGSEGV)"])

    def test_uxplay_is_no_longer_muted_from_the_start(self):
        # GStreamer 1.28.9 fixed waylandsink's crash at every screen change (#1675): UxPlay's crash now shows. A "-NAME"
        # line left in the mute file (it unmuted a default) means nothing; a muted name still is
        muted = os.path.join(self.dir, ".local/state/nightdrive/crash-reports-muted")
        os.makedirs(os.path.dirname(muted))
        with open(muted, "w") as f:
            f.write("-gedit\nvim\n")
        shown = self.watch(entry(20, "uxplay"), entry(21, "gedit"), entry(22, "vim"))
        self.assertEqual(shown, ["gedit crashed | /usr/bin/gedit (SIGSEGV)", "uxplay crashed | /usr/bin/uxplay (SIGSEGV)"])


    def test_copy_is_a_button_beside_ask_claude(self):
        self.watch(entry(30, "gedit"))
        self.assertEqual(self.read("CR_BUTTONS").splitlines()[:2], ["ask=Ask Claude", "copy=Copy"])

    def test_the_report(self):
        frames = [f"frame_{i}" for i in range(10)]
        self.crashes(entry(31, "gedit", cmdline="gedit notes.txt", frames=frames))
        out = subprocess.run([SCRIPT, "report", "31"], env=self.env, capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.splitlines(), [
            "Crash: gedit (SIGSEGV)", "Program: /usr/bin/gedit", "Command line: gedit notes.txt",
            "Time: 2026-12-02 13:22:13", "Where: the desktop", "Version: gedit-49.0-1.fc44.aarch64",
            "PID: 31 (coredumpctl info 31)", "Stack trace of thread 7:"]
            + [f"#{i} 0x0000aaab93df{i:04x} frame_{i} (/usr/bin/gedit + 0x{i:x})" for i in range(8)]
            + ["… 2 more: coredumpctl info 31"])

    def test_the_report_in_a_container_uses_the_cores_package(self):
        c = entry(32, "vim", podman(TOOLBOX_ID), "/usr/bin/bash -l")
        c.update(COREDUMP_PACKAGE_NAME="vim-enhanced", COREDUMP_PACKAGE_VERSION="9.1-2.fc44")
        self.crashes(c)
        out = subprocess.run([SCRIPT, "report", "32"], env=self.env, capture_output=True, text=True, check=True).stdout
        self.assertIn("Where: container fedora-toolbox-44\nVersion: vim-enhanced 9.1-2.fc44\nPID: 32", out)
        self.assertNotIn("Stack trace", out)   # none in the journal: no empty heading either

    def test_no_rpm_guess_inside_a_container(self):
        # the path is the container's: the host's rpm -qf would name the wrong package
        self.crashes(entry(33, "less", leader="/sbin/init"))
        out = subprocess.run([SCRIPT, "report", "33"], env=self.env, capture_output=True, text=True, check=True).stdout
        self.assertNotIn("Version:", out)

    def test_copy_from_the_notification(self):
        self.env["CR_ACTION"] = "copy"
        shown = self.watch(entry(34, "gedit", frames=["boom"]))
        clip = self.read("CR_CLIPBOARD") or ""
        self.assertTrue(clip.startswith("Crash: gedit (SIGSEGV)\n"), clip)
        self.assertIn("#0 0x0000aaab93df0000 boom (/usr/bin/gedit + 0x0)", clip)
        self.assertIn("Crash report copied | Paste it into a Claude session", shown)


if __name__ == "__main__":
    unittest.main()
