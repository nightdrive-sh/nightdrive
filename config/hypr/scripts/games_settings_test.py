#!/usr/bin/env python3
"""A game's settings in Steam's files (games_settings.py, steam_tools.py, #6044): `.github/ci/check.py --test
config/hypr/scripts/games_settings_test.py`. A made-up Steam in a throwaway home: its files as Steam writes them, whether
it runs is a word here, and no Steam or game starts."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import games_library as gl  # noqa: E402
import games_settings as gs  # noqa: E402
import steam_tools  # noqa: E402
from steam_appinfo_test import build, write_split  # noqa: E402

LOCAL = ('"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n\t\t\t\t"apps"\n\t\t\t\t{\n'
         '\t\t\t\t\t"10"\n\t\t\t\t\t{\n\t\t\t\t\t\t"LastPlayed"\t\t"5"\n\t\t\t\t\t}\n'
         '\t\t\t\t\t"20"\n\t\t\t\t\t{\n\t\t\t\t\t\t"LaunchOptions"\t\t"gamemoderun %command% -novid"\n\t\t\t\t\t}\n'
         '\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n')
# No CompatToolMapping yet, as where nobody has forced a Proton
CONFIG = ('"InstallConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n\t\t\t\t"Rate"\t\t"0"\n'
          '\t\t\t}\n\t\t}\n\t}\n}\n')
APPINFO = {
    "10": {"common": {"name": "Win Game", "type": "Game", "oslist": "windows"}},
    "20": {"common": {"name": "Linux Game", "type": "Game", "oslist": "windows,linux"}},
    "891390": {"common": {"name": "SteamPlay 2.0 Manifests", "type": "Config"}, "extended": {"compat_tools": {
        "proton_experimental": {"appid": 1493710, "display_name": "Proton Experimental", "from_oslist": "windows",
                                "aliases": "proton-experimental"},
        "proton_9": {"appid": 2805730, "display_name": "Proton 9.0-4", "from_oslist": "windows"},
        "sniper": {"appid": 1628350, "display_name": "Steam Linux Runtime 3.0", "from_oslist": "linux"}}}}}


def manifest(appid, name, flags=4):
    return f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{name}"\n\t"StateFlags"\t\t"{flags}"\n}}\n'


class Steam(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        self.root = os.path.join(self.home, "Steam")
        self.write("config/config.vdf", CONFIG)
        self.write("config/loginusers.vdf", f'"users"\n{{\n\t"{gl.STEAMID64_BASE + 7}"\n\t{{\n\t\t"MostRecent"\t\t"1"\n\t}}\n}}\n')
        self.write("userdata/7/config/localconfig.vdf", LOCAL)
        for appid, name in ((10, "Win Game"), (20, "Linux Game"), (1493710, "Proton Experimental")):
            self.write(f"steamapps/appmanifest_{appid}.acf", manifest(appid, name))
        self.write("steamapps/appmanifest_2805730.acf", manifest(2805730, "Proton 9.0", 1026))
        self.write("compatibilitytools.d/GE/compatibilitytool.vdf", '"compatibilitytools"\n{\n"compat_tools"\n{\n"GE-Proton11-2"\n{\n'
                   '"display_name" "GE-Proton11-2"\n"from_oslist" "windows"\n"to_oslist" "linux"\n}\n}\n}\n')
        write_split(os.path.join(self.root, "appcache/appinfo"), APPINFO)
        self.runs, self.hud, self.machine, self.told, self.playing = False, True, "x86_64", [], set()
        which = gs.shutil.which
        for target, name, new in (
                (gl, "HOME", self.home), (gl, "STEAM_ROOTS", (self.root,)), (gl, "desktop_games", list), (steam_tools, "CUSTOM", ()),
                (gs.steamlog, "steam_runs", lambda: self.runs), (gs.steamlog, "running", lambda root: self.playing),
                (gs, "notify", lambda *a: self.told.append(a[0])),
                (gs.platform, "machine", lambda: self.machine),
                (gs.shutil, "which", lambda c: ("/usr/bin/mangohud" if self.hud else None) if c == "mangohud" else which(c))):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)
        # apply()'s default was bound to the real one
        p = mock.patch.object(gs.apply, "__defaults__", (None, lambda: self.runs))
        p.start()
        self.addCleanup(p.stop)
        env = mock.patch.dict(os.environ, {"XDG_STATE_HOME": f"{self.home}/state", "XDG_CACHE_HOME": f"{self.home}/cache"})
        env.start()
        self.addCleanup(env.stop)

    def write(self, path, text):
        path = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def text(self, path):
        with open(os.path.join(self.root, path), encoding="utf-8") as f:
            return f.read()

    def local(self):
        return self.text("userdata/7/config/localconfig.vdf")

    def config(self):
        return self.text("config/config.vdf")

    def run_it(self, *args, fails=""):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = gs.main(list(args), True, gl.all_games())
        self.assertEqual(status, 1 if fails else 0, err.getvalue())
        self.assertIn(fails, err.getvalue())
        return None if fails else json.loads(out.getvalue())

    def test_as_it_is(self):
        now = self.run_it("steam:10")
        self.assertEqual([p["label"] for p in now["proton"]["choices"]], ["Steam's choice", "Proton Experimental", "GE-Proton11-2"],
                         "the installed ones")
        self.assertTrue(now["default"])
        self.assertEqual(self.run_it("linux game")["options"], "gamemoderun %command% -novid")
        self.assertEqual((self.local(), self.config()), (LOCAL, CONFIG))

    def test_each_set_and_put_back(self):
        for want, back in ((["proton=proton_experimental"], ["proton=default"]), (["fps=60"], ["fps=off"]),
                           (["mangohud=on"], ["mangohud=off"]), (["options=-novid"], ["options="]),
                           (["proton=GE-Proton11-2", "fps=40", "mangohud=on"], ["reset"])):
            with self.subTest(want):
                now = self.run_it("steam:10", *want)
                self.assertFalse(now["default"] or now["waiting"])
                self.assertNotEqual((self.local(), self.config()), (LOCAL, CONFIG))
                self.assertTrue(self.run_it("steam:10", *back)["default"])
                self.assertEqual(self.local(), LOCAL)
        self.assertEqual(gl.parse_vdf(self.config())["InstallConfigStore"]["Software"]["Valve"]["Steam"],
                         {"Rate": "0", "CompatToolMapping": {}})

    def test_as_steam_writes_them(self):
        self.run_it("steam:10", "proton=Proton Experimental", "fps=60", "mangohud=on")
        self.assertIn('\t\t\t\t"CompatToolMapping"\n\t\t\t\t{\n\t\t\t\t\t"10"\n\t\t\t\t\t{\n\t\t\t\t\t\t"name"\t\t"proton_experimental"\n'
                      '\t\t\t\t\t\t"config"\t\t""\n\t\t\t\t\t\t"priority"\t\t"250"\n', self.config())
        self.assertIn('"LaunchOptions"\t\t"DXVK_CONFIG=\\"dxgi.maxFrameRate=60;d3d9.maxFrameRate=60\\" DXVK_FRAME_RATE=60 VKD3D_FRAME_RATE=60 mangohud %command%"', self.local())

    def undo(self, appid, was, now, fails=""):
        """The tool's undo as config/mcp fills it: from what `before` read, and what the change printed"""
        with open(os.path.join(os.path.dirname(gs.__file__), "../../mcp/tools/apps-files.json"), encoding="utf-8") as f:
            undo = next(t for t in json.load(f)["tools"] if t["name"] == "games_settings_set")["undo"]
        values = {**now, **was}
        return self.run_it(*(w.format(**values) for w in undo[3:]), fails=fails)

    def test_claudes_undo(self):
        self.write("config/config.vdf", CONFIG.replace('\t\t\t\t"Rate"', '\t\t\t\t"CompatToolMapping"\n\t\t\t\t{\n\t\t\t\t\t"20"\n\t\t\t\t\t{\n'
                   '\t\t\t\t\t\t"name"\t\t"sniper"\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t\t"Rate"'))
        self.write("userdata/7/config/localconfig.vdf", LOCAL.replace("%command% -novid", "%command%\\t-novid"))
        local = self.local()
        was = self.run_it("steam:20")
        now = self.run_it("steam:20", "fps=60", "proton=proton_experimental")
        back = self.undo("20", was, now)
        self.assertEqual((back["tool"], self.local()), ("sniper", local), "a tool and a line that can't be chosen, back all the same")

    def test_an_undo_leaves_what_has_changed_since(self):
        was = self.run_it("steam:20")
        now = self.run_it("steam:20", "proton=proton_experimental")
        self.run_it("steam:20", "options=-mine")
        self.assertEqual(self.undo("20", was, now)["options"], "-mine", "Claude hadn't touched them")
        now = self.run_it("steam:20", "fps=60")
        self.run_it("steam:20", "options=-other")
        self.undo("20", was, now, fails="changed since")
        self.assertEqual(self.run_it("steam:20")["options"], "-other")

    def test_a_line_edited_from_an_older_one(self):
        self.run_it("steam:20", "options=x", "from=older", fails="changed in Steam meanwhile")
        self.assertEqual(self.local(), LOCAL)
        self.assertEqual(self.run_it("steam:20", "options=-x", "from=gamemoderun %command% -novid")["options"], "-x")

    def test_the_users_own_options_stay(self):
        self.run_it("steam:20", "fps=60")
        self.assertEqual(self.run_it("steam:20")["options"],
                         "MANGOHUD_CONFIG=read_cfg,fps_limit=60,no_display gamemoderun mangohud %command% -novid")
        now = self.run_it("steam:20", "proton=proton_experimental")
        self.assertEqual((now["options"], now["fps"]["value"]),
                         ('DXVK_CONFIG="dxgi.maxFrameRate=60;d3d9.maxFrameRate=60" DXVK_FRAME_RATE=60 VKD3D_FRAME_RATE=60 '
                          "gamemoderun %command% -novid", 60), "the cap goes with it")
        self.run_it("steam:20", "proton=default", "fps=off")
        self.assertEqual(self.local(), LOCAL)

    def test_steam_runs(self):
        self.runs = True
        now = self.run_it("steam:10", "fps=60", "proton=proton_experimental")
        self.assertTrue(now["waiting"] and now["steam_runs"])
        self.assertEqual((now["fps"]["value"], now["proton"]["value"]), (60, "proton_experimental"))
        self.assertEqual((self.local(), self.config()), (LOCAL, CONFIG), "Steam would write it over")
        self.assertFalse(self.run_it("steam:10", "reset")["waiting"], "back as it was: nothing waits")
        self.run_it("steam:10", "fps=60")
        self.run_it("steam:10", "fps=90")
        gs.look()
        self.assertEqual(self.local(), LOCAL)
        self.runs = False
        gs.look()
        self.assertIn("DXVK_FRAME_RATE=90", self.local())
        self.assertFalse(os.path.exists(gs.state_file()))
        self.assertEqual(self.told, [])

    def test_changed_in_steam_meanwhile(self):
        self.runs = True
        self.run_it("steam:20", "options=-mine", "proton=proton_experimental")
        self.write("userdata/7/config/localconfig.vdf", LOCAL.replace("-novid", "-steams"))
        self.runs = False
        now = self.run_it("steam:20")
        self.assertEqual((now["options"], now["proton"]["value"]), ("gamemoderun %command% -steams", "proton_experimental"))
        self.assertEqual(self.told, ["Linux Game: Steam's launch options kept"])

    def test_a_newer_choice_after_steams(self):
        """Steam's own change shows, and what is picked after it is the newest"""
        self.runs = True
        self.run_it("steam:20", "options=-one")
        self.write("userdata/7/config/localconfig.vdf", LOCAL.replace("-novid", "-steams"))
        self.assertIn("-steams", self.run_it("steam:20")["options"])
        self.assertEqual(self.told, ["Linux Game: Steam's launch options kept"])
        self.run_it("steam:20", "options=-two")
        self.runs = False
        self.assertEqual(self.run_it("steam:20")["options"], "-two")
        self.assertIn('"-two"', self.local())

    def test_a_start_takes_them_in(self):
        game, asked = gl.find("steam:10"), []

        def shutdown(argv, **kw):
            asked.append(argv[1:])
            self.runs = False
        with mock.patch.object(gs.subprocess, "run", shutdown):
            self.runs = True
            self.assertFalse(gs.before_launch(game), "nothing waits: Steam is left alone")
            self.run_it("steam:10", "fps=60")
            self.assertFalse(gs.before_launch(gl.find("steam:20")), "another game's")
            self.playing = {"20"}
            self.assertFalse(gs.before_launch(game), "a game runs")
            self.playing = set()
            self.assertTrue(gs.before_launch(game))
            self.assertEqual((asked, self.local()), ([], LOCAL))
            gs.restart_and(game, "steam", lambda: asked.append("start"))
        self.assertEqual(asked, [["-shutdown"], "start"])
        self.assertIn("DXVK_FRAME_RATE=60", self.local())

    def test_steam_that_doesnt_quit(self):
        self.runs = True
        self.run_it("steam:10", "fps=60")
        with mock.patch.object(gs.subprocess, "run"), mock.patch.object(gs, "QUITS", 0):
            gs.restart_and(gl.find("steam:10"), "steam", lambda: self.fail("it would start with the old ones"))
        self.assertEqual((self.local(), len(gs.waiting()), self.told[-1]), (LOCAL, 1, "Win Game wasn't started"))

    def test_the_command_starts_it_apart(self):
        """The launch itself, as Games and Claude ask for it: back at once, the restart in a process of its own"""
        import importlib.machinery
        import importlib.util
        path = os.path.join(os.path.dirname(gs.__file__), "games")
        loader = importlib.machinery.SourceFileLoader("games_cmd", path)
        cmd = importlib.util.module_from_spec(importlib.util.spec_from_loader("games_cmd", loader))
        loader.exec_module(cmd)
        ran = []
        with mock.patch.object(cmd, "detach", ran.append), mock.patch.object(cmd, "switch_to", lambda g: False), \
                mock.patch.object(cmd, "notify"), mock.patch.object(gs.shutil, "which", lambda c: "/usr/bin/" + c):
            self.runs = True
            self.run_it("steam:10", "fps=60")
            cmd.launch(gl.find("steam:10"))
            cmd.launch(gl.find("steam:20"))
        self.assertEqual([r[1:] for r in ran], [["restart-steam-and-launch", "steam:10"], ["steam://rungameid/20"]])

    def test_a_file_that_isnt_as_known(self):
        for runs in (False, True):
            self.runs = runs
            self.write("config/config.vdf", CONFIG[:-2])
            self.run_it("steam:10", "fps=60", "proton=proton_experimental", fails="nothing was changed")
            self.assertEqual((self.local(), gs.waiting()), (LOCAL, []), "neither of the two")
        self.write("config/config.vdf", CONFIG)
        self.run_it("steam:10", "proton=proton_experimental", "fps=60")
        self.write("config/config.vdf", CONFIG[:-2])
        self.runs = False
        self.assertIn("proton_experimental", self.run_it("steam:10")["tool"])
        self.assertIn("DXVK", self.local(), "the other file's isn't held up")
        self.assertFalse(gs.before_launch(gl.find("steam:10")))
        self.assertEqual((self.config(), gs.waiting()), (CONFIG[:-2], []), "the game starts all the same")
        self.assertIn("starts with the settings from before", self.told[-1])

    def test_an_account_gone_from_here_holds_nothing_up(self):
        self.runs = True
        self.run_it("steam:10", "fps=60")
        gs.keep([dict(c, user="8") for c in gs.waiting()])
        self.runs = False
        self.run_it("steam:20", "fps=60")
        self.assertIn("fps_limit=60", self.local())
        self.assertEqual((gs.waiting(), len(self.told)), ([], 1))

    def test_a_file_cut_short_drops_nothing(self):
        """By a crash of Steam's: that the value isn't in it tells nothing"""
        path = "userdata/7/config/localconfig.vdf"
        self.runs = True
        self.run_it("steam:20", "options=")
        for text in ("", LOCAL[:90], None):
            if text is None:
                os.unlink(os.path.join(self.root, path))
            else:
                self.write(path, text)
            gs.look()
            self.assertEqual((len(gs.waiting()), self.told), (1, []))
        self.write(path, LOCAL)
        self.runs = False
        gs.look()
        self.assertNotIn("gamemoderun", self.local())

    def test_a_write_that_fails_is_told_and_tried_again(self):
        with mock.patch.object(gs.steam_config, "write", side_effect=OSError(28, "No space left on device")):
            now = self.run_it("steam:10", "fps=60")
        self.assertTrue(now["waiting"])
        self.assertIn("No space left", now["problem"])
        self.assertFalse(self.run_it("steam:10")["waiting"])
        self.assertIn("DXVK", self.local())

    def test_another_game_while_steam_restarts(self):
        self.runs = True
        self.run_it("steam:10", "fps=60")
        first, second = gl.find("steam:10"), gl.find("steam:20")

        def meanwhile(steam):
            for game in (first, second):
                gs.restart_and(game, steam, lambda: self.fail("beside the first"))
            return False
        with mock.patch.object(gs, "quit_steam", meanwhile):
            gs.restart_and(first, "steam", lambda: None)
        self.assertEqual(self.told, ["Restarting Steam for Win Game", "Linux Game wasn't started", "Win Game wasn't started"])

    def test_a_proton_alone_leaves_a_line_it_cant_change(self):
        self.write("userdata/7/config/localconfig.vdf", LOCAL.replace("gamemoderun", "DXVK_FRAME_RATE=30 env -i"))
        self.assertIn("may not work", self.run_it("steam:20", "proton=proton_experimental")["problem"])
        self.assertIn("DXVK_FRAME_RATE=30 env -i", self.local())
        self.run_it("steam:20", "fps=60", fails="change safely")

    def test_without_mangohud(self):
        self.hud = False
        now = self.run_it("steam:20")
        self.assertEqual((now["mangohud"]["available"], now["fps"]["available"]), ("missing", False))
        self.run_it("steam:20", "mangohud=on", fails="sudo dnf install mangohud")
        self.run_it("steam:20", "fps=60", fails="needs MangoHud")
        self.assertTrue(self.run_it("steam:10", "fps=60")["fps"]["value"], "Proton's own")
        self.machine = "aarch64"
        self.assertEqual(self.run_it("steam:10")["mangohud"]["available"], "no")
        self.run_it("steam:10", "mangohud=on", fails="doesn't work on this computer")

    def test_a_proton_since_removed(self):
        self.run_it("steam:10", "proton=GE-Proton11-2")
        os.unlink(os.path.join(self.root, "compatibilitytools.d/GE/compatibilitytool.vdf"))
        now = self.run_it("steam:10", "fps=60")
        self.assertEqual((now["proton"]["value"], now["proton"]["choices"][-1]["label"]), ("GE-Proton11-2", "GE-Proton11-2 (not installed)"))

    def test_steams_other_name_for_one(self):
        self.write("config/config.vdf", CONFIG.replace('\t\t\t\t"Rate"', '\t\t\t\t"CompatToolMapping"\n\t\t\t\t{\n\t\t\t\t\t"10"\n\t\t\t\t\t{\n'
                   '\t\t\t\t\t\t"name"\t\t"proton-experimental"\n\t\t\t\t\t}\n\t\t\t\t}\n\t\t\t\t"Rate"'))
        now = self.run_it("steam:10")
        self.assertEqual((now["proton"]["value"], len(now["proton"]["choices"])), ("proton_experimental", 3))

    def test_refused(self):
        for args, why in ((["steam:99"], "No Steam game"), (["steam:10", "fps=5"], "Not understood"), (["steam:10", "x"], "Not understood"),
                          (["steam:10", "proton=proton_9"], "No such Proton installed"), (["steam:10", "options=a\nb"], "Not understood"),
                          (["steam:20", 'options=sh -c "%command%"', "mangohud=on"], "inside quotes")):
            self.run_it(*args, fails=why)
        self.assertEqual((self.local(), self.config()), (LOCAL, CONFIG))
        os.unlink(os.path.join(self.root, "config/loginusers.vdf"))
        self.write("userdata/8/config/localconfig.vdf", LOCAL)
        self.run_it("steam:10", fails="several users")

    def test_appinfo_of_one_file(self):
        """Older Steam's"""
        import shutil
        shutil.rmtree(os.path.join(self.root, "appcache/appinfo"))
        with open(os.path.join(self.root, "appcache/appinfo.vdf"), "wb") as f:
            f.write(build(APPINFO))
        self.assertEqual(len(self.run_it("steam:10")["proton"]["choices"]), 3)


if __name__ == "__main__":
    unittest.main()
