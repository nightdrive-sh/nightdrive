#!/usr/bin/env python3
"""Studio was Soundlane until 0.7 (#5274): soundlane_move.py moves what the preview left over once, and nightstudio
installs Studio where Soundlane was installed. All in a throwaway home with a made-up /proc, so no window on the desk is
asked to quit."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent
MOVE = PLUGIN / "soundlane_move.py"
MACHINE = "testbox"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.proc = self.root / "proc"
        self.proc.mkdir()
        self.fake = self.root / "fakebin"
        self.fake.mkdir()
        self.songs = self.home / "Music/Studio"
        self.old = self.home / "Music/Soundlane"
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("XDG_", "STUDIO_", "SOUNDLANE_", "NIGHTDRIVE_", "DBUS_"))}
        self.env.update(HOME=str(self.home), PATH=f"{self.fake}:{os.environ['PATH']}", STUDIO_SONGS=str(self.songs),
                        SOUNDLANE_MOVE_PROC=str(self.proc), NIGHTDRIVE_HOST=MACHINE)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, text=""):
        p = self.home / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def run_move(self, cmd):
        return subprocess.run(["python3", "-I", str(MOVE), cmd], env=self.env, capture_output=True, text=True,
                              timeout=30)

    def settings(self, rel):
        return json.loads((self.home / ".config/nightdrive/settings" / rel).read_text())


class Move(Base):
    def test_nothing_left_is_not_pending(self):
        self.assertEqual(self.run_move("pending").returncode, 1)
        r = self.run_move("move")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertFalse(self.songs.exists())

    def test_songs_soundfonts_and_entry_move_over(self):
        self.put("Music/Soundlane/First song.soundlane", '{"name": "First song"}')
        self.put("Music/Soundlane/First song.wav", "RIFF")
        self.put(".local/share/soundlane/engine.tree", "abc\n")
        self.put(".local/share/soundlane/soundfonts/GeneralUser.sf2", "sf2")
        self.put(".local/share/applications/soundlane.desktop", "[Desktop Entry]\n")
        self.assertEqual(self.run_move("pending").returncode, 0)
        r = self.run_move("move")
        self.assertEqual(r.returncode, 0, r.stderr)     # not installed: nothing to build
        self.assertEqual((self.songs / "First song.studio").read_text(), '{"name": "First song"}')
        self.assertTrue((self.songs / "First song.wav").exists())
        self.assertFalse(self.old.exists())
        self.assertTrue((self.home / ".local/share/nightdrive/studio/soundfonts/GeneralUser.sf2").exists())
        self.assertFalse((self.home / ".local/share/soundlane").exists())
        self.assertFalse((self.home / ".local/share/applications/soundlane.desktop").exists())
        self.assertEqual(self.run_move("pending").returncode, 1)

    def test_a_name_studio_has_already_gets_another(self):
        # Studio's own demo song, written when it opened before the move, beside the preview's of the same name
        self.put("Music/Soundlane/First song.soundlane", "old")
        self.put("Music/Soundlane/Other.soundlane", "other")
        self.put("Music/Studio/First song.studio", "new")
        self.put("Music/Studio/First song (Soundlane).studio", "older")
        r = self.run_move("move")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.songs / "First song.studio").read_text(), "new")
        self.assertEqual((self.songs / "First song (Soundlane).studio").read_text(), "older")
        self.assertEqual((self.songs / "First song (Soundlane 2).studio").read_text(), "old")
        self.assertEqual((self.songs / "Other.studio").read_text(), "other")
        self.assertFalse(self.old.exists())
        self.assertEqual(self.run_move("pending").returncode, 1)

    def test_installed_asks_for_studio_and_finish_takes_the_old_engine(self):
        engine = self.put(".local/bin/soundlane-engine", "#!/bin/sh\n")
        self.assertEqual(self.run_move("move").returncode, 3)
        self.assertTrue(engine.exists())                # until Studio's is built
        self.assertEqual(self.run_move("pending").returncode, 0)
        self.assertEqual(self.run_move("finish").returncode, 0)
        self.assertFalse(engine.exists())
        self.assertEqual(self.run_move("pending").returncode, 1)

    def test_settings_name_studio(self):
        self.put(".config/nightdrive/settings/plugins.json", json.dumps({"soundlane": "off", "keyd": "off"}))
        self.put(".config/nightdrive/settings/programs.json",
                 json.dumps({"plugin:soundlane": {}, "dnf:htop": {}, "removed:plugin:soundlane": {}}))
        self.put(f".config/nightdrive/settings/machines/{MACHINE}/programs.json", json.dumps({"plugin:soundlane": None}))
        self.assertEqual(self.run_move("pending").returncode, 0)
        r = self.run_move("move")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.settings("plugins.json"), {"studio": "off", "keyd": "off"})
        self.assertEqual(self.settings("programs.json"),
                         {"plugin:studio": {}, "dnf:htop": {}, "removed:plugin:studio": {}})
        self.assertEqual(self.settings(f"machines/{MACHINE}/programs.json"), {"plugin:studio": None})
        self.assertEqual(self.run_move("pending").returncode, 1)

    def test_launcher_choice_and_hyper_key_follow(self):
        self.put(".config/nightdrive/settings/apps.json", json.dumps({"soundlane.desktop": "hidden", "deck.desktop": "shown"}))
        self.put(".config/nightdrive/settings/app-keys.json", json.dumps({"M": "soundlane.desktop", "N": "nightdrive-notes.desktop"}))
        self.assertEqual(self.run_move("pending").returncode, 0)
        r = self.run_move("move")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.settings("apps.json"), {"nightstudio.desktop": "hidden", "deck.desktop": "shown"})
        self.assertEqual(self.settings("app-keys.json"), {"M": "nightstudio.desktop", "N": "nightdrive-notes.desktop"})
        self.assertEqual(self.run_move("pending").returncode, 1)

    def window(self, app):
        """A Soundlane window as /proc shows it, running app; its process not this test's child, so it is gone once
        ended (the fake qs ends it, as its quit would)."""
        pid = int(subprocess.run(["bash", "-c", "sleep 60 >/dev/null 2>&1 & echo $!"], capture_output=True,
                                 text=True).stdout)
        self.addCleanup(subprocess.run, ["kill", str(pid)], capture_output=True)
        (self.proc / str(pid)).mkdir()
        (self.proc / str(pid) / "cmdline").write_bytes(b"/usr/bin/qs\0-p\0" + os.fsencode(app) + b"\0")
        return pid

    def fake_qs(self, quits=True):
        calls = self.root / "qs-calls"
        (self.fake / "qs").write_text(f"#!/bin/sh\necho \"$*\" >> '{calls}'\n" + ('kill "$3"\n' if quits else ""))
        (self.fake / "qs").chmod(0o755)
        return calls

    def test_an_open_window_is_asked_to_quit_first(self):
        pid = self.window(str(PLUGIN.parent / "soundlane/app"))
        calls = self.fake_qs()
        self.put("Music/Soundlane/Tune.soundlane", "{}")
        r = self.run_move("move")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls.read_text().strip(), f"ipc --pid {pid} call leave quit")
        self.assertTrue((self.songs / "Tune.studio").exists())

    def test_another_checkouts_window_is_left_alone(self):
        pid = self.window("/elsewhere/dotfiles-old/plugins/soundlane/app")
        calls = self.fake_qs()
        r = self.run_move("move")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(calls.exists())
        self.assertTrue(subprocess.run(["kill", "-0", str(pid)]).returncode == 0)

    def test_a_window_that_stays_open_moves_nothing(self):
        # Neither its quit nor SIGTERM ends it (a stand-in that ignores TERM): its songs stay until the next run
        pid = int(subprocess.run(["bash", "-c", "(trap '' TERM; exec sleep 60) >/dev/null 2>&1 & echo $!"],
                                 capture_output=True, text=True).stdout)
        self.addCleanup(subprocess.run, ["kill", "-9", str(pid)], capture_output=True)
        (self.proc / str(pid)).mkdir()
        (self.proc / str(pid) / "cmdline").write_bytes(
            b"/usr/bin/qs\0-p\0" + os.fsencode(str(PLUGIN.parent / "soundlane/app")) + b"\0")
        self.fake_qs(quits=False)
        self.put("Music/Soundlane/Tune.soundlane", "{}")
        r = subprocess.run(["python3", "-I", "-c", "import sys; sys.argv[0] = 'x'; sys.path.insert(0, %r);"
                            "import soundlane_move as m; m.QUIT_WAIT = m.TERM_WAIT = 0.3; sys.exit(m.main(['move']))"
                            % str(PLUGIN)], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("didn't close", r.stderr)
        self.assertTrue((self.old / "Tune.soundlane").exists())
        self.assertFalse(self.songs.exists())


class Install(Base):
    """nightstudio update where Soundlane was installed: Studio is built and put in the apps, the old engine goes. A copy
    of the plugin in a git repo of its own, as the build writes into engine/target; a fake cargo."""

    def setUp(self):
        super().setUp()
        plugin = self.root / "dotfiles/plugins/studio"
        for d in ("bin", "app/kit", "engine", "share"):
            (plugin / d).mkdir(parents=True)
        shutil.copy(PLUGIN / "bin/nightstudio", plugin / "bin/nightstudio")
        shutil.copy(MOVE, plugin / "soundlane_move.py")
        shutil.copy((PLUGIN / "app/kit/app.sh").resolve(), plugin / "app/kit/app.sh")
        for f in ("nightstudio.desktop", "nightstudio.svg"):
            shutil.copy(PLUGIN / "share" / f, plugin / "share" / f)
        (plugin / "engine/Cargo.toml").write_text("[package]\n")
        git = ["git", "-C", str(plugin), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(git + ["init", "-q"], check=True)
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "x"], check=True)
        self.cmd = plugin / "bin/nightstudio"
        (self.fake / "cargo").write_text("#!/bin/sh\nmkdir -p target/release && printf '#!/bin/sh\\n' > "
                                         "target/release/nightstudio-engine && chmod +x target/release/nightstudio-engine\n")
        (self.fake / "qs").write_text("#!/bin/sh\nexit 1\n")     # no window of Studio's open
        for f in self.fake.iterdir():
            f.chmod(0o755)

    def test_update_installs_studio_in_soundlanes_place(self):
        self.put(".local/bin/soundlane-engine", "#!/bin/sh\n").chmod(0o755)
        self.put(".local/share/applications/soundlane.desktop", "[Desktop Entry]\n")
        self.put("Music/Soundlane/Loop.soundlane", "{}")
        r = subprocess.run([str(self.cmd), "update"], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.access(self.home / ".local/bin/nightstudio-engine", os.X_OK))
        entry = (self.home / ".local/share/applications/nightstudio.desktop").read_text()
        self.assertIn(f"Exec={self.home}/.local/bin/nightstudio", entry)
        self.assertIn("Icon=nightstudio", entry)
        self.assertTrue((self.home / ".local/share/icons/hicolor/scalable/apps/nightstudio.svg").exists())
        self.assertFalse((self.home / ".local/bin/soundlane-engine").exists())
        self.assertFalse((self.home / ".local/share/applications/soundlane.desktop").exists())
        self.assertTrue((self.songs / "Loop.studio").exists())
        # Once: the next update finds nothing to move and the engine up to date
        r = subprocess.run([str(self.cmd), "update"], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "up to date")

    def test_the_old_build_left_in_the_checkout_goes(self):
        old = self.root / "dotfiles/plugins/soundlane"
        (old / "engine/target/release").mkdir(parents=True)
        (old / "engine/target/release/soundlane-engine").write_text("")
        self.assertEqual(subprocess.run(["python3", "-I", str(self.cmd.parents[1] / "soundlane_move.py"), "pending"],
                                        env=self.env).returncode, 0)
        r = subprocess.run([str(self.cmd), "update"], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(old.exists())

    def test_an_old_checkouts_plugin_stays(self):
        # A branch from before the rename has the folder in git (plugin.conf): nothing of it is touched
        old = self.root / "dotfiles/plugins/soundlane"
        (old / "engine/target").mkdir(parents=True)
        (old / "plugin.conf").write_text("name=Soundlane\n")
        r = subprocess.run([str(self.cmd), "update"], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((old / "engine/target").is_dir())

    def test_not_installed_builds_nothing(self):
        self.put("Music/Soundlane/Loop.soundlane", "{}")
        r = subprocess.run([str(self.cmd), "update"], env=self.env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.songs / "Loop.studio").exists())
        self.assertFalse((self.home / ".local/bin/nightstudio-engine").exists())


if __name__ == "__main__":
    unittest.main()
