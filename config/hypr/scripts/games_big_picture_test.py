#!/usr/bin/env python3
"""Big Picture and the Xbox button (#5946): what is in front, the command with a stand-in steam and hyprctl, and the button's
press and hold in every place, Steam's own answer to it included. No controller, window or Steam."""
import contextlib
import json
import os
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import games_big_picture as big  # noqa: E402
import xbox_button as xb  # noqa: E402

BIG = {"address": "0xb", "class": "steam", "title": "Steam Big Picture Mode", "fullscreen": 2, "focusHistoryID": 0}
STEAM = {"address": "0x5", "class": "steam", "title": "Steam", "fullscreen": 0, "focusHistoryID": 0}
DESK = {"address": "0xd", "class": "kitty", "title": "Big Picture notes", "fullscreen": 2, "focusHistoryID": 0}


def behind(c):
    return {**c, "focusHistoryID": 3}


class Front(unittest.TestCase):
    def test_what_has_the_screen(self):
        game = {"address": "0x9", "class": "steam_app_620", "title": "Portal", "fullscreen": 2, "focusHistoryID": 0}
        for clients, runs, want in (([BIG], "", "big-picture"), ([{**BIG, "title": "Steam – Big-Picture-Modus"}], "", "big-picture"),
                                    ([game], "", "game"), ([behind(BIG), game], "620", "game"), ([DESK], "620", "game"),
                                    ([DESK], "", ""), ([STEAM, behind(BIG)], "620", ""), ([behind(game), {**DESK, "fullscreen": 0}], "620", ""), ([], "620", "")):
            at = next((c["address"] for c in clients if c["focusHistoryID"] == 0), "")
            with self.steam(runs):
                self.assertEqual(big.front(clients, at), want, (clients, runs))
                self.assertEqual(big.front(clients, ""), "", "an empty workspace, the last one focused elsewhere")

    def steam(self, runs, machine="x86_64"):
        """Portal is a game of Steam's here, and what runs as the processes tell it"""
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(big.games_library, "steam_game_running", lambda: runs))
        stack.enter_context(mock.patch.object(big.games_library, "steam_games", lambda: [{"id": "steam:620", "source": "steam", "name": "Portal"}]))
        stack.enter_context(mock.patch.object(big.platform, "machine", lambda: machine))
        return stack

    def test_a_game_as_a_tile_or_in_steams_virtual_machine(self):
        tile = {"address": "0x9", "class": "steam_app_620", "title": "Portal", "fullscreen": 0, "focusHistoryID": 0}
        native = {**tile, "class": "visplayer", "xwayland": True, "fullscreen": 2}
        for c, machine, want in ((tile, "x86_64", "game"), ({**tile, "floating": True}, "x86_64", ""), ({**tile, "class": "steam_app_365670"}, "x86_64", ""),
                                 (native, "aarch64", "game"), ({**native, "title": "Notes"}, "aarch64", ""), (native, "x86_64", "")):
            with self.steam("", machine):
                self.assertEqual(big.front([c], "0x9"), want, (c, machine))
        with self.steam("", "aarch64"):
            self.assertEqual(big.game_window([STEAM, behind(native)])["address"], "0x9", "to go back to")


class Open(unittest.TestCase):
    def test_a_game_that_runs_comes_forward_instead(self):
        game = {"address": "0x9", "class": "steam_app_620", "title": "Portal", "pid": 0, "fullscreen": 2, "focusHistoryID": 2}
        for clients, runs, want in (([STEAM, behind(BIG), game], "620", "0x9"), ([STEAM, behind(BIG)], "", "0xb"), ([STEAM, behind(BIG)], "620", "0xb")):
            with mock.patch.object(big, "quiet") as quiet, mock.patch.object(big.games_library, "steam_game_running", lambda runs=runs: runs):
                self.assertFalse(big.on(clients))
            self.assertEqual([c.args[0][1:] for c in quiet.call_args_list][1], ["focus", want])


class Command(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        os.mkdir(self.home + "/bin")
        for name, does in (("steam", f'echo "$*" >> {self.home}/asked'), ("hyprctl", f'[ "$2" = activewindow ] && exec cat {self.home}/active; [ "$1" = eval ] || cat {self.home}/clients'), ("notify-send", ":")):
            with open(f"{self.home}/bin/{name}", "w") as f:
                f.write(f"#!/bin/sh\n{does}\n")
            os.chmod(f"{self.home}/bin/{name}", 0o755)

    def games(self, *args, clients=(), path=None):
        with open(self.home + "/clients", "w") as f:
            json.dump(list(clients), f)
        with open(self.home + "/active", "w") as f:
            json.dump(clients[0] if clients else {}, f)
        env = {"HOME": self.home, "PATH": path or f"{self.home}/bin:/usr/bin:/bin", "LANG": "C.UTF-8"}
        return subprocess.run([sys.executable, "-I", HERE + "/games", "big-picture", *args], env=env, capture_output=True, text=True, timeout=30)

    def asked(self):
        path = self.home + "/asked"
        for _ in range(100):
            if os.path.exists(path):
                time.sleep(0.05)
                with open(path) as f:
                    got = f.read().split()
                os.unlink(path)
                return got
            time.sleep(0.02)
        return []

    def test_on_off_and_toggle(self):
        self.assertEqual(json.loads(self.games("status", "--json").stdout), {"available": True, "open": False, "front": False})
        for args, clients, want in ((["on"], [], "open"), ([], [], "open"), (["toggle"], [], "open"), (["off"], [BIG], "close"), (["toggle"], [BIG], "close")):
            self.assertEqual(self.games(*args, clients=clients).returncode, 0)
            self.assertEqual(self.asked(), [f"steam://{want}/bigpicture"], (args, clients))
        self.assertEqual((self.games("off").returncode, os.path.exists(self.home + "/asked")), (0, False), "nothing to close")
        self.assertEqual(self.games("sideways").returncode, 2)

    def test_without_steam(self):
        os.unlink(self.home + "/bin/steam")
        os.symlink("/usr/bin/env", self.home + "/bin/env")
        r = self.games("on", path=self.home + "/bin")
        self.assertEqual((r.returncode, r.stderr.strip()), (1, big.NEEDS_STEAM))


class Button(unittest.TestCase):
    def setUp(self):
        self.now, self.did, self.settings = 100.0, [], {}
        self.front = self.running = ""
        self.window, self.steam, self.locked, self.commandless = None, True, False, False
        self.dev = types.SimpleNamespace()
        self.button = xb.Button(lambda a: self.did.append(a) or a == xb.BIG_PICTURE)
        for target, name, new in (
                (xb.time, "monotonic", lambda: self.now), (xb.ndsettings, "read", lambda area: self.settings), (xb, "locked", lambda: self.locked),
                (xb.games_library, "steam_game_running", lambda: self.running), (xb.steamlog, "steam_runs", lambda: self.steam),
                (xb.games_big_picture, "front", lambda: self.front), (xb.games_big_picture, "hidden", lambda: self.window),
                (xb.games_big_picture, "allow", lambda: self.did.append("allow")),
                (xb.games_big_picture, "leave", lambda: self.did.append("leave")), (xb.games_big_picture, "refuse", lambda s: self.did.append("refuse")),
                (xb.games_big_picture, "off", self.off)):
            p = mock.patch.object(target, name, new)
            p.start()
            self.addCleanup(p.stop)

    def off(self, *_):
        if self.commandless:
            raise RuntimeError(big.NEEDS_STEAM)
        self.did.append("off")

    def test_a_steam_without_its_command(self):
        self.commandless, self.front = True, "big-picture"
        self.assertEqual(self.press(1), ["leave", "refuse"])
        self.front = ""
        self.press(0.1)
        self.window = BIG
        self.go(0.5)
        self.assertEqual(self.did, ["refuse", xb.GAMES, "allow"])

    def press(self, seconds, **more):
        self.now += 5
        self.did.clear()
        self.button.down(self.dev, 1, **more)
        self.go(seconds)
        self.button.up(self.dev, 1)
        return list(self.did)

    def go(self, seconds):
        for _ in range(round(seconds / 0.05)):
            self.now += 0.05
            self.button.tick()

    def test_nothing_chosen(self):
        self.assertEqual(self.press(0.1), ["refuse", xb.GAMES])
        self.assertEqual(self.press(1), [xb.BIG_PICTURE])

    def test_the_users_choices_count_at_once(self):
        self.settings = {"xbox.guide": xb.BIG_PICTURE, "xbox.hold": xb.GAMES}
        self.assertEqual((self.press(0.1), self.press(1)), ([xb.BIG_PICTURE], [xb.GAMES, "refuse"]))
        self.settings = {"xbox.guide": "", "xbox.hold": ""}
        self.assertEqual((self.press(0.1), self.press(1)), (["refuse", ""], ["", "refuse"]))
        self.settings = {"xbox.guide": "desktop.launcher", "xbox.hold": "deck.play"}
        self.assertEqual((self.press(0.1), self.press(1)), (["refuse", xb.GAMES], [xb.BIG_PICTURE]), "Controllers' own actions")

    def test_there_is_always_a_way_back(self):
        self.settings = {"xbox.guide": "", "xbox.hold": ""}
        for front, does in (("big-picture", "off"), ("game", "leave")):
            self.front = front
            self.assertEqual(self.press(0.1), [], "Steam's")
            self.assertEqual(self.press(1), [does, "refuse"])

    def test_a_game_behind(self):
        self.running = "620"
        self.assertEqual(self.press(0.1), [], "a press is Steam's")
        self.assertEqual(self.press(1), [xb.BIG_PICTURE])
        self.front = "game"
        self.assertEqual(self.press(0.1, games_open=True), ["refuse", xb.GAMES], "Games is closed by the same button")

    def test_steams_own_big_picture_is_closed(self):
        self.press(0.1)
        self.assertLess(self.button.due(), self.now + 1, "it wakes for it")
        self.go(0.5)
        self.window = BIG
        self.go(0.5)
        self.assertEqual(self.did, ["refuse", xb.GAMES, "off"])
        self.window = None
        self.assertEqual(self.press(0.1), ["refuse", xb.GAMES])
        self.go(5)
        self.assertEqual((self.did[2:], self.button.due()), ([], None), "none came")
        self.steam = False
        self.assertEqual(self.press(0.1), [xb.GAMES])

    def test_locked_or_gone(self):
        self.locked = True
        self.assertEqual((self.press(0.1), self.press(1)), (["refuse"], ["refuse"]), "nor Steam's behind the lock")
        self.locked = False
        self.did.clear()
        self.now += 5
        self.button.down(self.dev, 1)
        self.button.lost(self.dev)
        self.go(2)
        self.assertEqual((self.did, self.button.due()), ([], None))

    def test_one_press_as_two_keys(self):
        self.now += 5
        self.button.down(self.dev, 1)
        self.button.down(self.dev, 2)
        self.button.up(self.dev, 1)
        self.button.up(self.dev, 2)
        self.button.down(self.dev, 2)
        self.button.up(self.dev, 2)
        self.assertEqual(self.did, ["refuse", xb.GAMES])


if __name__ == "__main__":
    unittest.main()
