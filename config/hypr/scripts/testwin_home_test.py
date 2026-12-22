#!/usr/bin/env python3
"""testwin's throwaway home (#5044): `.github/ci/check.py --test config/hypr/scripts/testwin_home_test.py`. Against a
made-up home standing for the user's: what is copied, what never is, that nothing in it leads back to the user's data or
session, and that the user's home is byte for byte as before. The windows are testwin_home_sandbox_test.py's."""
import ctypes.util
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import testwin_home as th  # noqa: E402

# What libasound has for a program, without anything played or sent: the sequencer opened as midir opens it (closed
# again at once, nothing sent) and the names a program opens
ALSA_PROBE = """
import ctypes, ctypes.util
a = ctypes.CDLL(ctypes.util.find_library("asound"))
h = ctypes.c_void_p()
opened = a.snd_seq_open(ctypes.byref(h), b"default", 3, 0) == 0
if opened:
    a.snd_seq_close(h)
print("seq-opened" if opened else "seq-refused")
a.snd_config_update()
n, cfg = ctypes.c_void_p(), ctypes.c_void_p.in_dll(a, "snd_config")
for key in (b"pcm.default", b"pcm.hw", b"seq.default", b"ctl.default"):
    print("found" if a.snd_config_search(cfg, key, ctypes.byref(n)) == 0 else "absent")
"""
DRAFT = ".local/state/nightdrive/text/unsaved/a.json"


def snapshot(folder):
    """Every file, link and folder in folder with its bytes and mode."""
    out = {}
    for d, dirs, names in os.walk(folder):
        for n in dirs + names:
            p = os.path.join(d, n)
            if os.path.islink(p):
                out[p] = os.readlink(p)
            elif os.path.isfile(p):
                with open(p, "rb") as f:
                    out[p] = (os.stat(p).st_mode, f.read())
            else:
                out[p] = os.stat(p).st_mode
    return out


class ThrowawayHome(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home, self.repo = os.path.join(self.tmp, "user"), os.path.join(self.tmp, "repo")
        self.run = os.path.join(self.tmp, "run-user")
        for d in (self.home, self.run):
            os.makedirs(d)
        for rel in ("bin/nightdrive", "plugins/text/bin/text", "plugins/mail/bin/nightmail", "config/hypr/scripts/x"):
            self.put(rel, "#!/bin/sh\n", self.repo, 0o755)
        self.put(DRAFT, "draft")
        self.put(".cache/nightdrive/theme.json", "{}")
        self.put(".config/nightdrive/settings/theme.json", "{}")
        self.put(".config/nightdrive/settings/.git/config", "remote")
        self.put(".config/nightdrive/hub.json", "hub")
        self.put(".ssh/id", "key")
        self.env = {"HOME": self.home, "XDG_RUNTIME_DIR": self.run, "WAYLAND_DISPLAY": "wayland-1",
                    "PATH": f"{self.home}/.local/bin:/usr/bin"}

    def put(self, rel, text, base=None, mode=0o644):
        p = os.path.join(base or self.home, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(text)
        os.chmod(p, mode)
        return p

    def make(self, *copy, fill=None, **env):
        root, child = th.make(copy, fill, {**self.env, **env}, self.repo, "TESTWIN-1")
        self.addCleanup(th.remove, root)
        return root, os.path.join(root, "home"), child

    def has(self, home, rel):
        return os.path.lexists(os.path.join(home, rel))

    def test_the_look_and_no_data(self):
        _, home, _ = self.make()
        self.assertTrue(self.has(home, ".cache/nightdrive/theme.json"))
        self.assertTrue(self.has(home, ".config/nightdrive/settings/theme.json"))
        for rel in (DRAFT, ".config/nightdrive/settings/.git", ".config/nightdrive/hub.json", ".ssh"):
            self.assertFalse(self.has(home, rel), rel)

    def test_the_environment_leads_nowhere_of_the_users(self):
        root, home, env = self.make(
            CLAUDE_CODE_MESSAGING_TOKEN="t", ANTHROPIC_API_KEY="k", NIGHTDRIVE_TASK="1", NIGHTDRIVE_RUNS="x",
            HYPRLAND_INSTANCE_SIGNATURE="h", NOTES_DIR=f"{self.home}/Notes", SSH_AUTH_SOCK=f"{self.run}/ssh",
            PULSE_SERVER=f"unix:{self.run}/pulse", GH_TOKEN="t",
            XDG_STATE_HOME=f"{self.home}/state", DBUS_SESSION_BUS_ADDRESS=f"unix:path={self.run}/bus",
            DISPLAY=":0", XAUTHORITY="/run/xauth",
            CLAUDECODE="1", NIGHTDRIVE_LOCK_PREVIEW="1", DECK_BIN="/opt/deck")
        for name in ("CLAUDE_CODE_MESSAGING_TOKEN", "ANTHROPIC_API_KEY", "NIGHTDRIVE_TASK", "NIGHTDRIVE_RUNS",
                     "HYPRLAND_INSTANCE_SIGNATURE", "NOTES_DIR", "SSH_AUTH_SOCK",
                     "PULSE_SERVER", "GH_TOKEN", "DISPLAY", "XAUTHORITY"):
            self.assertNotIn(name, env)
        for name in ("HOME", "XDG_RUNTIME_DIR", *th.XDG):
            self.assertTrue(env[name].startswith(root + "/"), name)
            self.assertTrue(os.path.isdir(env[name]), name)
        self.assertFalse(os.path.exists(env["DBUS_SESSION_BUS_ADDRESS"].removeprefix("unix:path=")))
        self.assertEqual(env["WAYLAND_DISPLAY"], f"{self.run}/wayland-1")
        self.assertEqual(env["PATH"], f"{home}/.local/bin:/usr/bin")
        self.assertEqual((env["CLAUDECODE"], env["NIGHTDRIVE_LOCK_PREVIEW"], env["DECK_BIN"], env["NIGHTDRIVE_TESTWIN"]),
                         ("1", "1", "/opt/deck", "TESTWIN-1"))

    def test_copies_of_the_named_data(self):
        with open(os.path.join(self.home, DRAFT)) as f:
            self.assertEqual(f.read(), "draft")
        before = snapshot(self.home)
        for given in (".local/state/nightdrive/text", os.path.join(self.home, ".local/state/nightdrive/text")):
            root, home, _ = self.make(given)
            self.put(DRAFT, "changed", home)
            os.unlink(os.path.join(home, DRAFT))
            th.remove(root)
            self.assertFalse(os.path.exists(root))
        self.assertEqual(snapshot(self.home), before)

    def test_an_xdg_folder_kept_elsewhere(self):
        state = os.path.join(self.tmp, "state")
        self.put("nightdrive/text/b.json", "b", state)
        _, home, _ = self.make(os.path.join(state, "nightdrive/text"), XDG_STATE_HOME=state)
        self.assertTrue(self.has(home, ".local/state/nightdrive/text/b.json"))

    def test_links_become_what_they_lead_to(self):
        outside = self.put("deck/a.toml", "a", self.tmp)
        os.symlink(os.path.dirname(outside), os.path.join(self.home, ".config/deck"))
        os.symlink("..", os.path.join(os.path.dirname(outside), "up"))          # to the folder above and back in
        os.symlink(os.path.join(self.home, ".ssh"), os.path.join(os.path.dirname(outside), "keys"))
        os.symlink("/nonexistent", os.path.join(os.path.dirname(outside), "dangling"))
        os.mkfifo(os.path.join(os.path.dirname(outside), "pipe"))
        with socket.socket(socket.AF_UNIX) as s:
            s.bind(os.path.join(os.path.dirname(outside), "sock"))
            self.assertRaises(th.HomeRefused, self.make, "deck")                # not there: ~/deck
            _, home, _ = self.make(".config/deck/a.toml")
            self.assertFalse(os.path.islink(os.path.join(home, ".config/deck")))
            shutil.rmtree(os.path.join(self.tmp, "deck", "up"), ignore_errors=True)
            os.unlink(os.path.join(self.tmp, "deck", "up"))
            os.symlink(".", os.path.join(self.tmp, "deck", "up"))
            _, home, _ = self.make(".config/deck")
        self.assertEqual(os.listdir(os.path.join(home, ".config/deck")), ["a.toml"])

    def test_no_link_leads_to_the_users_home(self):
        self.put(".local/bin/own", "#!/bin/sh\n", mode=0o755)
        self.put(".local/bin/text", "#!/bin/sh\n", mode=0o755)
        os.symlink("/usr/bin/env", os.path.join(self.home, ".local/bin/deck"))
        os.symlink("/usr/bin/env", os.path.join(self.home, ".local/bin/claude"))
        _, home, _ = self.make(".local/state")
        real = os.path.realpath(self.home)
        for d, dirs, names in os.walk(home):
            for n in dirs + names:
                self.assertFalse(th.inside(os.path.realpath(os.path.join(d, n)), real), n)
        bin_ = os.path.join(home, ".local/bin")
        self.assertEqual(sorted(os.listdir(bin_)), ["claude", "deck", "nightdrive", "rsync", "scp", "sftp", "ssh",
                                                    "text"])   # no nightmail: not installed
        self.assertEqual(os.path.realpath(os.path.join(bin_, "text")),
                         os.path.realpath(os.path.join(self.repo, "plugins/text/bin/text")))
        self.assertEqual(subprocess.run([os.path.join(bin_, "claude")], capture_output=True).returncode, 1)

    def test_refused_and_nothing_left(self):
        self.put("big", "x" * 100)
        tmp = os.path.join(self.tmp, "made")
        os.mkdir(tmp)
        with mock.patch.object(tempfile, "tempdir", tmp), mock.patch.object(th, "MAX_COPY", 50):
            for given in (".ssh", ".ssh/id", ".claude.json", ".config/nightdrive/hub.json", "/etc/passwd", ".", "..",
                          "missing", "big"):
                with self.assertRaises(th.HomeRefused, msg=given):
                    self.make(given)
            with self.assertRaises(th.HomeRefused):
                self.make(fill="/nonexistent")
        self.assertEqual(os.listdir(tmp), [])

    def test_copies_never_write_through_the_links(self):
        """The window's commands and scripts are links to the checkout: a copy to the same place went through them."""
        for rel in ("bin/nightdrive", "config/hypr/scripts/x"):
            self.put(rel, "the checkout's own", self.repo, 0o755)
        self.put(".config/hypr/scripts/x", "the live one")
        self.put("fill/.local/bin/nightdrive", "made up", self.tmp, 0o755)
        self.put("fill/.local/bin/claude", "made up", self.tmp, 0o755)
        self.put("fill/.config/hypr/scripts/x", "made up", self.tmp)
        before = snapshot(self.repo)
        _, home, _ = self.make(".config/hypr", ".config", fill=os.path.join(self.tmp, "fill"))
        self.assertEqual(snapshot(self.repo), before)
        with open(os.path.join(home, ".config/hypr/scripts/x")) as f:
            self.assertEqual(f.read(), "the checkout's own")
        with open(os.path.join(home, ".local/bin/nightdrive")) as f:
            self.assertEqual(f.read(), "made up")
        with open(os.path.join(home, ".local/bin/claude")) as f:
            self.assertEqual(f.read(), th.STAND_IN)

    def test_no_live_runs_nor_the_real_claude(self):
        self.put(".local/state/nightdrive/tasks/runs/s.pid", "1")
        self.put(".local/state/nightdrive/tasks/runs/s.jsonl", "{}")
        self.put(".local/bin/claude", "the real one", mode=0o755)
        _, home, env = self.make(".local")
        self.assertEqual(os.listdir(os.path.join(home, ".local/state/nightdrive/tasks/runs")), ["s.jsonl"])
        for n in th.REFUSED:
            self.assertEqual(subprocess.run([n], env=env, capture_output=True).returncode, 1, n)

    def test_a_signal_while_copying_leaves_nothing(self):
        noted = []
        with mock.patch.object(th, "commands", side_effect=SystemExit(143)), self.assertRaises(SystemExit):
            th.make([".local/state"], None, self.env, self.repo, made=noted.append)
        self.assertEqual(len(noted), 1)
        self.assertFalse(os.path.exists(noted[0]))

    def test_fill_from_under_a_never_copied_folder(self):
        self.put(".claude/jobs/1/fill/a.txt", "made up")
        os.symlink(os.path.join(self.home, ".ssh"), os.path.join(self.home, ".claude/jobs/1/fill/keys"))
        _, home, _ = self.make(fill=os.path.join(self.home, ".claude/jobs/1/fill"))
        self.assertTrue(self.has(home, "a.txt"))
        self.assertFalse(self.has(home, "keys"))
        self.assertRaises(th.HomeRefused, self.make, fill=self.home)

    def test_fill(self):
        self.put("fill/.local/share/nightdrive/inbox/m.json", "made up", self.tmp)
        _, home, _ = self.make(fill=os.path.join(self.tmp, "fill"))
        self.assertTrue(self.has(home, ".local/share/nightdrive/inbox/m.json"))

    @unittest.skipUnless(shutil.which("fc-list"), "needs fontconfig")
    def test_the_users_fonts(self):
        fonts = [f for f in subprocess.run(["fc-list", "-f", "%{file}\n"], capture_output=True, text=True)
                 .stdout.splitlines() if f.endswith((".ttf", ".otf"))]
        if not fonts:
            self.skipTest("no fonts")
        mine = os.path.join(self.home, ".local/share/fonts/mine.ttf")
        os.makedirs(os.path.dirname(mine))
        shutil.copy(fonts[0], mine)
        _, _, env = self.make()
        self.assertIn(mine, subprocess.run(["fc-list", "-f", "%{file}\n"], env=env, capture_output=True, text=True).stdout)

    @unittest.skipUnless(ctypes.util.find_library("asound"), "needs libasound (alsa-lib)")
    def test_no_midi_device_or_sound_card(self):
        # Studio's engine in a test window put the user's Launchkey in DAW mode and took it out again (#5294). The
        # sequencer and the cards are looked up in ALSA's configuration, whatever /dev/snd has: a CI machine has none,
        # so it's the names that are asked for, and the sequencer opened as Studio's midir opens it
        root, _, env = self.make(ALSA_CONFIG_PATH="/usr/share/alsa/alsa.conf")
        self.assertTrue(env["ALSA_CONFIG_PATH"].startswith(root + "/"))
        got = subprocess.run([sys.executable, "-I", "-c", ALSA_PROBE], env=env, capture_output=True, text=True)
        self.assertEqual(got.stdout.split(), ["seq-refused", "absent", "absent", "absent", "absent"], got.stderr)
        if os.path.isfile("/usr/share/alsa/alsa.conf"):     # the probe would find them on the desk
            got = subprocess.run([sys.executable, "-I", "-c", ALSA_PROBE], env={**env, "ALSA_CONFIG_PATH": ""},
                                 capture_output=True, text=True)
            self.assertEqual(got.stdout.split()[1:], ["found"] * 4, got.stderr)

    def test_removes_only_its_own(self):
        th.remove(self.home)
        link = os.path.join(self.tmp, th.PREFIX + "link")
        os.symlink(self.home, link)
        th.remove(link)
        self.assertTrue(os.path.exists(os.path.join(self.home, DRAFT)))


if __name__ == "__main__":
    unittest.main()
