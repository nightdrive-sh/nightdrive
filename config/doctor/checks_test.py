#!/usr/bin/env python3
"""The smaller checks of nightdrive doctor (#5928): `.github/ci/check.py --test config/doctor/checks_test.py`. Quickshell's
log, the Hub, the backup, the disks, the update channel, the packages, each with its commands' answers made up."""
import collections
import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import check_desktop  # noqa: E402
import check_hub  # noqa: E402
import check_system  # noqa: E402
import shell_log  # noqa: E402
from found import Skip  # noqa: E402

GB = 1024 ** 3
LOG = """\x1b[32m  INFO\x1b[97m: Launching config: "/x/shell.qml"
 ERROR: old and fixed
  INFO: Reloading configuration...
  WARN qt.qpa.wayland: noise
\x1b[33m  WARN\x1b[97m scene\x1b[0m: @kit/Tip.qml[42:9]: Unable to assign [undefined] to QColor
 ERROR quickshell.service.pipewire.loop: Failed to connect pipewire context. Errno: 112
"""


def titles(found):
    return [(f.level, f.title) for f in found]


class Patched(unittest.TestCase):
    def patch(self, target, name, fake):
        p = mock.patch.object(target, name, fake)
        p.start()
        self.addCleanup(p.stop)


class Desktop(Patched):
    def test_only_problems_since_the_last_load(self):
        self.assertEqual([level for level, _ in shell_log.problems(LOG)], ["WARN", "ERROR"])
        self.assertEqual([level for level, _ in shell_log.problems(LOG, sound=False)], ["WARN"])

    def answers(self, **said):
        self.patch(check_desktop, "session", dict)
        self.patch(check_desktop, "run", lambda cmd, **_: said.get(" ".join(cmd[1:]).split()[0].strip("-"), (0, "", "")))

    def test_path(self):
        self.patch(check_desktop, "session", dict)
        own = os.path.join(check_desktop.HOME, ".local/bin")
        for said, want in ((f"{own}:/usr/bin", []), (f"/usr/bin:{own}", []),
                           (f"/usr/bin:{own}/more", [("warning", "The session's PATH lacks ~/.local/bin")])):
            self.patch(check_desktop.session_env, "manager", lambda env, said=said: {"PATH": said})
            self.assertEqual(titles(check_desktop.path()[0]), want, said)
        self.patch(check_desktop.session_env, "manager", lambda env: {})
        self.assertRaises(Skip, check_desktop.path)

    def test_quickshell(self):
        self.answers(list=(0, "", ""))
        self.assertEqual(titles(check_desktop.quickshell()[0]), [("error", "Quickshell isn't running")])
        self.answers(list=(0, "Instance a:\n", ""), log=(0, LOG, ""))
        found = check_desktop.quickshell()[0]
        self.assertEqual(titles(found), [("error", "Quickshell has errors"),
                                         ("note", "Quickshell has 1 QML warning since it last loaded")])
        self.assertEqual(found[1].detail, "kit/Tip.qml:42")

    def test_hyprland(self):
        self.answers(configerrors=(0, "\n\n", ""))
        self.assertEqual(check_desktop.hyprland()[0], [])
        self.answers(configerrors=(0, "local.lua:3: oops\n", ""))
        self.assertEqual(check_desktop.hyprland()[0][0].detail, "local.lua:3: oops")
        self.answers(configerrors=None, k=(1, "", ""))
        self.assertEqual(titles(check_desktop.hyprland()[0]), [("error", "Hyprland doesn't answer")])
        self.patch(check_desktop.time, "sleep", lambda s: None)
        self.patch(check_desktop.session_env, "display", lambda base, sig: runs)
        runs = "wayland-1"
        # The kernel said the GPU stopped (#5968): a restart is the way out, not a new login
        self.answers(configerrors=None, k=(0, "asahi 406400000.gpu: QueueJob 1: Job timed out on the DRM scheduler\n", ""),
                     version=None)
        found = check_desktop.hyprland()[0]
        self.assertEqual(titles(found), [("error", "The graphics have stopped")])
        self.assertEqual((found[0].command, found[0].fix), ("systemctl reboot", None))
        # …but not when Hyprland was only slow: the kernel's line may be hours old
        self.answers(configerrors=None, k=(0, "asahi 406400000.gpu: QueueJob 1: Job timed out on the DRM scheduler\n", ""),
                     version=(0, "Hyprland", ""))
        self.assertEqual(titles(check_desktop.hyprland()[0]), [("error", "Hyprland doesn't answer")])
        # …nor when it crashed: a login brings it back
        runs = None
        self.answers(configerrors=None, k=(0, "asahi 406400000.gpu: QueueJob 1: Job timed out on the DRM scheduler\n", ""),
                     version=None)
        self.assertEqual(titles(check_desktop.hyprland()[0]), [("error", "Hyprland doesn't answer")])


class Hub(Patched):
    def said(self, online=True, **status):
        now = datetime.datetime.now().astimezone().isoformat()
        whole = {"joined": True, "url": "https://hub", "state": "ok", "last_try": now, "last_ok": now, "live": True, **status}
        self.patch(check_hub, "status", lambda what: whole)
        self.patch(check_hub.watch, "online", lambda: online)
        return titles(check_hub.hub()[0])

    def test_hub(self):
        self.assertEqual(self.said(), [])
        self.assertRaises(Skip, self.said, joined=False)
        self.assertEqual(self.said(state="offline"), [("error", "The Hub can't be reached")])
        self.assertEqual(self.said(state="offline", online=False), [("note", "This computer is offline")])
        self.assertEqual(self.said(state="error", error="401"), [("error", "The Hub's sync fails")])
        self.assertEqual(self.said(last_try="2026-01-01T00:00:00+0200"), [("warning", "The Hub's sync hasn't run for a while")])
        self.assertEqual(self.said(live=False), [("note", "The Hub syncs only every few minutes")])
        self.assertEqual(self.said(offsite={"late": True}), [("warning", "The Hub's own backup is late")])
        self.assertEqual(self.said(collections={"notes": {"error": "x", "skipped": {"a.md": "Permission denied"}}, "tasks": None}),
                         [("error", "Some apps don't sync"), ("warning", "The sync leaves out 1 file")])

    def test_backup(self):
        for problem, want in ((None, []), ({"text": "No backup in 4 days", "advice": "Run:", "alert": True},
                                           [("error", "No backup in 4 days")]),
                              ({"text": "Waits for the keyring", "alert": False}, [("note", "Waits for the keyring")])):
            self.patch(check_hub, "status", lambda what, p=problem: {"configured": True, "problem": p})
            self.assertEqual(titles(check_hub.backup()[0]), want)
        self.patch(check_hub, "status", lambda what: None)
        self.assertEqual(titles(check_hub.backup()[0]), [("warning", "nightdrive backup status gives no answer")])


class System(Patched):
    def disks(self, **free):
        usage = collections.namedtuple("usage", "total used free")
        self.patch(check_system.shutil, "disk_usage", lambda p: usage(*free["boot" if p == "/boot" else "root"]))
        return check_system.disks(("/", "/home/x", "/boot"))

    def test_disks(self):
        self.assertEqual(self.disks(root=(500 * GB, 1, 100 * GB), boot=(GB, 2, GB)),
                         ([], "100.0 GB free on /, 1.0 GB free on /boot"))        # one disk, told once
        found = self.disks(root=(500 * GB, 1, 5 * GB), boot=(GB, 2, GB // 20))[0]
        self.assertEqual([f.level for f in found], ["warning", "error"])
        self.assertIn("5.0 GB of 500.0 GB", found[0].title)
        self.assertEqual(found[1].command, "rpm -qf /lib/modules/*/vmlinuz")

    def test_packages(self):
        available = "b\n"

        def run(cmd, **_):
            if cmd[0] == "rpm":
                return 2, "no package provides b\nno package provides x86-only\n", ""
            if cmd[0] == "dnf":
                return 0, available, ""
            return 0, "asahi\n" if cmd[-1] == "machine" else "@group\na\nb\nx86-only\n--evil\n", ""
        self.patch(check_system, "run", run)
        found = check_system.packages()[0]
        self.assertEqual([(f.title, f.detail) for f in found], [("1 of Nightdrive's packages is missing", "b")])
        available = ""
        self.assertEqual(check_system.packages(), ([], "all installed"))

    def test_channel(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, cache = os.path.join(tmp, "repo"), os.path.join(tmp, "cache")
            os.makedirs(cache)
            self.patch(check_system, "live", lambda: repo)
            self.patch(check_system, "CACHE", cache)
            env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

            def git(*args, at=repo):
                subprocess.run(["git", "-C", at, "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True,
                               capture_output=True, env=env)

            os.makedirs(repo)
            self.assertRaises(Skip, check_system.channel)
            git("init", "-q", "-b", "dev")
            git("commit", "-q", "--allow-empty", "-m", "a")
            git("update-ref", "refs/remotes/origin/dev", "HEAD")
            self.assertEqual(titles(check_system.channel()[0]), [("warning", "Nightdrive hasn't looked for updates yet")])
            with open(os.path.join(cache, "updates"), "w", encoding="utf-8") as f:
                f.write("0\n")
            self.assertEqual(check_system.channel(), ([], "dev (branch dev)"))
            git("commit", "-q", "--allow-empty", "-m", "mine")
            self.assertIn("1 commit that aren't on origin", check_system.channel()[0][0].title)
            git("switch", "-q", "-c", "own")
            self.assertEqual(titles(check_system.channel()[0]), [("warning", "Not on an update channel: branch own")])
            open(os.path.join(repo, ".git/MERGE_HEAD"), "w").close()
            self.assertEqual([f.level for f in check_system.channel()[0]], ["error"])

    def test_plugins(self):
        row = ["mail", "Mail", "i", "d", "on", "x", "1", "app", "/p", "0", "repo"]
        self.patch(check_system, "run", lambda cmd, **_: (0, "\t".join(row) + "\n", ""))
        with tempfile.TemporaryDirectory() as tmp:
            self.patch(check_system, "CACHE", tmp)
            with open(os.path.join(tmp, "plugins"), "w", encoding="utf-8") as f:
                f.write("mail\n")
            self.assertEqual(check_system.plugins(), ([], "1 on"))
            with open(os.path.join(tmp, "plugins"), "w", encoding="utf-8") as f:
                f.write("mail\ngone\n")
            f, = check_system.plugins()[0]
            self.assertEqual((f.detail, f.fix[1:]), ("gone", ["plugins", "installed"]))


class Tool(unittest.TestCase):
    def test_claudes_tool_only_looks(self):
        with open(os.path.join(HERE, "../mcp/tools/status.json"), encoding="utf-8") as f:
            tool, = [t for t in json.load(f)["tools"] if t["name"] == "nightdrive_doctor"]
        self.assertEqual((tool["command"], tool["class"]), (["nightdrive", "doctor", "--json"], "read"))


if __name__ == "__main__":
    unittest.main()
