#!/usr/bin/env python3
"""The FPS cap and MangoHud in a game's launch options (games_options.py, #6044): `.github/ci/check.py --test
config/hypr/scripts/games_options_test.py`."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import games_options as go  # noqa: E402

CAP = 'DXVK_CONFIG="dxgi.maxFrameRate=60;d3d9.maxFrameRate=60" DXVK_FRAME_RATE=60 VKD3D_FRAME_RATE=60 '


class Options(unittest.TestCase):
    def test_from_nothing_and_back(self):
        for fps, hud, windows, line in (
                (60, False, True, CAP + "%command%"), (0, True, True, "mangohud %command%"),
                (60, True, True, CAP + "mangohud %command%"),
                (60, False, False, "MANGOHUD_CONFIG=read_cfg,fps_limit=60,no_display mangohud %command%"),
                (60, True, False, "MANGOHUD_CONFIG=read_cfg,fps_limit=60 mangohud %command%"), (0, False, True, "")):
            with self.subTest(line):
                self.assertEqual(go.write("", fps, hud, windows), line)
                self.assertEqual(go.read(line), {"fps": fps, "mangohud": hud})
                self.assertEqual(go.write(line, 0, False, windows), "")
                self.assertEqual(go.write(line, fps, hud, windows), line, "the same again changes nothing")

    def test_what_the_user_wrote_stays(self):
        for own in ("-novid -w 1920", "gamemoderun %command% -novid", "PROTON_LOG=1 %command%",
                    'env A="x y" gamemoderun %command% --skip', "cd /tmp; B='1 ;2' %command%", "a && b | c %command% -x",
                    'WINEDLLOVERRIDES="dxgi=n,b" %command%'):
            for windows in (True, False):
                with self.subTest(own, windows=windows):
                    line = go.write(own, 60, True, windows)
                    self.assertEqual(go.read(line), {"fps": 60, "mangohud": True})
                    self.assertEqual(go.write(line, 0, False, windows), own)

    def test_places(self):
        self.assertEqual(go.write("-novid", 60, False, True), CAP + "%command% -novid")
        self.assertEqual(go.write("gamemoderun %command%", 60, True, True), CAP + "gamemoderun mangohud %command%")
        self.assertEqual(go.write("cd /x; A=1 %command%", 60, False, True), f"cd /x; {CAP}A=1 %command%")
        self.assertEqual(go.write("env A=1 %command%", 60, False, True), f"{CAP}env A=1 %command%")
        self.assertEqual(go.write("env -u LD_PRELOAD %command%", 60, False, True), f"{CAP}env -u LD_PRELOAD %command%")

    def test_the_shell_reads_them_so(self):
        """The line is run by a shell: a setting after a program's name would be the program's argument."""
        import subprocess
        for own in ("", "env A=1 %command%", "env -u B %command%", "true; A=1 %command%", "-x"):
            line = go.write(own, 60, False, True)
            game = "sh -c 'echo $DXVK_FRAME_RATE $VKD3D_FRAME_RATE $DXVK_CONFIG'"
            got = subprocess.run(["sh", "-c", line.replace("%command%", game)], capture_output=True, text=True)
            self.assertEqual(got.stdout, "60 60 dxgi.maxFrameRate=60;d3d9.maxFrameRate=60\n", line)

    def test_the_users_own_cap_and_overlay_are_seen(self):
        for line, want in (("DXVK_FRAME_RATE=45 %command%", (45, False)), ("MANGOHUD=1 %command%", (0, True)),
                           ("MANGOHUD_CONFIG=fps_limit=72,position=top-right mangohud %command%", (72, True)),
                           ("MANGOHUD_CONFIG=fps_limit=72 %command%", (0, False)),
                           ('DXVK_CONFIG="dxgi.syncInterval = 0; dxgi.maxFrameRate = 72" %command%', (72, False)),
                           ("DXVK_CONFIG=dxgi.maxFrameRate=-1 %command%", (0, False)),
                           ("DXVK_FRAME_RATE=x %command%", (0, False)), ("%command% mangohud", (0, False)),
                           ("DXVK_FRAME_RATE=60 other; %command%", (0, False))):
            self.assertEqual(tuple(go.read(line).values()), want, line)
        self.assertEqual(go.write("MANGOHUD_CONFIG=fps_limit=72,position=top-right mangohud %command%", 60, True, True),
                         CAP + "MANGOHUD_CONFIG=position=top-right mangohud %command%")
        self.assertEqual(go.write("DXVK_FRAME_RATE=60 %command%", 60, False, True), CAP + "%command%", "Proton 11 needs more")
        self.assertEqual(go.write("MANGOHUD=1 %command%", 0, False, True), "")

    def test_the_users_parts_of_the_lists_stay(self):
        dxvk, hud = 'DXVK_CONFIG="dxgi.syncInterval = 0"', 'MANGOHUD_CONFIG="font_size=30,custom_text=a b"'
        line = f"{dxvk} {hud} %command%"
        for windows in (True, False):
            new = go.write(line, 60, True, windows)
            for part in ("dxgi.syncInterval = 0", "font_size=30", "custom_text=a b"):
                self.assertIn(part, new)
            self.assertEqual(go.read(new), {"fps": 60, "mangohud": True})
            self.assertEqual(go.write(new, 0, False, windows), line)

    def test_a_cap_a_linux_game_would_not_hear(self):
        self.assertIn("fps_limit=60", go.write(CAP + "%command%", 60, False, False))

    def test_lines_that_cant_be_changed_safely(self):
        for line in ("mangohud --dlsym %command%", """MANGOHUD_CONFIG='custom_text="a b",fps_limit=30' mangohud %command%""",
                     'MANGOHUD_CONFIG="cpu_temp,custom_text=\\"hi\\"" %command%', 'DXVK_CONFIG="$MINE" %command%',
                     "if true; then %command%; fi", "env -i %command%", 'DXVK_CONFIG="a=1" DXVK_CONFIG="b=2" %command%', "( %command% )", "exec %command%"):
            for fps, hud in ((60, False), (0, not go.read(line)["mangohud"])):
                with self.subTest(line, fps=fps), self.assertRaises(ValueError):
                    go.write(line, fps, hud, True)

    def test_command_in_quotes(self):
        line = 'bash -c "%command% -x"'
        self.assertEqual(go.read(line), {"fps": 0, "mangohud": False})
        self.assertEqual(go.write(line, 0, False, True), line)
        with self.assertRaises(ValueError):
            go.write(line, 60, False, True)


if __name__ == "__main__":
    unittest.main()
