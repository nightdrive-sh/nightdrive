#!/usr/bin/env python3
"""The games list (#3530): `python3 config/hypr/scripts/games_library_test.py`. .desktop games without Steam and its
shortcuts, Steam's library without its tools, a download's progress, and a Steam game running under its reaper. With
library=True (#4452): the games owned but not installed, from librarycache and appinfo.vdf, without the hidden ones."""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import games_library as gl  # noqa: E402
import steam_appinfo  # noqa: E402
from steam_appinfo_test import build, write_split  # noqa: E402


def games_command(*argv):
    """`games` (no .py) with argv: what it prints, as JSON."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "games")
    loader = importlib.machinery.SourceFileLoader("games_cmd", path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("games_cmd", loader))
    loader.exec_module(mod)
    out = io.StringIO()
    with mock.patch.object(mod.games_running, "mark_running", lambda games: [dict(g, running=False) for g in games]), \
            contextlib.redirect_stdout(out):
        mod.main(list(argv))
    return json.loads(out.getvalue())


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def desktop(name, exe, categories="Game;", extra=""):
    return f"[Desktop Entry]\nType=Application\nName={name}\nExec={exe}\nCategories={categories}\n{extra}"


def manifest(appid, name, flags, total=0, done=0):
    return (f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{name}"\n\t"StateFlags"\t\t"{flags}"\n'
            f'\t"BytesToDownload"\t\t"{total}"\n\t"BytesDownloaded"\t\t"{done}"\n}}\n')


class Home(unittest.TestCase):
    """A throwaway home with .desktop games and Steam's root with two library folders."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        apps = os.path.join(self.home, ".local/share/applications")
        write(f"{apps}/cold-start-74.desktop", desktop("Cold Start '74", "/opt/cs/play"))
        write(f"{apps}/steam.desktop", desktop("Steam", "/usr/bin/steam %U", "Network;FileTransfer;Game;"))
        write(f"{apps}/Tape to Tape.desktop", desktop("Tape to Tape", "steam steam://rungameid/1566200"))
        write(f"{apps}/editor.desktop", desktop("Editor", "gedit", "Utility;"))
        write(f"{apps}/hidden.desktop", desktop("Hidden Game", "hg", extra="NoDisplay=true\n"))
        sa = os.path.join(self.home, ".local/share/Steam/steamapps")
        other = os.path.join(self.home, "games/steamapps")
        write(f"{sa}/libraryfolders.vdf", f'"libraryfolders"\n{{\n\t"0"\n\t{{\n\t\t"path"\t\t"{self.home}/.local/share/Steam"\n'
                                          f'\t}}\n\t"1"\n\t{{\n\t\t"path"\t\t"{self.home}/games"\n\t}}\n'
                                          f'\t"2"\n\t{{\n\t\t"path"\t\t"/media/gone"\n\t}}\n}}\n')
        write(f"{sa}/appmanifest_1566200.acf", manifest(1566200, "Tape to Tape", 1026, 1000, 160))
        write(f"{sa}/appmanifest_1493710.acf", manifest(1493710, "Proton Experimental", 4))
        write(f"{sa}/appmanifest_9999.acf", manifest(9999, "Proton 9.0", 4))
        write(f"{other}/appmanifest_620.acf", manifest(620, "Portal 2", 4))
        env = {"XDG_DATA_HOME": os.path.join(self.home, ".local/share"), "XDG_DATA_DIRS": os.path.join(self.home, "none")}
        self.patches = [mock.patch.dict(os.environ, env), mock.patch.object(gl, "HOME", self.home),
                        mock.patch.object(gl, "FLATPAK_SYSTEM", os.path.join(self.home, "none")),
                        mock.patch.object(gl, "STEAM_ROOTS", (os.path.join(self.home, ".local/share/Steam"),))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def names(self):
        return [g["name"] for g in gl.all_games()]


class Library(Home):
    def test_games_only_without_steam_or_its_tools(self):
        self.assertEqual(self.names(), ["Cold Start '74", "Portal 2", "Tape to Tape"])

    def test_steam_shortcut_comes_from_the_library_once(self):
        tape = [g for g in gl.all_games() if g["name"] == "Tape to Tape"]
        self.assertEqual(len(tape), 1)
        self.assertEqual(tape[0]["id"], "steam:1566200")

    def test_download_progress(self):
        tape = gl.find("steam:1566200")
        self.assertFalse(tape["installed"])
        self.assertEqual(tape["progress"], 16)
        portal = gl.find("steam:620")
        self.assertTrue(portal["installed"])
        self.assertIsNone(portal["progress"])

    def test_covers_new_and_old_cache(self):
        cache = os.path.join(self.home, ".local/share/Steam/appcache/librarycache")
        write(f"{cache}/1566200/abc123/library_capsule.jpg", "x")
        write(f"{cache}/620_library_600x900.jpg", "x")
        self.assertTrue(gl.find("steam:1566200")["cover"].endswith("abc123/library_capsule.jpg"))
        self.assertTrue(gl.find("steam:620")["cover"].endswith("620_library_600x900.jpg"))
        self.assertEqual(gl.find("desktop:cold-start-74")["cover"], "")

    def test_desktop_game_has_its_path(self):
        g = gl.find("desktop:cold-start-74")
        self.assertTrue(g["path"].endswith("cold-start-74.desktop"))

    def test_no_steam(self):
        with mock.patch.object(gl, "STEAM_ROOTS", (os.path.join(self.home, "nothing"),)):
            self.assertEqual(self.names(), ["Cold Start '74"])


def hidden_json(*appids):
    value = json.dumps({"id": "hidden", "name": "Hidden", "added": list(appids), "removed": []})
    return json.dumps([["showcases.2", {"key": "showcases.2", "value": "{}"}],
                       ["user-collections.hidden", {"key": "user-collections.hidden", "value": value}]])


class Owned(Home):
    """The library beside what is installed: Steam's root as in Library, with a library cache and appinfo.vdf."""
    APPS = {"620": ("Portal 2", "Game"), "1566200": ("Tape to Tape", "Game"), "400": ("Portal", "Game"),
            "3858660": ("RoadCraft - Public Test Server", "Game"), "1493710": ("Proton Experimental", "Tool"),
            "323180": ("Portal 2 - Soundtrack", "DLC"), "1245620": ("Elden Ring", "game"),
            "5555": ("Proton 8.0", "Game"), "7777": ("No Folder", "Game")}

    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.home, ".local/share/Steam")
        cache = os.path.join(self.root, "appcache/librarycache")
        for appid in self.APPS:
            if appid != "7777":
                write(f"{cache}/{appid}/abc/library_capsule.jpg", "x")
        write(f"{cache}/999_library_600x900.jpg", "x")   # old flat cache files aren't folders
        self.write_appinfo(self.APPS)
        write(f"{self.root}/config/loginusers.vdf",
              '"users"\n{\n\t"76561198025712156"\n\t{\n\t\t"MostRecent"\t\t"1"\n\t}\n'
              '\t"76561197960265729"\n\t{\n\t\t"MostRecent"\t\t"0"\n\t}\n}\n')
        write(f"{self.root}/userdata/65446428/config/cloudstorage/cloud-storage-namespace-1.json", hidden_json(3858660))
        write(f"{self.root}/userdata/1/config/cloudstorage/cloud-storage-namespace-1.json", hidden_json(1245620))
        p = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": os.path.join(self.home, "cache")})
        p.start()
        self.patches.append(p)

    def write_appinfo(self, apps):
        data = build({a: {"common": {"name": n, "type": t}} for a, (n, t) in apps.items()})
        with open(os.path.join(self.root, "appcache/appinfo.vdf"), "wb") as f:
            f.write(data)

    def owned(self):
        return {g["id"]: g for g in gl.all_games(library=True)}

    def test_library_adds_the_games_not_installed(self):
        names = [g["name"] for g in gl.all_games(library=True)]
        self.assertEqual(names, ["Cold Start '74", "Elden Ring", "Portal", "Portal 2", "Tape to Tape"])
        self.assertEqual(self.names(), ["Cold Start '74", "Portal 2", "Tape to Tape"])

    def test_states(self):
        g = self.owned()
        self.assertEqual({k: v["state"] for k, v in g.items()},
                         {"desktop:cold-start-74": "installed", "steam:1245620": "library", "steam:400": "library",
                          "steam:620": "installed", "steam:1566200": "downloading"})
        self.assertFalse(g["steam:400"]["installed"])
        self.assertIsNone(g["steam:400"]["progress"])
        self.assertTrue(g["steam:400"]["cover"].endswith("400/abc/library_capsule.jpg"))

    def test_hidden_of_the_last_user_only(self):
        # 3858660 is hidden by the user who logged in last; 1245620 only by another
        self.assertNotIn("steam:3858660", self.owned())
        self.assertIn("steam:1245620", self.owned())

    def test_every_user_without_most_recent(self):
        os.remove(f"{self.root}/config/loginusers.vdf")
        self.assertNotIn("steam:1245620", self.owned())
        self.assertNotIn("steam:3858660", self.owned())

    def test_no_appinfo_lists_only_what_is_installed(self):
        os.remove(f"{self.root}/appcache/appinfo.vdf")
        self.assertEqual(list(self.owned()), ["desktop:cold-start-74", "steam:620", "steam:1566200"])

    def test_bad_appinfo_lists_only_what_is_installed(self):
        with open(f"{self.root}/appcache/appinfo.vdf", "wb") as f:
            f.write(b"\x27\x44\x56\x07" + b"\0" * 40)
        self.assertEqual(len(self.owned()), 3)

    def test_split_appinfo(self):
        # Steam's update of 12/2026: appinfo.vdf gone, appcache/appinfo/ in its place (#5685)
        before = self.owned()
        os.remove(f"{self.root}/appcache/appinfo.vdf")
        apps = {a: {"common": {"name": n, "type": t}} for a, (n, t) in self.APPS.items()}
        write_split(f"{self.root}/appcache/appinfo", apps)
        self.assertEqual(self.owned(), before)
        self.assertTrue(gl.with_library()[1])
        with mock.patch.object(steam_appinfo, "read", side_effect=AssertionError("read again")):
            self.owned()

    def test_unreadable_library_is_said(self):
        self.assertNotIn("library_error", games_command("list", "--all", "--json"))
        os.remove(f"{self.root}/appcache/appinfo.vdf")
        self.assertFalse(gl.with_library()[1])
        out = games_command("list", "--all", "--json")
        self.assertEqual(out["library_error"], "Couldn't read your Steam library")
        self.assertEqual(len(out["games"]), 3)
        self.assertNotIn("library_error", games_command("list", "--json"))

    def test_nothing_unreadable_without_a_library(self):
        with mock.patch.object(gl, "STEAM_ROOTS", (os.path.join(self.home, "nothing"),)):
            self.assertTrue(gl.with_library()[1])

    def test_library_cache_moved(self):
        cache = f"{self.root}/appcache/librarycache"
        os.rename(cache, cache + "2")
        self.assertIn("library_error", games_command("list", "--all", "--json"))

    def test_list_and_error_from_one_read(self):
        # Steam writing during the first read only: the list lacks the library, so the error must be there
        with mock.patch.object(gl, "steam_apps", side_effect=[{}, {"400": {"name": "Portal", "type": "game"}}]):
            self.assertIn("library_error", games_command("list", "--all", "--json"))

    def test_find_looks_in_the_library(self):
        self.assertEqual(gl.find("steam:400")["state"], "library")

    def test_appinfo_cached_on_mtime_and_size(self):
        self.owned()
        with mock.patch.object(steam_appinfo, "read", side_effect=AssertionError("read again")):
            self.assertIn("steam:400", self.owned())
        apps = dict(self.APPS, **{"2000": ("Half-Life Again", "Game")})
        write(f"{self.root}/appcache/librarycache/2000/abc/library_capsule.jpg", "x")
        self.write_appinfo(apps)
        self.assertEqual(self.owned()["steam:2000"]["name"], "Half-Life Again")
        with open(gl.cache_path(), encoding="utf-8") as f:
            self.assertIn("2000", json.load(f)["apps"])


class Vdf(unittest.TestCase):
    def test_nested_and_escaped(self):
        v = gl.parse_vdf('"a"\n{\n\t"b"\t\t"x \\"y\\""\n\t"c"\n\t{\n\t\t"d"\t"1"\n\t}\n}\n')
        self.assertEqual(v["a"]["c"]["d"], "1")
        self.assertEqual(v["a"]["b"], 'x \\"y\\"')


class Running(unittest.TestCase):
    def test_reaper_command_line(self):
        with tempfile.TemporaryDirectory() as proc:
            write(f"{proc}/12/cmdline", "bash\0-c\0true\0")
            write(f"{proc}/34/cmdline", "/steam/reaper\0SteamLaunch\0AppId=1566200\0--\0game.exe\0")
            write(f"{proc}/self/cmdline", "x\0")
            self.assertEqual(gl.steam_game_running(proc), "1566200")

    def test_none(self):
        with tempfile.TemporaryDirectory() as proc:
            write(f"{proc}/12/cmdline", "steam\0-silent\0")
            self.assertEqual(gl.steam_game_running(proc), "")


if __name__ == "__main__":
    unittest.main()
